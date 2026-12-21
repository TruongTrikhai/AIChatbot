"""D21 temporal regressions. Synthetic rows and public amendment locations only."""

from contextlib import closing
import csv
from datetime import date, timedelta

import numpy as np
import pytest
from qdrant_client import QdrantClient

from configs.settings import make_qdrant_point_id
from src.ingestion.amendments import AMENDMENT, CHANGE, END, ORIGINAL, POINT
from src.ingestion.dated_references import DatedGraph, portals, reading
from src.ingestion.reference_graph import Transition
from src.rag import bm25, dense, exact
from src.rag.expansion import Expander
from src.rag.vector_store import Hit
from src.rag.verifier import Verifier
from src.utils.check_dated_references import REPORT

DAY = timedelta(days=1)
SRC = "283-2026-ND-CP_D13_K1_da_v1"
PID = "219-2025-ND-CP_D9_K4"


def external(pid=PID, src=SRC):
    return dict(
        source_version_id=src,
        target_provision_id=pid,
        normalized_start=1,
        resolve_status="located",
        reason="external_version_unverified",
        review_decision="explicit_number",
        locator=dict(source=pid.split("_")[0], offset="31"),
    )


def fixture_row(vid, start, stop=None, text="lương"):
    chunk = vid + "_c01"
    return dict(
        version_id=vid,
        provision_id=vid.rsplit("_v", 1)[0],
        chunk_id=chunk,
        qdrant_point_id=make_qdrant_point_id(vid, chunk),
        valid_from=start,
        valid_to=stop,
        temporal_scope="document",
        doc_slug="demo",
        doc_number=vid.split("_")[0].replace("-", "/"),
        topic_tags=["unemployment_insurance"],
        embedding_text=text,
        content_hash="a",
        embedding_hash="b",
        start=0,
        parent_provision_id=None,
        verbatim_text=text,
        transitional_rules=[],
    )


@pytest.fixture
def rows():
    return [
        fixture_row(ORIGINAL, "2015-01-01", "2026-01-01", "lương " * 8),
        fixture_row(AMENDMENT, "2025-07-01"),
        fixture_row("74-2025-QH15_D47_v1", "2026-01-01", text="lương " * 10),
    ]


@pytest.mark.parametrize(
    "day,expected",
    [
        (CHANGE - DAY, ORIGINAL),
        (CHANGE, AMENDMENT),
        (CHANGE + DAY, AMENDMENT),
        (END - DAY, AMENDMENT),
        (END, None),
        (END + DAY, None),
    ],
)
def test_point_and_verifier(rows, day, expected):
    result = exact.lookup(rows, "điểm e khoản 3 Điều 57 Luật Việc làm 2013", day)
    assert [r["version_id"] for r in result.chunks] == ([expected] if expected else [])
    verifier = Verifier({r["chunk_id"]: r for r in rows})
    assert verifier._temporal(rows[0], day) == (None if day < CHANGE else "inactive_version")
    if expected == AMENDMENT:
        assert result.reason == "amended_by"
        assert result.chunks[0]["doc_number"] == "41/2024/QH15"


def test_amended_subtree_and_gap(rows):
    query = "Điều 57 Luật Việc làm 2013"
    sibling = fixture_row(POINT[:-1] + "g_v1", "2015-01-01", "2026-01-01")
    available = rows + [sibling]
    assert exact.lookup(available, query, CHANGE).chunks == (rows[1], sibling)
    assert exact.lookup(available, query, CHANGE - DAY, through=CHANGE).status == "clarify"
    missing = exact.lookup([rows[0], sibling], query, CHANGE)
    assert not missing.chunks and missing.reason == "missing_amendment"


def test_pre_top_k_on_immutable_indexes(rows, tmp_path):
    bm25.build(rows, "whitespace", "test", tmp_path)
    vectors = np.eye(3, dense.DIM, dtype=np.float32)
    query = vectors[0] + 0.1 * vectors[1] + vectors[2]
    with closing(QdrantClient(":memory:")) as client:
        dense.build(client, "test", rows, vectors)
        for day, through, wanted in [
            (CHANGE - DAY, None, ORIGINAL),
            (CHANGE, None, AMENDMENT),
            (CHANGE - DAY, CHANGE, None),
            (END - DAY, None, AMENDMENT),
        ]:
            lexical = bm25.search("lương", day, "whitespace", 1, "test", tmp_path, through=through)
            semantic = dense.search(client, "test", query, day, 1, through=through)
            for hits in (lexical, semantic):
                assert [v for _, v, _ in hits] == ([wanted] if wanted else [])


