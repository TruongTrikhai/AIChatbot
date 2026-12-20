"""Validate the checks without exposing private evaluation questions to CI."""

from copy import deepcopy
import pytest

from src.utils.check_contract_block import validate


DOC = "45/2019/QH14"
REF = "45-2019-QH14_D1_K1_v1"
BLOCKS = [
    {
        "doc_number": DOC,
        "kind": "clause",
        "number": "1",
        "hierarchy_path": ["Điều 1", "Khoản 1"],
        "needs_review": False,
    }
]
PILOT = [
    {
        "query_text": "Mẫu cũ!",
        "scenario_group_id": "P",
        "paraphrase_family_id": "F",
        "sample_id": "S",
    }
]


@pytest.fixture
def draft():
    return dict(
        sample_id="test",
        query_text="Câu kiểm thử",
        scenario_group_id="G1",
        paraphrase_family_id="A1",
        split="unassigned",
        pilot_only=False,
        topic="contract_probation",
        reviewer=None,
        review_status="draft",
        annotator="mock",
        query_date="2026-01-01",
        event_date="2021-01-01",
        applicable_date="2021-01-01",
        temporal_regime="current",
        difficulty="easy",
        reference_answer="sample",
        expected_action="answer",
        required_missing_facts=[],
        abstain_reason_code=None,
        evidence_cardinality="single",
        required_evidence_sets=[[REF]],
    )


def test_all_supported_actions_are_exclusive(draft):
    other = dict(draft, evidence_cardinality="none", required_evidence_sets=[])
    unclear = dict(
        other,
        query_text="B",
        sample_id="two",
        expected_action="clarify",
        required_missing_facts=["worker_group"],
    )
    old = dict(
        other,
        query_text="C",
        sample_id="three",
        expected_action="abstain",
        temporal_regime="out_of_coverage",
        event_date="2020-12-31",
        applicable_date="2020-12-31",
        abstain_reason_code="out_of_temporal_coverage",
    )
    result = validate([draft, unclear, old], PILOT, BLOCKS)
    assert result["groups"] == result["unique_evidence_ids"] == 1
    assert result["expected_action"] == {"answer": 1, "clarify": 1, "abstain": 1}
    assert "Câu kiểm thử" not in str(result)


@pytest.mark.parametrize(
    "bad",
    [
        {"query_text": " MẪU   CŨ "},
        {"scenario_group_id": "P"},
        {"paraphrase_family_id": "F"},
        {"split": "blind_test"},
        {"pilot_only": True},
        {"reviewer": "fake"},
        {"temporal_regime": "out_of_coverage"},
        {"applicable_date": "2026-01-01"},
        {"event_date": "2020-12-31", "applicable_date": "2020-12-31"},
        {"required_evidence_sets": [[]]},
        {"required_evidence_sets": [[REF, REF]]},
        {"required_evidence_sets": [[REF], [REF]]},
        {"required_evidence_sets": [[REF], [REF[:-1] + "2"]]},
        {"evidence_cardinality": "multi"},
        {"expected_action": "abstain"},
        {"expected_action": "clarify"},
        {"expected_calculation": {"value": 42}},
        {"required_missing_facts": ["x"]},
    ],
)
def test_reject_leakage_conflicting_actions_and_bad_references(draft, bad):
    with pytest.raises(ValueError):
        validate([dict(draft, **bad)], PILOT, BLOCKS)


def test_duplicate_or_review_blocked_provision(draft):
    with pytest.raises(ValueError):
        validate([draft], PILOT, BLOCKS * 2)
    held = deepcopy(BLOCKS)
    held[0]["needs_review"] = True
    with pytest.raises(ValueError):
        validate([draft], PILOT, held)
