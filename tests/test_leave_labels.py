"""Check first-year leave arithmetic and evidence with synthetic rows."""

import pytest

from src.utils.check_contract_block import validate


def sample():
    return dict(
        sample_id="X",
        query_text="Example",
        scenario_group_id="G",
        paraphrase_family_id="P",
        annotator="fixture",
        reference_answer="text",
        split="unassigned",
        pilot_only=False,
        topic="leave",
        review_status="draft",
        difficulty="hard",
        query_date="2026-05-01",
        event_date=None,
        applicable_date="2026-05-01",
        temporal_regime="current",
        expected_action="calculate",
        required_missing_facts=[],
        abstain_reason_code=None,
        required_evidence_sets=[
            ["45-2019-QH14_D113_K1_v1", "45-2019-QH14_D113_K2_v1", "145-2020-ND-CP_D66_K1_v1"]
        ],
        evidence_cardinality="multi",
        expected_calculation=dict(
            rule_id="first_year_annual_leave",
            rule_version="draft-1",
            inputs=dict(category="normal", credited_months="4", seniority_days="0"),
            expected_result="4",
            unit="day",
        ),
    )


def check(row):
    blocks = [
        dict(
            doc_number=doc,
            kind="clause",
            number=n,
            hierarchy_path=[f"Điều {a}", f"Khoản {n}"],
            needs_review=False,
        )
        for doc, a, n in [
            ("45/2019/QH14", 113, "1"),
            ("45/2019/QH14", 113, "2"),
            ("145/2020/NĐ-CP", 66, "1"),
        ]
    ]
    return validate([row], [], blocks, topic="leave")


def test_leave_calculation():
    row = sample()
    assert check(row)["unique_evidence_ids"] == 3
    calc = row["expected_calculation"]
    calc["inputs"].update(category="hazardous", credited_months="6")
    calc["expected_result"] = "7"
    assert check(row)["expected_action"] == {"calculate": 1}


@pytest.mark.parametrize(
    "key,value",
    [
        ("unit", "hour"),
        ("expected_result", 4),
        ("expected_result", "5"),
        ("rule_id", "weekday_daytime_ot"),
        ("category", "unknown"),
        ("credited_months", "0"),
        ("credited_months", "12"),
        ("credited_months", "3.5"),
        ("seniority_days", "1"),
        ("category", "hazardous"),
    ],
)
def test_no_implicit_rounding_or_wrong_regime(key, value):
    row = sample()
    calc = row["expected_calculation"]
    target = calc if key in calc else calc["inputs"]
    target[key] = value
    with pytest.raises(ValueError, match="leave"):
        check(row)


def test_incomplete_alternative_evidence():
    row = sample()
    refs = row["required_evidence_sets"]
    refs.append(refs[0][:-1])
    with pytest.raises(ValueError, match="evidence"):
        check(row)
