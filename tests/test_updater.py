"""Offline updater scenarios. These invented snippets have no legal significance."""

import json
from pathlib import Path

import pytest

from src.ingestion.crawler import sha256
from src.ingestion.legal_parser import StructureError
from src.ingestion.updater import build, compare, load_snapshot, simulate_clause

BASE = [
    ("article", ["Điều 1"], "Điều 1. Tiêu đề\n"),
    ("clause", ["Điều 1", "Khoản 1"], "1. Mẫu.\n"),
    ("clause", ["Điều 1", "Khoản 2"], "2. Nội dung khác.\n"),
]
CLAUSE = "1-2026-QH16_D1_K1"


def render(folder: Path, parts=BASE, *, stale=False, held=False, manifest="manifest"):
    source = folder / "fixture"
    source.mkdir(parents=True)
    blocks = []
    full = ""
    for kind, path, text in parts:
        blocks.append(
            dict(
                kind=kind,
                hierarchy_path=path,
                doc_number="1/2026/QH16",
                doc_slug="fixture",
                role="current",
                verbatim_text=text,
                start=len(full),
                end=len(full) + len(text),
                content_hash=sha256(text.encode()) if not stale else "0" * 64,
                first_page_index=0,
                last_page_index=0,
                ocr=held,
                needs_review=held,
                transition=False,
            )
        )
        full += text
    raw = "".join(json.dumps(b) + "\n" for b in blocks).encode()
    (source / "blocks.jsonl").write_bytes(raw)
    (source / "prepared.txt").write_bytes(full.encode())
    doc = dict(
        doc_number="1/2026/QH16",
        doc_slug="fixture",
        role="current",
        reconstructed=True,
        sources=[{"pdf_sha256": "mock"}],
        blocks_sha256=sha256(raw),
        prepared_sha256=sha256(full.encode()),
        tables_sha256=None,
        blocks=len(parts),
    )
    report = folder / "report.json"
    report.write_text(
        json.dumps(dict(run_id=folder.name, documents=[doc], manifest_sha256=manifest)),
        encoding="utf8",
    )
    return report


def test_one_modified_clause_does_not_invalidate_following_offsets(tmp_path):
    old = render(tmp_path / "old")
    candidate = BASE.copy()
    candidate[1] = (*BASE[1][:2], "1. Một nội dung dài hơn.\n")
    new = render(tmp_path / "new", candidate)
    result = build(old, new, tmp_path / "reports")
    summary = json.loads(result.read_bytes())
    assert summary["pending"] == 1
    assert summary["provision_changes"] == {"modified": 1}
    assert summary["publish_allowed"] is False
    queue = (result.parent / "review_queue.jsonl").read_bytes()
    assert sha256(queue) == summary["queue_sha256"]
    item = json.loads(queue)
    assert item["key"] == CLAUSE and item["status"] == "pending_human_review"
    assert item["decision"] is None and item["reviewer"] is None
    assert item["before"]["content_hash"] != item["after"]["content_hash"]
    assert any("dài hơn" in line for line in item["patch"])
    assert not item["simulation"]


def test_immutable_simulation_and_noop(tmp_path):
    old = render(tmp_path / "a")
    original = load_snapshot(old)
    result = build(old, None, tmp_path / "runs", simulate=CLAUSE)
    second = build(old, None, tmp_path / "runs", simulate=CLAUSE)
    assert result.parent != second.parent
    assert (
        json.loads(result.read_bytes())["queue_sha256"]
        == json.loads(second.read_bytes())["queue_sha256"]
    )
    assert json.loads((result.parent / "review_queue.jsonl").read_bytes())["simulation"]
    assert original == load_snapshot(old)
    control = build(old, old, tmp_path / "runs")
    assert json.loads(control.read_bytes())["pending"] == 0
    assert (control.parent / "review_queue.jsonl").read_bytes() == b""


def test_point_addition_and_removal(tmp_path):
    a = load_snapshot(render(tmp_path / "a"))
    more = BASE + [("point", ["Điều 1", "Khoản 2", "Điểm đ"], "đ) Mục mới.\n")]
    b = load_snapshot(render(tmp_path / "b", more))
    (item,) = compare(a, b)
    assert item["key"] == "1-2026-QH16_D1_K2_ddd"
    assert item["change"] == "added" and item["before"] is None
    (removed,) = compare(b, a)
    assert removed["change"] == "removed" and removed["after"] is None


def test_identical_document_resegmentation(tmp_path):
    a = load_snapshot(render(tmp_path / "a", BASE + [("signature", [], "Ký tên\n")]))
    b = load_snapshot(render(tmp_path / "b", BASE[:2] + [(*BASE[2][:2], BASE[2][2] + "Ký tên\n")]))
    changes = list(compare(a, b))
    assert len(changes) == 2
    assert all(x["change"] == "resegmented" for x in changes)


def test_ineligible_or_unknown_clause_not_simulated(tmp_path):
    doc = load_snapshot(render(tmp_path / "a", held=True))
    for pid in [CLAUSE, "1-2026-QH16_D1", "missing"]:
        with pytest.raises(StructureError):
            simulate_clause(doc, pid)
    clear = load_snapshot(render(tmp_path / "b", manifest="other"))
    assert [d["scope"] for d in compare(doc, clear)] == ["manifest"] + ["provision"] * 3


@pytest.mark.parametrize("error", ["blocks", "prepared", "hash", "duplicate", "empty", "path"])
def test_fail_before_writing_queue(tmp_path, error):
    original = render(tmp_path / "a")
    candidate = render(
        tmp_path / "b", BASE + [BASE[1]] if error == "duplicate" else BASE, stale=error == "hash"
    )
    if error in ("blocks", "prepared"):
        path = (
            candidate.parent / "fixture" / ("blocks.jsonl" if error == "blocks" else "prepared.txt")
        )
        path.write_bytes(path.read_bytes() + b" ")
    if error in ("empty", "path"):
        info = json.loads(candidate.read_bytes())
        if error == "empty":
            info["documents"] = []
        else:
            info["documents"][0]["doc_slug"] = "../a"
        candidate.write_bytes(json.dumps(info).encode())
    with pytest.raises(StructureError):
        build(original, candidate, tmp_path / "runs")
    assert not (tmp_path / "runs").exists()
