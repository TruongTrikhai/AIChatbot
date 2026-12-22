import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.training import sft_pilot_d31 as pilot
from src.training import sft_validation_d31 as gpu


def fixture_case(monkeypatch):
    monkeypatch.setattr(
        pilot,
        "context_entries",
        lambda ids, chunks, day: [dict(trich_dan=chunks[k]["verbatim_text"]) for k in ids],
    )
    chunks = {"cid": dict(version_id="ABC_D1_v1", verbatim_text="A source", doc_number="ABC")}
    case = dict(
        context=["cid"],
        kind="one",
        text="A claim",
        query_text="Question?",
        claims=[("cid", "A claim")],
        applicable_date="2026-12-22",
    )
    graph = SimpleNamespace(
        review_evidence=lambda *a, **kw: SimpleNamespace(
            ok=True, reason_code="ok", edges_checked=0, conditions=[]
        )
    )

    def verify(claim, retrieved, when, question, judge):
        verdict = judge(claim, question, None, ())
        return SimpleNamespace(verdict=verdict, level="L3", reason_code="test")

    verifier = SimpleNamespace(_temporal=lambda row, day: None, check=verify)
    calc = SimpleNamespace(verifier=verifier, gate=graph)

    def validate(messages=None, roots=(), score=0.999):
        scores = {("A source", "A claim"): dict(supported=score, contradicted=1 - score)}
        return pilot.validate(
            case,
            messages or pilot.chat(case, chunks),
            chunks,
            calc,
            roots,
            scores,
            pilot.Thresholds(supported=0.998168, contradicted=0.105501),
            len,
        )

    return case, chunks, calc, validate


def test_chatml_has_no_expected_action_or_reference_in_user_message(monkeypatch):
    case, chunks, _, validate = fixture_case(monkeypatch)
    messages = pilot.chat(case, chunks)
    assert [x["role"] for x in messages] == ["system", "user", "assistant"]
    assert set(json.loads(messages[1]["content"])) == {"ngay_hoi", "cau_hoi", "can_cu"}
    assert messages[2]["content"] == "answer\nA claim"
    assert validate()[0]["nli"]
    assert not validate(score=0.98)[0]["nli"]
    messages[2]["content"] += " more text"
    with pytest.raises(ValueError, match="ChatML"):
        validate(messages)
    case["text"] = "unverified addition"
    with pytest.raises(ValueError, match="unbound"):
        validate()


def test_blocks_heldout_context_and_control_tokens(monkeypatch):
    case, _, _, validate = fixture_case(monkeypatch)
    with pytest.raises(ValueError, match="Held-out"):
        validate(roots=["ABC_D1"])
    case["query_text"] += "<|im_start|>"
    with pytest.raises(ValueError, match="ChatML"):
        validate()


def test_historical_stop_needs_inactive_sources_and_explicit_date(monkeypatch):
    case, _, calc, validate = fixture_case(monkeypatch)
    case.update(kind="inactive", claims=[], applicable_date="2025-12-31")
    with pytest.raises(ValueError, match="Event date"):
        validate()
    case["query_text"] = "31/12/2025?"
    assert not validate()[0]["temporal"]
    calc.verifier._temporal = lambda r, d: "inactive_version"
    assert validate()[0]["temporal"]
    case["context"] = []
    with pytest.raises(ValueError, match="context"):
        validate()


def test_calculation_must_match_reexecution(monkeypatch):
    case, _, calc, validate = fixture_case(monkeypatch)
    answer = SimpleNamespace(
        legal_basis_ids=["ABC_D1_v1"],
        basis=[SimpleNamespace(chunk_id="cid")],
        explanation="Computed",
        formula="formula",
        notes=["note"],
        rule_id="annual_leave",
        rule_version="d24",
        result="x",
        unit="day",
    )
    calc.calculate = lambda *a, **kw: answer
    case.update(
        kind="rule",
        facts={},
        claims=[],
        tool=pilot.tool_output(answer),
        text=pilot.calculation_text(answer),
    )
    assert validate()[0]["calculator"]
    case["tool"]["result"] = "tampered"
    assert not validate()[0]["calculator"]
    case["tool"] = pilot.tool_output(answer)
    case["text"] = "invented result"
    assert not validate()[0]["calculator"]


def test_cache_rejects_changed_scores(tmp_path):
    payload = [["a", "b"]]
    token = pilot.digest([gpu.NLI, payload])
    data = dict(token=token, meta=dict(model=gpu.NLI), values=[[1, 2, 3]])
    pilot.freeze(tmp_path / ("nli-" + token[:16] + ".json"), dict(data=data, sha256="wrong"))
    with pytest.raises(ValueError, match="Stale"):
        gpu.cached(tmp_path, "nli", payload)


def test_jsonl_is_immutable(tmp_path):
    path = tmp_path / "drafts.jsonl"
    token = pilot.save_rows(path, [{"status": "pending"}])
    assert pilot.save_rows(path, [{"status": "pending"}]) == token
    with pytest.raises(ValueError, match="Changed"):
        pilot.save_rows(path, [{"status": "approved"}])


def test_report_bound_to_templates_and_not_approved():
    report = pilot.read(Path("docs/sft_pilot_d31.json"))
    assert report["config"]["generation_config"]["templates_sha256"] == pilot.digest(
        pilot.mining.table(pilot.SEEDS)
    )
    assert report["config"]["generation_config"]["system_sha256"] == pilot.digest(pilot.SYSTEM)
    assert (
        report["config"]["nli_thresholds"]
        == pilot.read(Path("docs/verifier_d24.json"))["nli"]["thresholds"]
    )
    assert 100 <= report["n"] <= 200 and set(report["by_action"]) == set(pilot.ACTIONS.values())
    assert (
        sum(report["disposition"].values())
        == sum(v["n"] for v in report["by_action"].values())
        == report["n"]
    )
    assert (
        sum(v["passed"] for v in report["by_action"].values())
        == report["disposition"]["await_review"]
    )
    assert (
        report["screening"]["direct"]
        + report["screening"]["indirect"]
        + report["gates"]["duplicate_screen"]["passed"]
        == report["n"]
    )
    assert not any(
        report[k]
        for k in (
            "full_generation",
            "training_allowed",
            "human_approved",
            "teacher_qualified",
            "cu_used",
        )
    )
    assert report["gates"]["calculator"]["n"] == len(pilot.LEAVE)
    assert "messages" not in json.dumps(report)


@pytest.mark.skipif(not (pilot.ROOT / "pilot.jsonl").exists(), reason="Private pilot omitted")
def test_local_export_is_disjoint_and_not_trainable():
    def rows(name):
        return [json.loads(line) for line in (pilot.ROOT / name).read_bytes().splitlines()]

    pilot_rows = rows("pilot.jsonl")
    report = pilot.read(Path("docs/sft_pilot_d31.json"))
    assert pilot.digest(pilot_rows) == report["pilot_sha256"]
    assert [r for r in pilot_rows if r["failures"]] == rows("quarantine.jsonl")
    assert [r for r in pilot_rows if not r["failures"]] == rows("await_review.jsonl")
    assert all(
        r["review_status"] == "pending_human" and r["training_allowed"] is False for r in pilot_rows
    )
