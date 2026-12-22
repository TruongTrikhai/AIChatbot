from datetime import date
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from src.rag.query_router import Facts
from src.rag.verifier import Claim, Citation, Verifier
from src.utils.verifier_cases import DEADLINE, TICKETS, VALUE, CORPUS, OLD, cases, evaluate, source


def claim_for(*rows):
    return Claim(
        claim_id="one",
        claim_text=rows[0]["verbatim_text"],
        evidence_version_ids=tuple(r["version_id"] for r in rows),
        citations=tuple(
            Citation(chunk_id=r["chunk_id"], doc_number=r["doc_number"], quote=r["verbatim_text"])
            for r in rows
        ),
    )


DAY = date(2026, 1, 1)
SAMPLES = cases()


@pytest.mark.parametrize("case", SAMPLES, ids=lambda c: c["claim"]["claim_id"] + "-" + c["group"])
def test_fictional_case(case):
    claim = Claim.model_validate_json(json.dumps(case["claim"]))
    retrieved = {cid: CORPUS[cid] for cid in case["retrieved"]}
    result = Verifier(CORPUS).check(
        claim,
        retrieved,
        date.fromisoformat(case["applicable_date"]),
        required=case["required"],
        question=case["question"],
    )
    if case["expected_reason"]:
        assert result.reason_code == case["expected_reason"]
    if case["expected"] != "supported":
        assert result.verdict != "supported"
    elif len(claim.citations) == 1 and claim.claim_text == claim.citations[0].quote:
        assert result.verdict == "supported"


def test_control_and_error_counts_are_independent_of_blind_data():
    assert (
        len(
            {
                json.dumps({**r, "claim": {**r["claim"], "claim_id": ""}}, sort_keys=True)
                for r in SAMPLES
            }
        )
        == len(SAMPLES)
        == 56
    )
    assert all(r["review_status"] == "pending_human" for r in SAMPLES)
    report, predictions = evaluate(SAMPLES)
    assert len(predictions) == 56
    assert report["groups"]["control"] == 8
    assert report["matrix"]["contradicted"]["insufficient"] == 18
    assert report["false_support_rate"] == 0
    assert report["false_rejection_rate"] == 0.25


@pytest.mark.parametrize(
    "update",
    [
        dict(verdict="supported"),
        dict(reason_code="trusted"),
        dict(claim_id="  "),
        dict(claim_text="\n"),
        dict(evidence_version_ids=()),
        dict(evidence_version_ids=("a", "b")),
        dict(citations=()),
        dict(claim_id=1),
    ],
)
def test_no_forged_verdict_or_unpaired_evidence(update):
    with pytest.raises(ValidationError):
        Claim.model_validate({**claim_for(DEADLINE).model_dump(), **update})


def test_duplicate_chunk_and_empty_quote():
    with pytest.raises(ValidationError):
        claim_for(DEADLINE, DEADLINE)
    with pytest.raises(ValidationError):
        Citation(chunk_id="a", doc_number="b", quote="  ")


def test_changed_retrieved_source_and_conflicting_fact():
    verifier = Verifier(CORPUS)
    judge = Mock(return_value="supported")
    changed = {DEADLINE["chunk_id"]: dict(DEADLINE, source_url="https://example.invalid/fake")}
    assert (
        verifier.check(claim_for(DEADLINE), changed, DAY, judge=judge).reason_code
        == "source_mismatch"
    )
    wrong_day = Facts(applicable_date=date(2024, 5, 1))
    assert (
        verifier.check(claim_for(DEADLINE), CORPUS, DAY, facts=wrong_day, judge=judge).level == "L2"
    )
    judge.assert_not_called()


def test_version_overlap_is_detected_even_if_not_retrieved():
    other = source(1, "X", version=3, start="2025-12-01")
    verifier = Verifier({**CORPUS, other["chunk_id"]: other})
    assert verifier.check(claim_for(DEADLINE), CORPUS, DAY).reason_code == "ambiguous_version"
    assert verifier.check(claim_for(OLD), CORPUS, date(2024, 8, 1)).verdict == "supported"