def test_amending_operation_never_loops(rows):
    edge = dict(external(POINT, AMENDMENT), resolve_status="resolved", reason=None)
    graph = DatedGraph({r["version_id"]: r for r in rows}, [edge])
    graph.urls = {AMENDMENT: "https://example.org"}
    assert graph.resolve(AMENDMENT, CHANGE - DAY)[0]["reason"] == "source_outside_interval"
    assert not graph.effective(ORIGINAL, CHANGE)
    assert graph.resolve(AMENDMENT, CHANGE)[0]["reading_link"].edition == AMENDMENT
    for day in [END, date(2026, 9, 10), date(2027, 1, 1)]:
        item = graph.resolve(AMENDMENT, day)[0]
        assert item["reason"] == "expired" and item["target_version_id"] is None


@pytest.mark.parametrize(
    "pid,day,edition,status",
    [
        ("58-2014-QH13_D2_K1_db", "2017-12-31", "", "not_yet_effective"),
        ("58-2014-QH13_D2_K1_db", "2018-01-01", "58-2014-QH13", "dated"),
        ("58-2014-QH13_D55", "2025-06-30", "45-2019-QH14_D219_K1_db_v1", "dated"),
        ("58-2014-QH13_D55", "2025-07-01", "", "expired"),
        ("15-2012-QH13_D62_K3", "2025-06-30", "20-VBHN-2022", "dated"),
        ("15-2012-QH13_D62_K3", "2025-07-01", "171-VBHN-2026", "dated"),
        ("112-2021-ND-CP_D20", "2025-12-31", "112-2021-ND-CP", "dated"),
        ("112-2021-ND-CP_D20", "2026-01-01", "08-BNV-2026", "dated"),
        ("58-2010-QH12_D29_K4", "2026-07-01", "", "expired"),
        (PID, "2026-12-04", "219-2025-ND-CP", "dated"),
        (PID, "2026-12-05", "", "expired"),
        (PID, "2026-12-06", "", "expired"),
        ("69-2020-QH14_D10", "2026-12-22", "", "outside_review"),
    ],
)
def test_edition_selection(pid, day, edition, status):
    urls = portals([])
    urls["45-2019-QH14_D219_K1_db_v1"] = "https://example.org"
    item = reading(external(pid), date.fromisoformat(day), urls)
    assert (item.edition, item.status) == (edition, status)
    assert bool(item.url) == bool(edition)
    if not edition:
        assert item.offset is None
    elif edition != pid.split("_")[0]:
        assert item.offset is not None and item.offset != 31


def test_review_links_do_not_enter_context():
    row = fixture_row(SRC, "2026-09-10")
    graph = DatedGraph({SRC: row}, [external()])
    graph.urls = portals([])
    expander = Expander(graph, [row], len)
    hit = Hit(row, 1, {}, {})
    day = date(2026, 12, 4)
    result = expander.expand([hit], day)
    assert result.reading_links[0].offset == 31
    assert not result.chunks and not result.context and not result.additions
    assert not expander.expand([hit], day, references=False).reading_links
    split = expander.expand([hit], day, through=day + DAY)
    assert not split.reading_links and split.skipped == ((SRC, "split_reference_interval"),)
    rule = Transition(SRC, PID, SRC, day)
    for rules in [[rule], [rule, rule]]:
        assert (
            graph.resolve(SRC, day + DAY, transitions=rules)[0]["reason"]
            == "external_transition_requires_review"
        )


def test_same_target_with_different_roles():
    pid = "33-2023-ND-CP_D38_K7"
    for source, role in [
        ("158-2025-ND-CP_D34_K1_db_v1", "exclusion"),
        ("158-2025-ND-CP_D44_K2_dd_v1", "repeal"),
    ]:
        assert reading(external(pid, source), date(2026, 12, 21), portals([])).status == role


def test_public_report_covers_unique_occurrences():
    with REPORT.open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len({(r["source"], r["position"], r["target"]) for r in rows}) == 209
    assert len({r["target"] for r in rows}) == 150
    for r in rows:
        if r["on_2026_12_21"] in {"expired", "inactive_source"}:
            assert not r["selected_edition"]
