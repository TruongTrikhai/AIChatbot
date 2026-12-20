"""Synthetic version and point lifecycle checks with an in-memory Qdrant."""

from dataclasses import replace
from datetime import date
import sqlite3
import json
from collections import Counter
from uuid import UUID

import pytest
from qdrant_client import QdrantClient, models

from configs.settings import make_qdrant_point_id
from src.ingestion import chunker as c
from src.ingestion.manifest import load_legal_manifest

DOC = load_legal_manifest().get_required_documents()[0]
T1 = date(2021, 1, 1)
T2 = date(2026, 1, 1)
V1 = c.Version(1, T1, T2)
V2 = c.Version(2, T2)
PATH = ["Chương I", "Điều 2", "Khoản 1", "Điểm đ"]
TEXT = "đ) Dòng một.\nDòng thứ hai có chữ a\u0300.\nDòng ba.\n"


def block(text=TEXT):
    return dict(
        kind="point",
        doc_slug=DOC.doc_slug,
        hierarchy_path=PATH,
        start=0,
        end=len(text),
        verbatim_text=text,
        content_hash=c.sha256(text.encode()),
        ocr=False,
        needs_review=False,
        transition=False,
    )


def chunks(version=V1, text=TEXT, **overrides):
    pages = [
        dict(file="a.pdf", page=1, start=0, end=10),
        dict(file="b.pdf", page=1, start=10, end=len(text)),
    ]
    return list(c.chunk_block(DOC, dict(block(text), **overrides), pages, version, limit=17))


def test_distinct_ids_and_exact_provenance():
    rows = chunks()
    assert len(rows) > 1 and rows == chunks()
    assert len({r["qdrant_point_id"] for r in rows}) == len(rows)
    assert "".join(r["verbatim_text"] for r in rows) == TEXT
    assert rows[0]["pages"] == [{"file": "a.pdf", "page": 1}, {"file": "b.pdf", "page": 1}]
    assert rows[-1]["pages"] == [{"file": "b.pdf", "page": 1}]
    assert rows[0]["parent_provision_id"] == "45-2019-QH14_D2_K1"
    for i, r in enumerate(rows, 1):
        assert r["chunk_id"] == f"45-2019-QH14_D2_K1_ddd_v1_c{i:02d}"
        assert r["qdrant_point_id"] == make_qdrant_point_id(r["version_id"], r["chunk_id"])
        assert UUID(r["qdrant_point_id"]).version == 5
        assert r["last_verified_at"] == DOC.last_verified_at.isoformat() != r["valid_from"]
        assert r["source_url"] == DOC.official_source_url
        assert r["embedding_text"].endswith("\n" + r["verbatim_text"])
        assert r["verbatim_text"] == TEXT[r["start"] : r["end"]]
        assert len(r["verbatim_text"]) <= 17


def test_letter_and_number_markers():
    paths = [
        PATH,
        PATH[:-1] + ["Điểm d"],
        ["Điều 2a"],
        ["Điều 2", "Khoản 1a"],
        ["Điều 2", "Điểm a"],
        ["Phụ lục", "Địa bàn 1"],
    ]
    assert len({c.provision_id(DOC.doc_number, p) for p in paths}) == len(paths)
    assert c.provision_id("145/2020/NĐ-CP", ["Điều 2"]) == "145-2020-ND-CP_D2"


def test_interval_and_explicit_transition_evidence():
    old = chunks(transition=True)
    new = chunks(V2)
    assert old[0]["transitional_rules"] and not new[0]["transitional_rules"]
    assert [r for r, _ in c.candidates(old + new, T2)] == new
    assert [r for r, _ in c.candidates(old + new, T1)] == old
    assert not list(c.candidates(old, date(2020, 12, 31), transition_ids=[old[0]["version_id"]]))
    assert all(
        status == "transition_evidence_only"
        for _, status in c.candidates(old, T2, transition_ids=[old[0]["version_id"]])
    )
    assert len(list(c.candidates(old + new, T2, transition_ids=[old[0]["version_id"]]))) == len(
        old + new
    )
    assert not V1.contains(T2) and V2.contains(T2)


@pytest.mark.parametrize("num,start,end", [(0, T1, T2), (1, T2, T2), (1, T2, T1)])
def test_bad_interval(num, start, end):
    with pytest.raises(c.StructureError):
        c.Version(num, start, end)


def test_authorized_revision_is_bound_to_hash():
    spec = dict(number=2, valid_from=T2.isoformat(), valid_to=None, provision_hash="abc")
    assert c.version_for(DOC, "p", "abc", {"p": spec}) == V2
    with pytest.raises(c.StructureError):
        c.version_for(DOC, "p", "changed", {"p": spec})
    with pytest.raises(c.StructureError):
        c.version_for(replace(DOC, valid_to=T2), "p", "abc", {"p": spec})


