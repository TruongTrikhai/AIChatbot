"""Small offline fixtures for the three lexical analyzers, dense index and routing rules."""

from contextlib import closing
from datetime import date
import unicodedata

import numpy as np
import pytest
from qdrant_client import QdrantClient

from configs.settings import make_qdrant_point_id
from src.rag import bm25, dense
from src.utils.check_routing import check_route


def row(i, start, end, text):
    vid = f"LAW_D{i}_v1"
    chunk = f"{vid}_c01"
    return dict(
        version_id=vid,
        chunk_id=chunk,
        provision_id=f"LAW_D{i}",
        qdrant_point_id=make_qdrant_point_id(vid, chunk),
        valid_from=start,
        valid_to=end,
        temporal_scope="document",
        doc_slug="demo",
        doc_number="LAW",
        topic_tags=["leave"],
        embedding_text=text,
        content_hash="a",
        embedding_hash="b",
    )


@pytest.fixture
def rows():
    return [
        row(1, "2025-01-01", "2026-01-01", "lương " * 8),
        row(2, "2026-01-01", None, "lương tháng"),
        row(3, "2027-01-01", None, "lương " * 12),
    ]


def test_normalization():
    text = unicodedata.normalize("NFD", "HĐLĐ, BHXH 145 / 2020 / NĐ-CP 45/2019/QH14")
    normalized = bm25.normalize(text)
    assert normalized == "hợp đồng lao động bảo hiểm xã hội vb145_2020_ndcp vb45_2019_qh14"
    assert bm25.normalize("145-2020-ND-CP") == "vb145_2020_ndcp"
    assert bm25.normalize("lương") != bm25.normalize("luong")


def test_analyzers(monkeypatch):
    monkeypatch.setattr(
        bm25, "segmenter", lambda: lambda s, format: s.replace("lao động", "lao_động")
    )
    assert bm25.tokenize("lao động 45/2019/QH14", "word") == ["lao_động", "vb45_2019_qh14"]
    grams = bm25.tokenize("lao động", "ngrams")
    assert {"w:lao_động", "c:^la", "c:ộng"} <= set(grams)
    assert len({bm25.index_path(v) for v in bm25.VARIANTS}) == 3
    assert bm25.index_path("word", "other") != bm25.index_path("word")


@pytest.mark.parametrize("variant", bm25.VARIANTS)
def test_temporal_before_top_k(rows, tmp_path, variant, monkeypatch):
    monkeypatch.setattr(bm25, "segmenter", lambda: lambda s, format: s)
    p = bm25.build(rows, variant, "test", tmp_path)
    assert p == bm25.build(rows, variant, "test", tmp_path)
    for day, index in [("2025-12-31", 0), ("2026-01-01", 1)]:
        hits = bm25.search("lương", date.fromisoformat(day), variant, 1, "test", tmp_path)
        assert hits[0][0] == rows[index]["chunk_id"]
    assert not bm25.search("lương", date(2024, 12, 31), variant, 1, "test", tmp_path)


def test_qdrant_roundtrip_and_filter(tmp_path, rows):
    vectors = np.eye(3, dense.DIM, dtype=np.float32)
    query = vectors[0] + 0.1 * vectors[1] + vectors[2]
    with closing(QdrantClient(path=str(tmp_path))) as client:
        dense.build(client, "test", rows, vectors)
    with closing(QdrantClient(path=str(tmp_path))) as client:
        dense.build(client, "test", rows, vectors)
        hits = dense.search(client, "test", query, date(2026, 1, 1), 1)
        assert hits[0][0] == rows[1]["chunk_id"]
        assert not dense.search(client, "test", query, date(2024, 12, 31))
        with pytest.raises(ValueError, match="Stored vectors"):
            dense.build(client, "test", rows, vectors[::-1])


def test_reject_misalignment_and_invalid_vectors(rows):
    ids = [r["qdrant_point_id"] for r in rows]
    vectors = np.eye(3, dense.DIM, dtype=np.float32)
    with pytest.raises(ValueError):
        dense.validate_vectors(rows, ids[::-1], vectors)
    for bad in [
        vectors[:2],
        vectors[:, :10],
        vectors * 0,
        vectors * np.nan,
        vectors.astype("float16"),
    ]:
        with pytest.raises(ValueError):
            dense.validate_vectors(rows, ids, bad)
    import json

    assert set(json.loads(dense.inputs(rows).splitlines()[0])) == {
        "qdrant_point_id",
        "embedding_text",
    }


def test_question_without_decisive_date():
    sample = dict(
        split="unassigned",
        topic="leave",
        is_multi_topic=False,
        secondary_topics=[],
        event_date=None,
        event_start=None,
        event_end=None,
        applicable_date=None,
        temporal_regime="missing_date",
        query_date="2026-12-20",
        expected_action="clarify",
        evidence_cardinality="none",
        required_evidence_sets=[],
        supporting_version_ids=[],
        required_missing_facts=["event_date"],
        expected_calculation=None,
        abstain_reason_code=None,
        out_of_scope_domain=None,
        escalate_reason=None,
        reference_answer="Khi nào?",
    )
    check_route(sample)
    for bad in [
        dict(required_missing_facts=[]),
        dict(applicable_date=sample["query_date"]),
        dict(supporting_version_ids=["x"]),
        dict(expected_action="out_of_scope"),
    ]:
        with pytest.raises(ValueError):
            check_route(dict(sample, **bad))
    check_route(
        dict(
            sample,
            expected_action="out_of_scope",
            topic="out_of_scope",
            required_missing_facts=[],
            out_of_scope_domain="music",
            temporal_regime="not_applicable",
        )
    )


def test_window_and_topic_filters_precede_both_top_one_rankings(tmp_path):
    # Larger lexical and semantic scores, but expired, late or out of scope.
    rows = [
        row(1, "2025-01-01", "2026-01-05", "lương " * 20),
        row(2, "2026-01-02", None, "lương " * 20),
        row(3, "2025-01-01", None, "lương " * 20),
        row(4, "2026-01-01", "2026-01-06", "lương tháng"),
    ]
    rows[2]["topic_tags"] = ["other"]
    day = date(2026, 1, 1)
    end = date(2026, 1, 5)
    bm25.build(rows, "whitespace", "test", tmp_path)
    lexical = bm25.search(
        "lương",
        day,
        "whitespace",
        1,
        "test",
        tmp_path,
        through=end,
        eligible={r["chunk_id"] for r in rows if "leave" in r["topic_tags"]},
    )
    vectors = np.eye(4, dense.DIM, dtype=np.float32)
    query = vectors[0] + vectors[1] + vectors[2] + 0.1 * vectors[3]
    with closing(QdrantClient(":memory:")) as client:
        dense.build(client, "test", rows, vectors)
        semantic = dense.search(client, "test", query, day, 1, through=end, topics=("leave",))
    assert lexical[0][0] == semantic[0][0] == rows[-1]["chunk_id"]
    with pytest.raises(ValueError):
        bm25.search("lương", end, "whitespace", through=day)
    with pytest.raises(ValueError):
        dense.search(None, "test", query, end, 1, through=day)
