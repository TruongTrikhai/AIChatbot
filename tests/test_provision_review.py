"""Public fixtures for D21 corrections. No local indexes or evaluation data required."""

from contextlib import closing
from datetime import timedelta
import json

import numpy as np
import pytest
from qdrant_client import QdrantClient

from configs.settings import make_qdrant_point_id
from src.ingestion.amendments import (
    AUTHORITY,
    CHANGE,
    DECREE,
    END,
    OCR_CHANGE,
    POPULATION,
    RECRUITMENT,
    REPLACEMENTS,
    STARTS,
    VBHN_URL,
    held,
)
from src.ingestion.dated_references import DatedGraph, REVIEWED_THROUGH
from src.ingestion.reference_reviews import REGISTER, validate
from src.rag import bm25, dense, exact
from src.rag.transitions import Case, decide, registry, SANCTIONS
from src.rag.verifier import Verifier
from src.rag.vector_store import VectorStore

DAY = timedelta(days=1)


def row(vid, number, text="mốc", start="2021-01-01"):
    cid = vid + "_c01"
    return dict(
        version_id=vid,
        provision_id=vid[:-3],
        chunk_id=cid,
        doc_number=number,
        qdrant_point_id=make_qdrant_point_id(vid, cid),
        valid_from=start,
        valid_to=None,
        embedding_text=text,
        content_hash="a",
        embedding_hash="b",
        doc_slug="demo",
        start=0,
        topic_tags=["leave"],
        temporal_scope="document",
        transitional_rules=[],
    )


def test_safety_article_multiple_substitutions_keep_identity():
    old = [f"84-2015-QH13_D49_K{k}_v1" for k in [3, 4, 5]]
    rows = [row(v, "84/2015/QH13") for v in old]
    changes = [
        row(REPLACEMENTS[v], "41/2024/QH15", start="2025-07-01") for v in old if v in REPLACEMENTS
    ]
    query = "Điều 49 Luật An toàn vệ sinh lao động 2015"
    assert exact.lookup(rows + changes, query, CHANGE - DAY).chunks == tuple(rows)
    assert exact.lookup(rows + changes, query, CHANGE).chunks == (changes[0], rows[1], changes[1])
    assert exact.lookup(rows + changes[:1], query, CHANGE).reason == "missing_amendment"
    assert exact.lookup(rows + changes, query, OCR_CHANGE).reason == "pending_ocr_amendment"
    assert exact.lookup(rows + changes, "khoản 4 " + query, OCR_CHANGE).chunks == (rows[1],)


@pytest.mark.parametrize("vid,when", list(STARTS.items()))
def test_delayed_preconditions(vid, when):
    item = row(vid, "283/2026/NĐ-CP", start=SANCTIONS.isoformat())
    graph = DatedGraph({vid: item}, [])
    verifier = Verifier({item["chunk_id"]: item})
    assert not graph.effective(vid, when - DAY) and graph.effective(vid, when)
    assert verifier._temporal(item, when - DAY) == "inactive_version"
    assert verifier._temporal(item, when) is None


def test_consolidated_only_and_future_hold():
    item = row("45-2019-QH14_D139_K1_v1", "45/2019/QH14")
    q = "khoản 1 Điều 139 Bộ luật Lao động 2019"
    assert exact.lookup([item], q, POPULATION - DAY).chunks == (item,)
    assert exact.lookup([item], q, POPULATION - DAY, through=POPULATION).status == "clarify"
    result = exact.lookup([item], q, POPULATION)
    assert not result.chunks and result.review_url == VBHN_URL
    assert held("45-2019-QH14_D112_K1_v1")
    assert not held("45-2019-QH14_D112_K1_da_v1")
    assert held("84-2015-QH13_D49_K3_v1")
    assert held(REPLACEMENTS["84-2015-QH13_D49_K3_v1"])
    assert not held("84-2015-QH13_D49_K4_v1")


