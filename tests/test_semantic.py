"""D24 semantic verifier helpers: NLI thresholds, rubric schema, metrics and split."""

from datetime import date
from decimal import Decimal
import json

import pytest

from src.rag.query_router import Facts
from src.rag.semantic import (
    RubricJudge,
    Thresholds,
    aggregate_nli_scores,
    classify_scores,
    confusion_matrix,
    facts_payload,
    macro_f1,
    matrix_rates,
    rubric_messages,
    softmax3,
)
from src.rag.verifier import Citation, Claim
from src.utils.verifier_cases import CORPUS, DEADLINE, cases, evaluate


def _claim():
    return Claim(
        claim_id="T1",
        claim_text=DEADLINE["verbatim_text"],
        evidence_version_ids=(DEADLINE["version_id"],),
        citations=(
            Citation(
                chunk_id=DEADLINE["chunk_id"],
                doc_number=DEADLINE["doc_number"],
                quote=DEADLINE["verbatim_text"],
            ),
        ),
    )


def test_softmax_is_stable_and_validated():
    low = softmax3([0, 0, 0])
    assert all(abs(x - 1 / 3) < 1e-9 for x in low)
    assert sum(softmax3([1000, 1000, 1000])) == pytest.approx(1.0)
    assert sum(softmax3([float("-1000"), 0, 1000])) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        softmax3([1, 2])
    with pytest.raises(ValueError):
        softmax3([float("nan"), 0, 0])


def test_aggregate_takes_max_across_passages_and_concatenation():
    scores = aggregate_nli_scores([[0.9, 0.05, 0.05], [0.1, 0.1, 0.8]], [0.7, 0.1, 0.2])
    assert scores == {
        "supported": 0.9,
        "insufficient": 0.1,
        "contradicted": 0.8,
    }
    no_concat = aggregate_nli_scores([[0.2, 0.7, 0.1]])
    assert no_concat["insufficient"] == 0.7
    with pytest.raises(ValueError):
        aggregate_nli_scores([[1.5, 0.0, 0.0]])
    with pytest.raises(ValueError):
        aggregate_nli_scores([])


def test_threshold_classification_is_safety_first():
    t = Thresholds(supported=0.8, contradicted=0.8)
    assert (
        classify_scores({"supported": 0.8, "contradicted": 0.7, "insufficient": 0.1}, t)
        == "supported"
    )
    assert (
        classify_scores({"supported": 0.8, "contradicted": 0.8, "insufficient": 0.1}, t)
        == "contradicted"
    )
    assert (
        classify_scores({"supported": 0.5, "contradicted": 0.7, "insufficient": 0.1}, t)
        == "insufficient"
    )
    assert (
        classify_scores({"supported": 0.99, "contradicted": 0.99, "insufficient": 0.0}, t)
        == "contradicted"
    )
    with pytest.raises(ValueError):
        Thresholds(supported=1.1, contradicted=0.5)


def test_facts_payload_is_json_serialisable():
    payload = facts_payload(
        Facts(applicable_date=date(2026, 1, 1), hourly_wage=Decimal("50000"), night=False)
    )
    assert payload == {
        "applicable_date": "2026-01-01",
        "hourly_wage": "50000",
        "night": False,
    }
    json.dumps(payload)


def test_rubric_messages_include_claim_facts_and_passages():
    messages = rubric_messages(
        _claim(), "Phiếu?", Facts(worker_group="X"),
        (DEADLINE["verbatim_text"], "Nguồn 2"),
    )
    assert messages[0]["role"] == "system"
    payload = json.loads(messages[1]["content"])
    assert payload["claim"]["claim_id"] == "T1"
    assert payload["question"] == "Phiếu?"
    assert payload["confirmed_facts"] == {"worker_group": "X"}
    assert [p["text"] for p in payload["passages"]] == [DEADLINE["verbatim_text"], "Nguồn 2"]
    assert "supported" in messages[0]["content"] and "contradicted" in messages[0]["content"]


def test_rubric_judge_repairs_once_and_fails_closed():
    seen = []

    def generate(messages, schema):
        seen.append(schema)
        if len(seen) == 1:
            return "not json"
        return json.dumps({"verdict": "contradicted", "reason_code": "contradicted_number"})

    judge = RubricJudge(generate)
    assert judge(_claim(), "", Facts(), (DEADLINE["verbatim_text"],)) == "contradicted"
    assert judge.calls == 2 and judge.repairs == 1
    assert judge.history[-1]["verdict"] == "contradicted"
    assert seen and seen[0]["properties"]["verdict"]["enum"] == [
        "supported", "contradicted", "insufficient",
    ]
    broken = RubricJudge(lambda messages, schema: "not json")
    assert broken(_claim(), "", Facts(), (DEADLINE["verbatim_text"],)) == "insufficient"
    assert broken.calls == 2 and broken.last_reason == "invalid_rubric_output"


def test_confusion_metrics_match_the_d16_report():
    report, predictions = evaluate(cases())
    assert len(predictions) == 56
    assert matrix_rates(report["matrix"])["false_support_rate"] == report["false_support_rate"]
    assert matrix_rates(report["matrix"])["false_rejection_rate"] == report["false_rejection_rate"]
    perfect = confusion_matrix(
        ["supported", "contradicted", "insufficient"],
        ["supported", "contradicted", "insufficient"],
    )
    assert macro_f1(perfect) == 1.0
    assert macro_f1(report["matrix"]) == pytest.approx(0.5357142857142857)


def test_d24_split_and_reachable_counts_are_frozen():
    from src.utils.check_verifier_d24 import _semantic_ids, split_ids

    rows = cases()
    ids = _semantic_ids(rows)
    assert len(ids) == 34
    calibration, reporting = split_ids(ids)
    assert len(calibration) == len(reporting) == 17
    assert set(calibration) | set(reporting) == set(ids)
    assert not set(calibration) & set(reporting)
    assert all(int(cid[1:]) % 2 == 0 for cid in calibration)
    assert all(r["review_status"] == "pending_human" for r in rows)
    assert len(CORPUS) == 12


def test_rubric_judge_fails_closed_when_generator_raises():
    def boom(messages, schema):
        raise OSError("server unavailable")

    judge = RubricJudge(boom)
    assert judge(_claim(), "", Facts(), (DEADLINE["verbatim_text"],)) == "insufficient"
    assert judge.calls == 0 and judge.repairs == 1
    assert judge.last_reason == "invalid_rubric_output"
