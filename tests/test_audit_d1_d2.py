"""Các ca hồi quy từ kiểm toán D1–D2. Không truy cập mạng hay ghi vào ledger thật."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
import csv
import json
import subprocess

import pytest
import yaml

from configs.settings import PROJECT_ROOT, LLMConfig, RetrievalConfig
from src.ingestion.manifest import load_legal_manifest
from src.utils.compute_logger import (
    ComputeRunRecord,
    append_run,
    check_planned_run,
    load_runs,
    summarize_cu_by_stage,
)


@pytest.fixture
def run():
    return ComputeRunRecord(
        run_id="pilot-1",
        day="D28",
        stage="pilot",
        model_revision="test",
        hardware="mock",
        started_at="2026-12-20T01:00:00Z",
        ended_at="2026-12-20T01:30:00Z",
        gpu_hours=0.5,
        input_tokens=10,
        output_tokens=0,
        tokens_per_second=0.1,
        peak_vram_mb=256,
        cu_before=200,
        cu_after=198,
        cu_used=2,
        artifact_path="mock",
        status="success",
    )


def test_real_ignore_rules():
    if not (PROJECT_ROOT / ".git").exists():
        pytest.skip("Bản sao không có metadata Git")
    paths = [
        "data/eval/blind_test.jsonl",
        "data/eval/nested/samples.json",
        ".kaggle/access_token",
        "kaggle.json",
        ".env",
        "plans/test.md",
        "oauth_creds.json",
    ]
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--", *paths],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert set(result.stdout.splitlines()) == set(paths)


def test_settings_repr_redacts_keys():
    assert "example-secret" not in repr(LLMConfig(api_key="example-secret"))
    assert "example-secret" not in repr(RetrievalConfig(qdrant_api_key="example-secret"))


@pytest.mark.parametrize(
    "changes",
    [
        {"run_id": " "},
        {"cu_used": float("nan")},
        {"cu_before": float("inf")},
        {"gpu_hours": float("nan")},
        {"cu_after": -1},
        {"cu_used": 0},
        {"stage": "buffer"},
        {"stage": "kaggle_free"},
        {"stage": "local_cpu"},
        {"input_tokens": -1},
    ],
)
def test_invalid_run_rejected_before_write(run, changes, tmp_path):
    path = tmp_path / "budget.csv"
    with pytest.raises(ValueError):
        append_run(replace(run, **changes), path)
    assert not path.exists()


def test_nonempty_ledger_preflight_and_buffer(run, tmp_path):
    path = tmp_path / "budget.csv"
    append_run(run, path)
    check_planned_run("pilot", 8, path)
    with pytest.raises(ValueError, match="Vượt trần"):
        check_planned_run("pilot", 8.01, path)
    with pytest.raises(ValueError, match="Trùng run_id"):
        append_run(run, path)
    assert len(load_runs(path)) == 1
    append_run(replace(run, run_id="b", stage="buffer", status="success | reason=retry"), path)
    append_run(replace(run, run_id="kg", stage="kaggle_free", cu_used=0, cu_after=200), path)
    assert sum(summarize_cu_by_stage(path).values()) == 4
    assert load_runs(path)[1]["status"].endswith("reason=retry")


@pytest.mark.parametrize("bad", ["unknown_stage", "nan", "duplicate"])
def test_ledger_detects_corrupt_history(run, tmp_path, bad):
    path = tmp_path / "budget.csv"
    append_run(run, path)
    lines = path.read_text(encoding="utf8").splitlines()
    if bad == "duplicate":
        lines.append(lines[1])
    else:
        fields = lines[1].split(",")
        fields[2 if bad == "unknown_stage" else 14] = bad
        lines[1] = ",".join(fields)
    path.write_text("\n".join(lines) + "\n", encoding="utf8")
    with pytest.raises(ValueError, match="dòng"):
        append_run(replace(run, run_id="2"), path)


def test_concurrent_writers_share_stage_limit(run, tmp_path):
    path = tmp_path / "budget.csv"

    def attempt(n):
        try:
            append_run(replace(run, run_id=str(n), cu_after=194, cu_used=6), path)
        except ValueError as exc:
            assert "Vượt trần" in str(exc)
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(attempt, [1, 2])) == 1
    assert summarize_cu_by_stage(path)["pilot"] == 6


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        ("2024-06-30", False),
        ("2024-07-01", True),
        ("2025-12-31", True),
        ("2026-01-01", False),
    ],
)
def test_closed_coverage_and_exclusive_document_end(day, expected):
    m = load_legal_manifest()
    t = "wage_overtime"
    m.topics[t] = replace(m.topics[t], supported_to=date(2025, 12, 31))
    d = date.fromisoformat(day)
    doc = next(x for x in m.documents if x.doc_slug == "nd_74_2024")
    assert m.check_topic_coverage(t, d)[0] is expected
    assert doc.is_effective_on(d) is expected
    assert bool(m.get_effective_documents(d, topic=t)) is expected


def test_disabled_unknown_and_unapproved_do_not_leak_sources():
    m = load_legal_manifest()
    day = date(2026, 12, 19)
    assert not m.get_effective_documents(day, "unknown")
    assert not replace(m, approved_for_ingestion=False).get_effective_documents(day)
    for t, cfg in m.topics.items():
        m.topics[t] = replace(cfg, enabled=False)
        assert not m.get_effective_documents(day, t)
    assert not m.get_effective_documents(day)


def test_consolidation_is_reference_only():
    m = load_legal_manifest()
    doc = next(x for x in m.documents if x.doc_slug == "blld_vbhn_18_2026")
    assert not doc.is_effective_on(doc.issued_date)
    assert doc not in m.get_effective_documents(doc.issued_date, "leave")
    assert doc not in m.get_effective_documents(date(2026, 2, 11), "leave", True)
    assert doc in m.get_effective_documents(doc.issued_date, "leave", True)


@pytest.mark.parametrize(
    ("location", "field", "value"),
    [
        ("root", "approved_for_ingestion", "false"),
        ("root", "verified_on", None),
        ("root", "verified_on", "2999-01-01"),
        ("root", "stale_after_days", -1),
        ("root", "documents", []),
        ("topic", "enabled", "false"),
        ("doc", "required", "false"),
        ("doc", "role", "historical"),
        ("doc", "last_verified_at", "2999-01-01"),
        ("doc", "official_pdf_urls", []),
        ("doc", "text_source_url", "https://not-congbao.example.org/"),
        ("doc", "official_source_url", "http://vanban.chinhphu.vn/"),
        ("doc", "official_pdf_urls", ["https://datafiles.chinhphu.vn.example.org/a.pdf"]),
    ],
)
def test_bad_manifest_rejected(tmp_path, location, field, value):
    raw = yaml.safe_load((PROJECT_ROOT / "configs/legal_manifest.yaml").read_text(encoding="utf8"))
    targets = {"root": raw, "doc": raw["documents"][0], "topic": raw["topics"]["leave"]}
    targets[location][field] = value
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf8")
    with pytest.raises(ValueError):
        load_legal_manifest(path)


def test_guideline_example_matches_evidence_and_dates():
    text = (PROJECT_ROOT / "docs/annotation_guideline.md").read_text(encoding="utf8")
    sample = json.loads(text.split("```json")[1].split("```")[0])
    assert sample["evidence_cardinality"] == "multi"
    assert all(len(set(group)) >= 2 for group in sample["required_evidence_sets"])
    assert sample["event_date"] and not sample["event_start"] and not sample["event_end"]
    assert {"abstain_reason_code", "out_of_scope_domain", "escalate_reason"} <= sample.keys()


def test_amendment_links_and_topic_routing():
    m = load_legal_manifest()
    docs = {d.doc_slug: d for d in m.documents}
    assert "41/2024/QH15" not in docs["blld_2019"].amended_by
    assert "41/2024/QH15" in docs["luat_atvsld_2015"].amended_by
    for topic in ("leave", "wage_overtime", "social_insurance"):
        law = docs["luat_52_2026"]
        assert law not in m.get_effective_documents(date(2027, 2, 28), topic)
        assert law in m.get_effective_documents(date(2027, 3, 1), topic)


def test_d2_source_inventory():
    with (PROJECT_ROOT / "docs/source_checks_d2.csv").open(encoding="utf8", newline="") as f:
        inventory = list(csv.DictReader(f))
    assert len({r["snapshot"] for r in inventory}) == len(inventory)
    for row in inventory:
        assert len(bytes.fromhex(row["sha256"])) == 32
    # Chỉ so sánh các văn bản đã đối chiếu trong đợt D2.
    audited = {row["doc_slug"] for row in inventory}
    docs = {d.doc_slug: d for d in load_legal_manifest().documents}
    assert len(audited) == 17
    for slug in audited:
        doc = docs[slug]
        rows = [r for r in inventory if r["doc_slug"] == slug]
        primary = {r["url_or_portal"] for r in rows if r["source"] == "vanban"}
        assert primary == {doc.official_source_url, *doc.official_pdf_urls}
        gazette = {r["url_or_portal"] for r in rows if r["source"] == "congbao"}
        assert gazette == ({doc.text_source_url} if doc.text_source_url else set())