@pytest.mark.parametrize(
    "vid,day,through",
    [
        (DECREE + "14_K5_db_v1", RECRUITMENT - DAY, RECRUITMENT),
        (DECREE + "63_K11_v1", AUTHORITY - DAY, AUTHORITY - DAY),
        ("45-2019-QH14_D139_K1_v1", POPULATION - DAY, POPULATION),
        ("45-2019-QH14_D112_K3_v1", OCR_CHANGE, OCR_CHANGE),
    ],
)
def test_before_ranking_across_intervals(tmp_path, vid, day, through):
    rows = [row(vid, "LAW", "mốc " * 9), row("law_D2_v1", "LAW")]
    bm25.build(rows, "whitespace", "test", tmp_path)
    lexical = bm25.search("mốc", day, "whitespace", 1, "test", tmp_path, through=through)
    vectors = np.eye(2, dense.DIM, dtype=np.float32)
    with closing(QdrantClient(":memory:")) as client:
        dense.build(client, "test", rows, vectors)
        semantic = dense.search(client, "test", vectors[0], day, 1, through=through)
    assert lexical[0][1] == semantic[0][1] == "law_D2_v1"
    with VectorStore(rows=rows) as store:
        assert {POPULATION, AUTHORITY, RECRUITMENT, OCR_CHANGE} <= store.change_dates


@pytest.mark.parametrize(
    "case,topic",
    [
        (
            Case("violation", SANCTIONS - DAY, ended_on=SANCTIONS - DAY, reviewed_on=SANCTIONS),
            "completed_violation",
        ),
        (
            Case("violation", SANCTIONS - DAY, ended_on=SANCTIONS, reviewed_on=SANCTIONS),
            "continuing_violation",
        ),
        (Case("complaint", SANCTIONS - DAY, reviewed_on=SANCTIONS), "pending_complaint"),
        (Case("employer_training", END - DAY, True), "employer_training"),
        (Case("unemployment_claim", END - DAY, True), "worker_support"),
        (Case("voluntary_pension", CHANGE - DAY, True), "pension_in_payment"),
        (Case("ongoing_leave", CHANGE - DAY, True), "ongoing_leave"),
    ],
)
def test_transition_rule_selection(case, topic):
    result = decide(case, REVIEWED_THROUGH)
    assert topic in result.rules
    assert all(sum(r["topic"] == k for r in registry().values()) == 1 for k in result.rules)


def test_missing_and_conflicting_transition_information():
    assert len(registry()) == 43
    assert decide(Case("unemployment_claim"), END).missing == ("occurred_on",)
    assert decide(Case("unemployment_claim", END - DAY), END).missing == ("pending_at_change",)
    assert not decide(Case("unemployment_claim", END, True), END).rules
    assert not decide(Case("unemployment_claim", END - DAY, False), END).rules
    assert not decide(
        Case("violation", SANCTIONS - DAY, False, SANCTIONS, SANCTIONS), SANCTIONS
    ).rules
    with pytest.raises(ValueError):
        Case("violation", SANCTIONS, ended_on=SANCTIONS - DAY)
    case = Case("legacy_authorization", CHANGE - DAY)
    assert decide(case, POPULATION - DAY).reason == "legacy_authorization"
    assert decide(case, POPULATION).reason == "authorization_window_ended"


def test_reviews_are_scoped_and_cannot_be_postdated():
    data = json.loads(REGISTER.read_bytes())
    data["reviews"] = []
    day = REVIEWED_THROUGH + DAY
    edition = data["editions"][0]
    receipt = dict(
        edition=edition,
        previous=REVIEWED_THROUGH.isoformat(),
        reviewed_on=day.isoformat(),
        outcome="unchanged_after_provision_review",
        source="https://vanban.chinhphu.vn/?docid=123",
        reviewer="synthetic",
        basis="synthetic",
    )
    data["reviews"].append(receipt)
    with pytest.raises(ValueError):
        validate(data, day - DAY)
    dates = validate(data, day)
    assert dates[edition] == day and dates[data["editions"][1]] == day - DAY
    for bad in [
        dict(previous="2024-07-01"),
        dict(source="https://example.org/"),
        dict(outcome="downloaded"),
        dict(basis=""),
        dict(edition="unknown"),
    ]:
        with pytest.raises(ValueError):
            validate(dict(data, reviews=[receipt | bad]), day)
    with pytest.raises(ValueError):
        validate(dict(data, reviews=[receipt, receipt]), day)
