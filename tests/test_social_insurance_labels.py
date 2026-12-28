"""Exercise enabled social insurance dates and scope with synthetic drafts."""

import pytest

from src.utils.check_contract_block import validate


def draft(when):
    return dict(
        sample_id="X",
        query_text="Mẫu",
        scenario_group_id="G",
        paraphrase_family_id="P",
        annotator="fixture",
        reference_answer="text",
        split="unassigned",
        pilot_only=False,
        topic="social_insurance",
        review_status="draft",
        difficulty="medium",
        query_date="2026-12-20",
        event_date=when,
        applicable_date=when,
        temporal_regime="current",
        expected_action="answer",
        required_missing_facts=[],
        abstain_reason_code=None,
        required_evidence_sets=[["41-2024-QH15_D36_K1_v1", "159-2025-ND-CP_D5_K1_v1"]],
        evidence_cardinality="multi",
    )


def check(row):
    blocks = [
        dict(
            kind="clause",
            number="1",
            hierarchy_path=[f"Điều {n}", "Khoản 1"],
            doc_number=doc,
            needs_review=False,
        )
        for n, doc in [(36, "41/2024/QH15"), (5, "159/2025/NĐ-CP"), (9, "45/2019/QH14")]
    ]
    return validate([row], [], blocks, topic="social_insurance")


def test_exact_boundary_and_previous_day():
    assert check(draft("2025-07-01"))["unique_evidence_ids"] == 2
    before = draft("2025-06-30")
    with pytest.raises(ValueError):
        check(before)
    before.update(
        expected_action="abstain",
        required_evidence_sets=[],
        evidence_cardinality="none",
        temporal_regime="out_of_coverage",
        abstain_reason_code="out_of_temporal_coverage",
    )
    assert check(before)["expected_action"] == {"abstain": 1}


def test_unrelated_effective_document():
    row = draft("2025-07-01")
    row["required_evidence_sets"][0][1] = "45-2019-QH14_D9_K1_v1"
    with pytest.raises(ValueError, match="ineffective"):
        check(row)
