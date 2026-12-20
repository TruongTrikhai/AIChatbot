"""Synthetic parser fixtures. No evaluation data or system PDF binaries needed."""

import json
import unicodedata
from pathlib import Path
from dataclasses import replace

import pytest

from src.ingestion import parse_snapshot as snapshot
from src.ingestion.legal_parser import (
    StructureError,
    numbering_warnings,
    parse_legal_text,
    validate_structure,
)
from src.ingestion.manifest import load_legal_manifest


def parse(text):
    return parse_legal_text(
        text, doc_number="1/TEST", valid_from="2025-01-01", valid_to="2026-01-01"
    )


def test_lossless_hierarchy_and_lead_in():
    text = (
        "Căn cứ ...\r\nPHẦN THỨ NHẤT\r\nChương III\r\nMục 1\r\n"
        "Điều 1. Tên\r\nĐoạn dẫn:\r\n1. Các mục:\r\na) Một\r\nb) Hai\r\n"
        "2) Sau\r\nĐiều 2: Khác\r\nNội dung\r\n"
    )
    blocks = parse(text)
    assert "".join(b.verbatim_text for b in blocks) == text
    assert validate_structure(blocks, text, expected_articles=2)["point"] == 2
    assert not numbering_warnings(blocks)
    article, clause, point = blocks[4:7]
    assert article.verbatim_text.endswith("Đoạn dẫn:\r\n")
    assert clause.verbatim_text == "1. Các mục:\r\n"
    assert point.hierarchy_path == (
        "Phần thứ nhất",
        "Chương III",
        "Mục 1",
        "Điều 1",
        "Khoản 1",
        "Điểm a",
    )
    assert point.embedding_text.endswith("\n" + point.verbatim_text)
    assert "Chương III" in point.embedding_text and "2026-01-01" in point.embedding_text
    assert "1/TEST" not in point.verbatim_text
    assert blocks[-1].hierarchy_path[-1] == "Điều 2"
    assert blocks[0].embedding_text is None


def test_inserted_article_alternate_numbering_and_decomposed_unicode():
    text = "".join(f"Điều {i}. Nội dung\n" for i in range(1, 36))
    text += unicodedata.normalize(
        "NFD", "Điều 35a. Bổ sung\n(1) Dẫn\n(a) A\nb. B\nc) C\nd) D\nđ) Đ\ne) E\n"
    )
    text += "Khoản 2. Mới\n2a. Bổ sung\nĐiều 36. Cuối"
    blocks = parse(text)
    assert validate_structure(blocks, text)["article"] == 37
    assert [b.number for b in blocks if b.kind == "point"] == list("abcdđe")
    assert any(b.hierarchy_path == ("Điều 35a", "Khoản 2a") for b in blocks)
    assert not numbering_warnings(blocks)
    assert "".join(b.verbatim_text for b in blocks) == text


def test_decimals_money_and_cross_references_are_not_markers():
    text = (
        "Điều 1. Quy định\n1. Số tiền\n2.5 triệu\n3.400.000 đồng\n"
        "Chương IV của Nghị định này.\nĐiều 9 của Luật khác.\nMục 3 của chương ấy.\n"
    )
    assert [b.kind for b in parse(text)] == ["article", "clause"]


@pytest.mark.parametrize(
    "quoted",
    [
        "“Điều 8. Điều mới\n1. Văn bản “dẫn” kèm theo\n2. Cuối.”",
        '"1. Danh sách\na) Đoạn A\nb) Đoạn B."',
    ],
)
def test_embedded_amendment_belongs_to_parent(quoted):
    text = f"Điều 1. Sửa đổi\n1. Thay như sau:\n{quoted}\n2. Mục mới\nĐiều 2. Hiệu lực"
    b = parse(text)
    assert validate_structure(b, text) == {"article": 2, "clause": 2}
    assert quoted in b[1].verbatim_text


def test_annex_forms_do_not_overwrite_main_articles():
    text = (
        "Điều 1. Chính\nPhụ lục I ban hành kèm theo Nghị định này.\n"
        "TM. CHÍNH PHỦ\nPHỤ LỤC I\nĐiều 1. Mẫu\n1. ...\nPhụ lục II\nVùng I    1.000"
    )
    b = parse(text)
    assert validate_structure(b, text) == {"article": 1, "signature": 1, "appendix": 2}
    assert b[-1].verbatim_text.endswith("Vùng I    1.000")
    assert all(k.embedding_text is None for k in b[1:])


@pytest.mark.parametrize(
    "text",
    [
        "Văn bản thiếu cấu trúc",
        "Điều 1. A\nĐiều 3. C",
        "Điều 1. A\nĐiều 1. A",
        "Điều 1. A\n1. Trùng\n1. Mới",
        "Điều 1. Đổi\n“Điều 2. Chưa đóng",
        "Điều 1. A\nĐiều 1b. B\nĐiều 1a. C",
    ],
)
def test_structural_failure(text):
    with pytest.raises(StructureError):
        validate_structure(parse(text), text)


def test_detect_missing_end_or_corrupt_slice():
    text = "Điều 1. Tên\nNội dung"
    b = parse(text)
    with pytest.raises(StructureError):
        validate_structure(b, text, expected_articles=2)
    with pytest.raises(StructureError):
        validate_structure([replace(b[0], verbatim_text="changed")], text)


