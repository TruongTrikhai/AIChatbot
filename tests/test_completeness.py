"""Corrupt stored outputs without changing the number of main articles."""

import json

import pytest

from src.ingestion import completeness as check
from src.ingestion import parse_snapshot as snap
from src.ingestion.legal_parser import StructureError
from src.ingestion.manifest import load_legal_manifest


def law(slug):
    return next(d for d in load_legal_manifest().get_required_documents() if d.doc_slug == slug)


@pytest.fixture
def parsed(tmp_path, monkeypatch):
    doc = law("blld_2019")
    folder = tmp_path / doc.doc_slug
    folder.mkdir()
    (tmp_path / "a.pdf").write_bytes(b"pdf")
    assets = [
        {"path": "a.pdf", "method": "audited_supplement", "content_hash": check.sha256(b"pdf")}
    ]
    monkeypatch.setitem(snap.DAY4, doc.doc_slug, 2)
    monkeypatch.setattr(
        snap,
        "extract_pdf",
        lambda _: "Điều 1. A\n1. Nội dung\f2\nqua trang\nĐiều 2. B\n2. Bất thường".encode(),
    )
    stats = snap._parse_one(folder, tmp_path, doc, assets, ocr_dir=tmp_path)
    return folder, stats, assets, doc


def test_rebuild_raw_extracts(parsed):
    stats = check.audit_document(*parsed)
    assert stats["reconstructed"] and stats["review_blocks"] == 2 and stats["pages"] == 2
    (parsed[0] / "a.pdf.txt").write_bytes(b"other")
    with pytest.raises(StructureError, match="Hash"):
        check.audit_document(*parsed)


@pytest.mark.parametrize("key", ["start", "end", "file", "page"])
def test_page_gaps_overlaps_and_wrong_source(parsed, key):
    path = parsed[0] / "pages.json"
    pages = json.loads(path.read_bytes())
    pages[1][key] = 0
    path.write_text(json.dumps(pages), encoding="utf8")
    with pytest.raises(StructureError, match="Page map"):
        check.audit_document(*parsed)


@pytest.mark.parametrize(
    "index, key, corrupt",
    [
        (1, "last_page_index", 0),
        (1, "first_page_index", 1),
        (1, "content_hash", "stale"),
        (1, "doc_number", "other"),
        (1, "transition", True),
        (1, "embedding_text", "wrong header\n1. Nội dung\nqua trang\n"),
        (-1, "needs_review", False),
        (-1, "embedding_text", "exposed"),
        (0, "ocr", True),
    ],
)
def test_even_if_file_hash_is_updated(parsed, index, key, corrupt):
    path = parsed[0] / "blocks.jsonl"
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    rows[index][key] = corrupt
    raw = "".join(json.dumps(row) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    parsed[1]["blocks_sha256"] = check.sha256(raw)
    with pytest.raises(StructureError):
        check.audit_document(*parsed)


def test_shifted_cell_same_number_of_rows():
    doc = law("nd_74_2024")
    text = "Điều 3. A\n1. đồng/tháng đồng/giờ\n"
    for i, region in enumerate(("I", "II", "III", "IV")):
        text += f"Vùng {region} {6-i}.000.000 {30-i}.000\n"
    text += "Phụ lục\n1. A\n2. B\n3. C\n4. D"
    blocks = snap.parse_legal_text(text, doc_number=doc.doc_number)
    table = dict(
        snap.wage_tables.extract_tables(doc.doc_slug, blocks, [0]),
        doc_slug=doc.doc_slug,
        doc_number=doc.doc_number,
        valid_from=doc.valid_from.isoformat(),
        valid_to=doc.valid_to.isoformat(),
    )
    check.check_tables(table, blocks, [0], doc)
    table["rates"][1]["hourly_vnd"] = table["rates"][0]["hourly_vnd"]
    with pytest.raises(StructureError, match="Wage"):
        check.check_tables(table, blocks, [0], doc)