def test_no_overwrite_even_out_of_order():
    db = sqlite3.connect(":memory:")
    c.init_registry(db)
    a, b = chunks(), chunks(V2, TEXT + "nouveau")
    for rows in [b, a, a, b]:
        c.register(db, rows)
    assert db.execute("SELECT COUNT(*) FROM points").fetchone()[0] == len(a + b)
    with pytest.raises(c.StructureError, match="changed"):
        c.register(db, chunks(V1, TEXT + "changed"))
    with pytest.raises(c.StructureError, match="Overlapping"):
        c.register(db, chunks(c.Version(3, T1)))
    db.close()


def test_real_qdrant_local_does_not_overwrite_siblings_or_old_version():
    client = QdrantClient(":memory:")
    try:
        client.create_collection(
            "test", vectors_config=models.VectorParams(size=2, distance=models.Distance.COSINE)
        )
        a, b = chunks(), chunks(V2, TEXT + "new")
        for batch in [a, b, b]:
            client.upsert(
                "test",
                points=[
                    models.PointStruct(id=r["qdrant_point_id"], vector=[1.0, 0.0], payload=r)
                    for r in batch
                ],
            )
        got, _ = client.scroll("test", limit=len(a + b) + 1)
        assert {p.id: p.payload for p in got} == {r["qdrant_point_id"]: r for r in a + b}
    finally:
        client.close()


@pytest.mark.parametrize(
    "change", [dict(ocr=True), dict(needs_review=True), dict(content_hash="wrong")]
)
def test_no_unreviewed_content(change):
    with pytest.raises(c.StructureError):
        chunks(**change)


def test_review_exceptions_fail_closed():
    row = dict(
        block(),
        doc_slug="nd_283_2026",
        needs_review=True,
        hierarchy_path=["Chương I", "Điều 1", "Điểm a"],
    )
    digest = c.REVIEWED["nd_283_2026"]
    assert c.reviewed_reason(row, digest) == "unnumbered_lead_no_inferred_clause"
    assert c.reviewed_reason(row, "other") is None
    assert c.reviewed_reason(dict(row, ocr=True), digest) is None
    assert c.reviewed_reason(dict(row, hierarchy_path=["Chương I", "Điều 2"]), digest) is None


@pytest.mark.parametrize(
    "change",
    [dict(role="consolidated"), dict(last_verified_at=None), dict(official_source_url=None)],
)
def test_reject_reference_or_unverified_source(change):
    with pytest.raises(c.StructureError):
        list(c.chunk_block(replace(DOC, **change), block(), [], V1))


def test_annex_area_retains_source_and_round_trips(tmp_path):
    doc = next(
        d for d in load_legal_manifest().get_required_documents() if d.doc_slug == "nd_74_2024"
    )
    area = dict(
        number=1, verbatim_text=TEXT, start=0, end=len(TEXT), content_hash=c.sha256(TEXT.encode())
    )
    raw = json.dumps(dict(doc_slug=doc.doc_slug, areas=[area])).encode()
    (tmp_path / "blocks.jsonl").write_bytes(b"")
    (tmp_path / "tables.json").write_bytes(raw)
    counts = Counter()
    result = dict(blocks_sha256=c.sha256(b""), tables_sha256=c.sha256(raw))
    rows = list(c.eligible(tmp_path, result, counts))
    assert counts["areas"] == 1
    pages = [dict(file="annex.pdf", page=1, start=0, end=len(TEXT))]
    chunks = list(c.chunk_block(doc, rows[0], pages, c.Version(1, doc.valid_from, doc.valid_to)))
    assert chunks[0]["provision_id"] == "74-2024-ND-CP_PL_1"
    assert chunks[0]["verbatim_text"] == TEXT


def test_chapter_number_never_substituted_in_source():
    doc = next(
        d for d in load_legal_manifest().get_required_documents() if d.doc_slug == "nd_145_2020"
    )
    source = dict(
        block(),
        doc_slug=doc.doc_slug,
        kind="article",
        needs_review=True,
        hierarchy_path=["Chương XI", "Điều 114"],
    )
    pages = [dict(file="b.pdf", page=11, start=0, end=len(TEXT))]
    row = next(
        c.chunk_block(
            doc, source, pages, c.Version(1, doc.valid_from), digest=c.REVIEWED[doc.doc_slug]
        )
    )
    assert row["hierarchy_path"] == source["hierarchy_path"]
    assert "Chương XI" not in row["embedding_text"] and "Điều 114" in row["embedding_text"]
    assert row["numbering_note"] == "duplicate_chapter_use_article"
