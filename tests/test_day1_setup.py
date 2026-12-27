"""Unit tests kiểm chứng đầu ra Ngày 1 (D1 — F01, F15, V21-05, V21-07, V21-08)."""

from __future__ import annotations

from pathlib import Path
import pytest
import yaml

from configs.settings import PROJECT_ROOT, ComputeBudgetCaps, make_qdrant_point_id, settings
from src.utils.compute_logger import (
    COMPUTE_CSV_COLUMNS,
    ComputeRunRecord,
    append_run,
    load_runs,
    summarize_cu_by_stage,
)


def test_required_project_files_exist() -> None:
    expected = [
        "README.md",
        ".gitignore",
        ".env.example",
        "pyproject.toml",
        "requirements.txt",
        "requirements-lock.txt",
        "requirements-gpu.txt",
        "configs/settings.py",
        "configs/legal_manifest.yaml",
        "configs/release_criteria.yaml",
        "logs/compute_budget.csv",
        ".github/workflows/ci.yml",
        ".github/workflows/weekly_source_check.yml",
    ]
    for rel in expected:
        assert (PROJECT_ROOT / rel).exists(), f"Thiếu file bắt buộc của Ngày 1: {rel}"


def test_gitignore_blocks_secrets_and_raw_artifacts() -> None:
    content = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in [".env", "kaggle.json", "*.gguf", "data/qdrant_storage/", "!logs/compute_budget.csv"]:
        assert pattern in content


def test_compute_budget_single_source_of_truth() -> None:
    caps = settings.compute
    assert caps.pilot_pool == 10.0
    assert caps.embedding_training == 20.0
    assert caps.reranker_training == 20.0
    assert caps.qlora_v1 == 45.0
    assert caps.qlora_v2_optional == 25.0
    assert caps.eval_and_export == 20.0
    assert caps.active_cap == 140.0
    assert caps.buffer == 60.0
    assert caps.total_cap == 200.0


def test_qdrant_point_id_uniqueness_across_chunks_and_versions() -> None:
    p1 = make_qdrant_point_id("45-2019-QH14_D35_K1_v1", "c01")
    p2 = make_qdrant_point_id("45-2019-QH14_D35_K1_v1", "c02")
    p3 = make_qdrant_point_id("45-2019-QH14_D35_K1_v2", "c01")
    assert p1 == make_qdrant_point_id("45-2019-QH14_D35_K1_v1", "c01")
    assert len({p1, p2, p3}) == 3


def test_legal_manifest_schema_and_no_fake_verification_dates() -> None:
    manifest = yaml.safe_load((PROJECT_ROOT / "configs/legal_manifest.yaml").read_text(encoding="utf-8"))
    assert "approved_for_ingestion" in manifest
    assert "topics" in manifest and len(manifest["topics"]) >= 4
    for topic_cfg in manifest["topics"].values():
        assert "supported_from" in topic_cfg
        assert "supported_to" in topic_cfg
        assert isinstance(topic_cfg["enabled"], bool)

    doc_numbers = {doc["doc_number"] for doc in manifest["documents"]}
    assert "45/2019/QH14" in doc_numbers
    assert "293/2025/NĐ-CP" in doc_numbers
    assert "74/2024/NĐ-CP" in doc_numbers
    assert "74/2025/QH15" in doc_numbers
    assert "38/2013/QH13" in doc_numbers

    for doc in manifest["documents"]:
        if doc["verification_status"] == "verified":
            assert doc["last_verified_at"] is not None, "Văn bản đã verified phải có ngày xác minh thực tế"
            assert doc["official_source_url"], "Văn bản đã verified phải có URL nguồn chính thống"
        else:
            assert doc["last_verified_at"] is None, "Không được điền ngày xác minh giả khi chưa verified"


def test_release_criteria_are_frozen_and_have_three_tiers() -> None:
    criteria = yaml.safe_load((PROJECT_ROOT / "configs/release_criteria.yaml").read_text(encoding="utf-8"))
    assert criteria["frozen_before_blind_test"] is True and criteria["frozen_at"]
    tiers = criteria["release_tiers"]
    assert "tier_1_research_report" in tiers
    assert "tier_2_scoped_prototype" in tiers
    assert "tier_3_public_service" in tiers
    assert tiers["tier_3_public_service"]["out_of_scope_for_45d_mvp"] is True


def test_compute_budget_csv_header_and_cap_enforcement(tmp_path: Path) -> None:
    # Kiểm tra file thật trong logs/compute_budget.csv đúng schema V21-07
    path = PROJECT_ROOT / "logs/compute_budget.csv"
    assert path.is_file()
    load_runs(path)  # Xác thực kể cả khi sổ đã có các lần chạy thật.

    # Kiểm tra ghi run & chặn vượt trần trên file tạm
    tmp_csv = tmp_path / "compute_budget.csv"
    rec_ok = ComputeRunRecord(
        run_id="run_pilot_001",
        day="D28",
        stage="pilot",
        model_revision="BAAI/bge-m3",
        hardware="Colab L4",
        started_at="2026-12-20T01:00:00Z",
        ended_at="2026-12-20T01:30:00Z",
        gpu_hours=0.5,
        input_tokens=10000,
        output_tokens=0,
        tokens_per_second=120.0,
        peak_vram_mb=14200,
        cu_before=200.0,
        cu_after=197.5,
        cu_used=2.5,
        artifact_path="hf://private/pilot",
        status="success",
    )
    append_run(rec_ok, csv_path=tmp_csv, caps=ComputeBudgetCaps())
    assert summarize_cu_by_stage(tmp_csv)["pilot"] == pytest.approx(2.5)

    rec_overflow = ComputeRunRecord(
        run_id="run_pilot_002",
        day="D33",
        stage="pilot",
        model_revision="Qwen/Qwen2.5-7B-Instruct",
        hardware="Colab L4",
        started_at="2026-12-21T01:00:00Z",
        ended_at="2026-12-21T03:00:00Z",
        gpu_hours=2.0,
        input_tokens=50000,
        output_tokens=20000,
        tokens_per_second=40.0,
        peak_vram_mb=19500,
        cu_before=197.5,
        cu_after=188.5,
        cu_used=9.0,  # 2.5 + 9.0 = 11.5 > 10.0 cap
        artifact_path="drive://dryrun",
        status="success",
    )
    with pytest.raises(ValueError, match="Vượt trần ngân sách stage 'pilot'"):
        append_run(rec_overflow, csv_path=tmp_csv, caps=ComputeBudgetCaps())

    assert len(COMPUTE_CSV_COLUMNS) == 17
