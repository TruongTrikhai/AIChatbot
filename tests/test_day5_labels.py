"""Synthetic wage draft validation. No evaluation samples in the repository."""

import pytest

from src.utils.check_contract_block import validate


def clause(doc, article):
    return dict(
        doc_number=doc,
        kind="clause",
        number="1",
        needs_review=False,
        hierarchy_path=[f"Điều {article}", "Khoản 1"],
    )


def draft():
    return dict(
        query_text="Mẫu",
        scenario_group_id="G",
        paraphrase_family_id="P",
        sample_id="X",
        split="unassigned",
        pilot_only=False,
        topic="wage_overtime",
        review_status="draft",
        annotator="fixture",
        difficulty="hard",
        reference_answer="text",
        applicable_date="2026-02-01",
        event_date=None,
        query_date="2026-02-01",
        expected_action="calculate",
        temporal_regime="current",
        required_missing_facts=[],
        abstain_reason_code=None,
        evidence_cardinality="multi",
        required_evidence_sets=[["45-2019-QH14_D98_K1_v1", "145-2020-ND-CP_D55_K1_v1"]],
        expected_calculation=dict(
            rule_id="weekly_rest_daytime_ot",
            rule_version="draft-1",
            inputs=dict(hourly_wage="20", hours="1.25", day_type="weekly_rest", night=False),
            expected_result="50",
            unit="VND",
        ),
    )


def check(row, prior=None):
    blocks = [clause("45/2019/QH14", 98), clause("145/2020/NĐ-CP", 55), clause("74/2024/NĐ-CP", 3)]
    return validate([row], prior or [], blocks, topic="wage_overtime")


def test_exact_decimal_and_prior_block_leakage():
    assert check(draft())["expected_action"] == {"calculate": 1}
    with pytest.raises(ValueError):
        check(draft(), [dict(draft(), sample_id="previous", query_text="Other")])


@pytest.mark.parametrize(
    "key,value",
    [
        ("expected_result", "49.99"),
        ("expected_result", 50),
        ("unit", "USD"),
        ("hours", "NaN"),
        ("hours", "-1"),
        ("night", True),
        ("day_type", "weekday"),
    ],
)
def test_wrong_calculation(key, value):
    row = draft()
    calc = row["expected_calculation"]
    target = calc if key in calc else calc["inputs"]
    target[key] = value
    with pytest.raises(ValueError):
        check(row)


def test_both_ot_references_required():
    row = draft()
    row["required_evidence_sets"][0].pop()
    row["evidence_cardinality"] = "single"
    with pytest.raises(ValueError, match="OT"):
        check(row)


def test_old_decree_at_exclusive_boundary():
    row = dict(
        draft(),
        expected_action="answer",
        expected_calculation=None,
        required_evidence_sets=[["74-2024-ND-CP_D3_K1_v1"]],
        evidence_cardinality="single",
        temporal_regime="historical",
        applicable_date="2025-12-31",
        event_date="2025-12-31",
    )
    assert check(row)["samples"] == 1
    with pytest.raises(ValueError, match="regime"):
        check(dict(row, temporal_regime="current"))
    with pytest.raises(ValueError, match="ineffective"):
        check(dict(row, applicable_date="2026-01-01", event_date="2026-01-01"))