def test_irregular_numbering_does_not_fabricate_a_clause():
    text = "Điều 1. Dẫn\nDòng đầu\na) A\nb) B\n2. Đoạn sau"
    b = parse(text)
    assert [r.number for r in b if r.kind == "clause"] == ["2"]
    assert b[1].hierarchy_path == ("Điều 1", "Điểm a")
    assert ("Điều 1",) in numbering_warnings(b)


def test_repeated_and_conflicting_chapter_names():
    text = (
        "Chương XI\nCHUNG\nĐiều 1. A\nChương XI\n CHUNG \nĐiều 2. B\n" "Chương XI\nKHÁC\nĐiều 3. C"
    )
    b = parse(text)
    assert validate_structure(b, text)["continuation"] == 1
    assert numbering_warnings(b) == {("Chương XI",): "Conflicting heading"}


def test_pages_and_page_numbers():
    parts = [
        (
            "a.pdf",
            "Điều 1. Qua\n\f2   CÔNG BÁO/Số 3 + 4/Ngày 1-01-2026\ntrang\n(Xem tiếp theo Công báo số 5 + 6)\n\f",
        ),
        ("b.pdf", "Lời của nhà xuất bản\n(Tiếp theo Công báo số 3 + 4)\nĐiều 2. Kết thúc\f\f"),
    ]
    text, pages = snapshot.prepare_pages(parts)
    assert text == "Điều 1. Qua\ntrang\nĐiều 2. Kết thúc\n"
    assert pages[1]["file"] == "a.pdf" and pages[1]["page"] == 2
    assert text[pages[2]["start"] :] == "Điều 2. Kết thúc\n"
    with pytest.raises(StructureError):
        snapshot.prepare_pages([("scan.pdf", "\f  \n\f")])


def test_reference_anchors_do_not_change_source_or_create_embeddings():
    text = "Điều 61. A\n3.33 Người A\nĐiều 62. Khác\n3.33 người"
    b = parse_legal_text(text, doc_number="18/VBHN-VPQH", reference_only=True)
    assert [r.number for r in b if r.kind == "clause"] == ["3"]
    assert all(r.embedding_text is None for r in b)
    assert "".join(r.verbatim_text for r in b) == text


def test_snapshot_flags_numbering_and_preserves_provenance(tmp_path, monkeypatch):
    law = load_legal_manifest().get_required_documents()[0]
    folder = tmp_path / "parsed"
    folder.mkdir()
    (tmp_path / "part.pdf").write_bytes(b"pdf")
    assets = [
        {
            "method": "audited_supplement",
            "path": "part.pdf",
            "content_hash": snapshot.crawler.sha256(b"pdf"),
        }
    ]
    monkeypatch.setitem(snapshot.DAY4, law.doc_slug, 2)
    monkeypatch.setattr(
        snapshot, "extract_pdf", lambda _: "Điều 1. Mở\n2. Số lạ\fĐiều 2. Đúng\n".encode()
    )
    report = snapshot._parse_one(folder, tmp_path, law, assets)
    blocks = [json.loads(r) for r in (folder / "blocks.jsonl").read_text("utf8").splitlines()]
    assert report["reconstructed"] and report["numbering_warnings"]
    assert blocks[0]["needs_review"] and blocks[1]["embedding_text"] is None
    assert blocks[-1]["first_page_index"] == 1 and blocks[-1]["embedding_text"]
    assert (folder / "part.pdf.txt").read_bytes().startswith("Điều 1".encode())
    with pytest.raises(StructureError):
        snapshot._parse_one(folder, tmp_path, law, [])
    (tmp_path / "part.pdf").write_bytes(b"changed")
    with pytest.raises(StructureError):
        snapshot._parse_one(folder, tmp_path, law, assets)


GOLDEN = json.loads((Path(__file__).parent / "fixtures/legal_parser.json").read_text("utf8"))


@pytest.mark.parametrize("golden", GOLDEN, ids=lambda row: row["id"])
def test_golden_boundaries_and_ancestry(golden):
    source = golden["text"]
    blocks = parse(source)
    validate_structure(blocks, source, expected_articles=golden["articles"])
    assert [[b.kind, "/".join(b.hierarchy_path), b.verbatim_text] for b in blocks] == golden[
        "spans"
    ]
    assert "".join(b.verbatim_text for b in blocks).encode() == source.encode()
    assert not numbering_warnings(blocks)


@pytest.mark.parametrize(
    "numbers", [("1", "3", "4"), ("1", "1", "3"), ("1", "3", "2"), ("0a", "1", "2")]
)
def test_wrong_sequence_with_expected_count(numbers):
    text = "".join(f"Điều {n}. Tên\n" for n in numbers)
    with pytest.raises(StructureError):
        validate_structure(parse(text), text, expected_articles=3)


@pytest.mark.parametrize(
    "path",
    [
        ("Điều 1", "Khoản 1", "Điểm a"),
        ("Chương I", "Điều 2", "Khoản 1", "Điểm a"),
        ("Chương I", "Điều 1", "Khoản 2", "Điểm a"),
        ("Chương I", "Điều 1", "Khoản 1", "Điểm b"),
    ],
)
def test_same_text_wrong_parent_or_label(path):
    text = "Chương I\nĐiều 1. Tên\n1. Nội dung\na) Điểm\n"
    blocks = parse(text)
    blocks[-1] = replace(blocks[-1], hierarchy_path=path)
    with pytest.raises(StructureError, match="hierarchy"):
        validate_structure(blocks, text, expected_articles=1)
