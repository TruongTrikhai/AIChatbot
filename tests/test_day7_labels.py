"""Severance examples assume eligibility and service time net of exclusions."""

import json
from hashlib import sha256

import pytest

from src.utils.check_contract_block import _check_severance, check_evidence

REFS = [
    "45-2019-QH14_D46_K1_v1",
    "45-2019-QH14_D46_K2_v1",
    "45-2019-QH14_D46_K3_v1",
    "145-2020-ND-CP_D8_K3_v1",
]


def example(months, result):
    return dict(
        rule_id="eligible_severance_net_months",
        rule_version="draft-1",
        unit="VND",
        inputs=dict(eligible=True, net_months=months, average_salary_6_months="8000000"),
        expected_result=result,
    )


@pytest.mark.parametrize(
    "months,expected",
    [("12", "4000000"), ("13", "6000000"), ("18", "6000000"), ("19", "8000000"), ("24", "8000000")],
)
def test_severance_net_months(months, expected):
    _check_severance(example(months, expected), [REFS])


@pytest.mark.parametrize(
    "field,value",
    [
        ("eligible", False),
        ("net_months", "0"),
        ("net_months", "6.1"),
        ("average_salary_6_months", "NaN"),
        ("net_months", 6),
    ],
)
def test_reject_unclear_inputs(field, value):
    calc = example("6", "2000000")
    calc["inputs"][field] = value
    with pytest.raises(ValueError):
        _check_severance(calc, [REFS])


def test_incomplete_basis_or_wrong_result():
    with pytest.raises(ValueError, match="evidence"):
        _check_severance(example("6", "2000000"), [REFS, REFS[:-1]])
    with pytest.raises(ValueError, match="result"):
        _check_severance(example("7", "2000000"), [REFS])


def test_actual_chunk_dates_and_missing_ids(tmp_path):
    report = tmp_path / "report.json"
    path = tmp_path / "chunks.jsonl"
    raw = json.dumps(
        dict(version_id="item", valid_from="2021-01-01", valid_to="2026-01-01")
    ).encode()
    path.write_bytes(raw)
    report.write_text(
        json.dumps(dict(input_sha256="parse", chunks_sha256=sha256(raw).hexdigest())),
        encoding="utf8",
    )
    row = dict(required_evidence_sets=[["item"]], applicable_date="2025-12-31")
    assert check_evidence([row], report, "parse") == 1
    with pytest.raises(ValueError, match="interval"):
        check_evidence([dict(row, applicable_date="2026-01-01")], report, "parse")
    with pytest.raises(ValueError, match="Missing"):
        check_evidence([dict(row, required_evidence_sets=[["other"]])], report, "parse")
    path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="match"):
        check_evidence([row], report, "parse")
