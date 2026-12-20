"""Synthetic regression checks. No OCR binaries, downloads or local corpus required."""

import json
import pytest

from src.ingestion import parse_snapshot as snap, scan_pages
from src.ingestion.legal_parser import StructureError, parse_legal_text, validate_structure
from src.ingestion.wage_tables import extract_tables
from src.ingestion.manifest import load_legal_manifest


def test_all_required_documents_have_counts():
    required = {d.doc_slug for d in load_legal_manifest().get_required_documents()}
    assert set(snap.DAY4 | snap.ADDITIONAL) == required


def test_missing_space_is_scoped_to_source():
    text = "Điều 7. Tên\n1.Người A\n2. Người B\n1.234 đồng"
    blocks = parse_legal_text(text, doc_number="84/2015/QH13")
    assert [b.number for b in blocks if b.kind == "clause"] == ["1", "2"]
    assert blocks[1].verbatim_text.startswith("1.Người")
    assert len(parse_legal_text(text, doc_number="other")) == 2


TABLE = (
    """Điều 3. Bảng
1. Mức lương
(đồng/tháng) (đồng/giờ)
Vùng I 5.000.000 25.000
Vùng II 4.500.000
"""
    + "\f"
    + """2
  22.000
Vùng III 4.000.000 20.000
Vùng IV 3.500.000 18.000
PHỤ LỤC II: Khu vực
1. Vùng I
2. Vùng II
3. Vùng III
4. Vùng IV
Điều 8. Chỉ là nội dung phụ lục
"""
)


def tables(body):
    text, pages = snap.prepare_pages([("dummy.pdf", body)])
    blocks = parse_legal_text(text, doc_number="dummy")
    result = extract_tables("nd_74_2024", blocks, [p["start"] for p in pages])
    for span in result["rates"] + result["areas"]:
        assert text[span["start"] : span["end"]] == span["verbatim_text"]
    return result


def test_table_row_spanning_pages_and_annex():
    result = tables(TABLE)
    second = result["rates"][1]
    assert (second["monthly_vnd"], second["hourly_vnd"]) == (4500000, 22000)
    assert (second["first_page_index"], second["last_page_index"]) == (0, 1)
    assert "Điều 8." in result["areas"][-1]["verbatim_text"]


@pytest.mark.parametrize(
    "bad, replacement",
    [
        ("22.000", "22.OOO"),
        ("Vùng II ", "Vùng I "),
        ("25.000", "21.000"),
        ("đồng/giờ", "đồng/ngày"),
        ("4. Vùng IV", "5. Vùng IV"),
    ],
)
def test_table_requires_complete_ordered_values(bad, replacement):
    with pytest.raises(StructureError):
        tables(TABLE.replace(bad, replacement))


def test_scans_quote_amended_articles_without_indexing_them():
    text = "Điều 1. Sửa\n“Điều 15a. Thử\n1. Nội dung\nĐiều 20b. Thử”\nĐiều 2. Hết"
    blocks = parse_legal_text(text, doc_number="dummy", article_only=True)
    assert validate_structure(blocks, text, expected_articles=2) == {"article": 2}
    assert all(b.embedding_text is None for b in blocks)
    assert "Điều 20b" in blocks[0].verbatim_text


def test_ocr_model_mismatch(tmp_path):
    (tmp_path / "vie.traineddata").write_bytes(b"wrong")
    with pytest.raises(StructureError, match="model"):
        scan_pages.recognize(tmp_path / "mock.pdf", tmp_path, forms=False)


def fake_source(tmp_path, slug):
    doc = next(d for d in load_legal_manifest().get_required_documents() if d.doc_slug == slug)
    (tmp_path / "mock.pdf").write_bytes(b"source")
    assets = [
        dict(
            method="audited_supplement",
            path="mock.pdf",
            content_hash=snap.crawler.sha256(b"source"),
        )
    ]
    folder = tmp_path / "out"
    folder.mkdir()
    return folder, tmp_path, doc, assets


def test_ocr_blocks_held_and_page_anchors_enforced(tmp_path, monkeypatch):
    slug = "luat_57_2026"
    args = fake_source(tmp_path, slug)
    pages = {i: "text" for i in range(1, 10)}
    pages[1] = "Điều 1. Tên"
    pages[9] = "Điều 2. Kết thúc"
    monkeypatch.setitem(scan_pages.PDF_HASHES, slug, args[-1][0]["content_hash"])
    monkeypatch.setattr(scan_pages, "recognize", lambda *args, **kwargs: pages)
    stats = snap._parse_one(*args, ocr_dir=tmp_path)
    assert stats["review_blocks"] == 2 and stats["ocr_pages"] == 9
    for line in (args[0] / "blocks.jsonl").read_text("utf8").splitlines():
        row = json.loads(line)
        assert row["ocr"] and row["needs_review"] and row["embedding_text"] is None
    pages[9], pages[8] = pages[8], pages[9]
    with pytest.raises(StructureError, match="anchors"):
        snap._parse_one(*args, ocr_dir=tmp_path)


def test_transition_applies_to_descendants_only(tmp_path, monkeypatch):
    args = fake_source(tmp_path, "luat_bhxh_2024")
    monkeypatch.setitem(snap.ADDITIONAL, "luat_bhxh_2024", 2)
    monkeypatch.setattr(
        snap,
        "extract_pdf",
        lambda _: (
            "Điều 1. Quy định chuyển\ntiếp\n1. Mốc\na) Trước\nĐiều 2. Khác\n1. Quy định chuyển tiếp ở trên"
        ).encode(),
    )
    stats = snap._parse_one(*args, ocr_dir=tmp_path)
    assert stats["transition_articles"] == ["Điều 1"]
    rows = (args[0] / "blocks.jsonl").read_text("utf8").splitlines()
    assert [json.loads(row)["transition"] for row in rows] == [True, True, True, False, False]


@pytest.mark.parametrize("prefix", ["Luật này đã được", "Luật này được"])
def test_promulgation_stays_out_of_last_clause(prefix):
    text = f"Điều 1. Tên\n1. Nội dung\n{prefix} Quốc hội nước Cộng hòa xã hội chủ nghĩa Việt Nam"
    blocks = parse_legal_text(text, doc_number="dummy")
    assert blocks[-1].kind == "signature"
    assert blocks[-2].verbatim_text == "1. Nội dung\n"
