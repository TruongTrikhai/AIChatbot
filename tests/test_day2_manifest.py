"""Unit tests kiểm chứng đầu ra Ngày 2 (D2 — F01, F02, V21-01, V21-05, V21-08)."""

from __future__ import annotations

from datetime import date, timedelta
import pytest

from configs.settings import PROJECT_ROOT
from src.ingestion.manifest import load_legal_manifest


def test_plans_directory_is_ignored_by_git() -> None:
    gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "plans/" in gitignore


def test_day2_manifest_is_verified_and_approved_for_ingestion() -> None:
    manifest = load_legal_manifest()
    assert manifest.approved_for_ingestion is True
    assert manifest.verified_on is not None and manifest.verified_on <= date.today()
    assert manifest.stale_after_days == 30

    required_docs = manifest.get_required_documents()
    assert len(required_docs) >= 15

    doc_numbers = {doc.doc_number for doc in required_docs}
    expected_numbers = {
        "45/2019/QH14",
        "18/VBHN-VPQH",
        "52/2026/QH16",
        "145/2020/NĐ-CP",
        "283/2026/NĐ-CP",
        "12/2022/NĐ-CP",
        "293/2025/NĐ-CP",
        "74/2024/NĐ-CP",
        "399/2026/NĐ-CP",
        "41/2024/QH15",
        "158/2025/NĐ-CP",
        "159/2025/NĐ-CP",
        "74/2025/QH15",
        "374/2025/NĐ-CP",
        "38/2013/QH13",
        "84/2015/QH13",
        "57/2026/QH16",
    }
    assert expected_numbers.issubset(doc_numbers)

    for doc in required_docs:
        assert doc.verification_status == "verified"
        assert doc.last_verified_at is not None and doc.last_verified_at <= manifest.verified_on
        assert doc.official_source_url is not None
        assert doc.official_source_url.startswith("https://vanban.chinhphu.vn/")
        assert len(doc.official_pdf_urls) >= 1
        assert not doc.is_stale(manifest.verified_on, manifest.stale_after_days)


def test_topic_coverage_boundaries_v21_05() -> None:
    manifest = load_legal_manifest()

    # Core topics
    assert manifest.check_topic_coverage("contract_probation", date(2021, 1, 1)) == (True, "supported")
    assert manifest.check_topic_coverage("contract_probation", date(2020, 12, 31)) == (
        False,
        "out_of_temporal_coverage",
    )

    # Wage/minimum wage coverage starts at NĐ 74/2024 (2024-07-01)
    assert manifest.check_topic_coverage("wage_overtime", date(2024, 6, 30)) == (
        False,
        "out_of_temporal_coverage",
    )
    assert manifest.check_topic_coverage("wage_overtime", date(2024, 7, 1)) == (True, "supported")

    # Social insurance coverage starts at Luật BHXH 2024 (2025-07-01)
    assert manifest.check_topic_coverage("social_insurance", date(2025, 6, 30)) == (
        False,
        "out_of_temporal_coverage",
    )
    assert manifest.check_topic_coverage("social_insurance", date(2025, 7, 1)) == (True, "supported")

    # Unemployment insurance covers both Luật 2013 (from 2015-01-01) and Luật 2025 (from 2026-01-01)
    assert manifest.check_topic_coverage("unemployment_insurance", date(2015, 1, 1)) == (True, "supported")
    assert manifest.check_topic_coverage("unemployment_insurance", date(2014, 12, 31)) == (
        False,
        "out_of_temporal_coverage",
    )
    assert manifest.check_topic_coverage("unknown_domain", date(2026, 12, 19)) == (False, "unknown_topic")


@pytest.mark.parametrize(
    ("query_date", "topic", "expected_in", "expected_out"),
    [
        # Mốc chuyển giao Lương tối thiểu vùng: 74/2024 -> 293/2025 -> 399/2026
        (date(2025, 12, 31), "wage_overtime", {"74/2024/NĐ-CP"}, {"293/2025/NĐ-CP", "399/2026/NĐ-CP"}),
        (date(2026, 1, 1), "wage_overtime", {"293/2025/NĐ-CP"}, {"74/2024/NĐ-CP", "399/2026/NĐ-CP"}),
        (date(2026, 12, 19), "wage_overtime", {"293/2025/NĐ-CP"}, {"74/2024/NĐ-CP", "399/2026/NĐ-CP"}),
        (date(2027, 1, 1), "wage_overtime", {"399/2026/NĐ-CP"}, {"74/2024/NĐ-CP", "293/2025/NĐ-CP"}),
        # Mốc chuyển giao Xử phạt VPHC: 12/2022 -> 283/2026 (hiệu lực 10/09/2026)
        (date(2026, 9, 9), "termination", {"12/2022/NĐ-CP"}, {"283/2026/NĐ-CP"}),
        (date(2026, 9, 10), "termination", {"283/2026/NĐ-CP"}, {"12/2022/NĐ-CP"}),
        # Mốc chuyển giao Luật Việc làm: 38/2013 -> 74/2025 + 374/2025 (hiệu lực 01/01/2026)
        (date(2025, 12, 31), "unemployment_insurance", {"38/2013/QH13"}, {"74/2025/QH15", "374/2025/NĐ-CP"}),
        (date(2026, 1, 1), "unemployment_insurance", {"74/2025/QH15", "374/2025/NĐ-CP"}, {"38/2013/QH13", "52/2026/QH16"}),
        # Văn bản đã ban hành nhưng chưa hiệu lực tại 2026-12-19 -> chỉ có hiệu lực từ 2027-03-01
        (date(2026, 12, 19), "leave", {"45/2019/QH14", "84/2015/QH13"}, {"57/2026/QH16"}),
        (date(2027, 3, 1), "leave", {"45/2019/QH14", "84/2015/QH13", "57/2026/QH16"}, set()),
    ],
)
def test_exclusive_valid_to_and_upcoming_documents(
    query_date: date,
    topic: str,
    expected_in: set[str],
    expected_out: set[str],
) -> None:
    manifest = load_legal_manifest()
    active_numbers = {
        doc.doc_number for doc in manifest.get_effective_documents(query_date, topic=topic)
    }
    assert expected_in.issubset(active_numbers)
    assert active_numbers.isdisjoint(expected_out)


def test_stale_source_detection() -> None:
    manifest = load_legal_manifest()
    doc = manifest.documents[0]
    boundary = doc.last_verified_at + timedelta(days=30)
    assert not doc.is_stale(boundary, stale_after_days=30)
    assert doc.is_stale(boundary + timedelta(days=1), stale_after_days=30)


def test_day2_documentation_artifacts_exist_with_core_sections() -> None:
    guideline_path = PROJECT_ROOT / "docs" / "annotation_guideline.md"
    verification_path = PROJECT_ROOT / "docs" / "source_verification_d2.md"

    assert guideline_path.exists()
    assert verification_path.exists()

    guideline = guideline_path.read_text(encoding="utf-8")
    for required_term in [
        "scenario_group_id",
        "required_evidence_sets",
        "expected_action",
        "clarify",
        "abstain",
        "out_of_scope",
        "escalate",
        "Annotation Pilot",
        "applicable_date",
    ]:
        assert required_term in guideline

    verification = verification_path.read_text(encoding="utf-8")
    for doc_num in ["283/2026/NĐ-CP", "399/2026/NĐ-CP", "18/VBHN-VPQH", "158/2025/NĐ-CP", "374/2025/NĐ-CP"]:
        assert doc_num in verification