def test_fragment_or_parent_does_not_establish_complete_provision():
    part = dict(DEADLINE, chunk_id=DEADLINE["version_id"] + "_c02")
    child = dict(TICKETS, parent_provision_id=DEADLINE["provision_id"])
    for additional in (part, child):
        verifier = Verifier({**CORPUS, additional["chunk_id"]: additional})
        assert (
            verifier.check(claim_for(DEADLINE), CORPUS, DAY).reason_code == "incomplete_provision"
        )


def test_source_digest_checked_even_when_injected_store_and_candidate_match():
    data = {
        DEADLINE["chunk_id"]: dict(DEADLINE, verbatim_text=DEADLINE["verbatim_text"] + " extra")
    }
    assert Verifier(data).check(claim_for(DEADLINE), data, DAY).reason_code == "source_mismatch"


def test_fixture_graph_blocks_v45_and_v47_without_supplied_requirements():
    rows = {r["claim"]["claim_id"]: r for r in SAMPLES}
    selected = [rows["V45"], rows["V47"]]
    _, standalone = evaluate(selected, requirements="none")
    assert [p["verdict"] for p in standalone] == ["supported", "supported"]
    report, graph = evaluate(selected, requirements="graph")
    assert [p["verdict"] for p in graph] == ["insufficient", "insufficient"]
    assert all(p["reason_code"] == "missing_exception_basis" for p in graph)
    assert report["false_support_rate"] == 0.0


def test_graph_gate_failure_always_blocks_even_when_required_is_covered(monkeypatch):
    from src.utils import verifier_cases as vc

    class Failed:
        ok = False
        reason_code = "l4_step_budget"

    monkeypatch.setattr(vc, "graph_requirements", lambda item, gate: ((), Failed()))
    rows = [r for r in SAMPLES if r["claim"]["claim_id"] == "V51"]
    _, predictions = vc.evaluate(
        rows, judge=lambda *args: "supported", requirements="graph"
    )
    assert len(predictions) == 1
    assert predictions[0]["verdict"] == "insufficient"
    assert predictions[0]["reason_code"] == "missing_exception_basis"


def test_real_reference_graph_discovers_severance_condition():
    from src.rag.l4 import L4Gate

    graph_path = Path("data/processed/backlog/reference_graph.json")
    corpus_path = Path("data/processed/corpus_v1.jsonl")
    if not graph_path.exists() or not corpus_path.exists():
        pytest.skip("Local pinned reference graph/corpus unavailable")
    from src.ingestion.dated_references import DatedGraph

    source = "45-2019-QH14_D46_K1_v1"
    target = "45-2019-QH14_D36_K1_de_v1"
    texts = {source: "", target: ""}
    with corpus_path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["version_id"] in texts:
                texts[row["version_id"]] += row["verbatim_text"]
    gate = L4Gate(DatedGraph.load(graph_path), count=lambda text: len(text.split()))
    missing = gate.review_versions((source,), {source: texts[source]}, DAY)
    assert missing.reason_code == "missing_exception_basis"
    assert missing.conditions == ((source, target),)
    assert gate.review_versions(
        (source, target), {source: texts[source], target: texts[target]}, DAY
    ).ok
    assert gate.review_versions((source,), {}, DAY).reason_code == "l4_source_missing"


def test_semantic_hook_sees_all_evidence_and_cannot_override_missing_condition():
    judge = Mock(return_value="contradicted")
    facts = Facts(worker_group="X")
    claim = claim_for(TICKETS, VALUE)
    verifier = Verifier(CORPUS)
    result = verifier.check(claim, CORPUS, DAY, facts=facts, question="Phiếu?", judge=judge)
    judge.assert_called_once_with(
        claim, "Phiếu?", facts, (TICKETS["verbatim_text"], VALUE["verbatim_text"])
    )
    assert result.verdict == "contradicted"
    judge.return_value = "supported"
    result = verifier.check(claim, CORPUS, DAY, judge=judge, required=[DEADLINE["version_id"]])
    assert result.reason_code == "missing_exception_basis"
    assert (
        verifier.check(claim, CORPUS, DAY, judge=judge, required=[TICKETS["version_id"]]).verdict
        == "supported"
    )
