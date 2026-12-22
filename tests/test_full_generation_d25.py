"""Unit tests for Day 25 E6 generation helpers. Fixtures are synthetic only."""

from datetime import date

import pytest

from src.training import dev_generate, evaluator
from src.utils import full_generation_d25 as d25


def chunk(vid, text, *, start="2021-01-01", end="", path="Điều 1", doc="45/2019/QH14", offset=0):
    return dict(
        version_id=vid,
        chunk_id=f"{vid}-c{offset}",
        doc_number=doc,
        hierarchy_path=path,
        valid_from=start,
        valid_to=end,
        start=offset,
        verbatim_text=text,
    )


def row(sid, expected="answer", sets=None, *, when="2024-06-01", topic="leave"):
    return dict(
        sample_id=sid,
        expected_action=expected,
        required_evidence_sets=sets if sets is not None else [["v1"]],
        applicable_date=when,
        query_date=when,
        query_text="Câu hỏi giả lập",
        scenario_group_id="SG-" + sid,
        topic=topic,
    )


def prediction(text, *, truncated=False, input_sha256="a" * 64):
    return dict(
        text=text,
        truncated=truncated,
        latency_s=0.5,
        prompt_tokens=100,
        output_tokens=20,
        input_sha256=input_sha256,
    )


def test_context_entries_joins_split_chunks_and_keeps_ranking_order():
    chunks = {
        "v1-a": chunk("v1", "đoạn hai", offset=2),
        "v1-b": chunk("v1", "đoạn một", offset=1),
        "v2": chunk("v2", "văn bản hai", path="Điều 2"),
    }
    entries = d25.context_entries(["v1-a", "v2", "v1-b"], chunks, date(2024, 6, 1))
    assert [entry["vi_tri"] for entry in entries] == ["Điều 1", "Điều 2"]
    assert entries[0]["trich_dan"] == "đoạn mộtđoạn hai"
    assert entries[0]["tu_ngay"] == "2021-01-01"
    assert entries[0]["den_truoc"] == ""


def test_context_entries_rejects_duplicates_unknown_inactive_and_inconsistent():
    good = chunk("v1", "a")
    with pytest.raises(ValueError):
        d25.context_entries(["v1", "v1"], {"v1": good}, date(2024, 1, 1))
    with pytest.raises(ValueError):
        d25.context_entries(["missing"], {}, date(2024, 1, 1))
    expired = chunk("v1", "a", end="2022-01-01")
    with pytest.raises(ValueError):
        d25.context_entries(["v1"], {"v1": expired}, date(2024, 1, 1))
    mixed = {"a": chunk("v1", "a"), "b": chunk("v1", "b", path="Điều khác")}
    with pytest.raises(ValueError):
        d25.context_entries(["a", "b"], mixed, date(2024, 1, 1))


def test_records_for_raises_without_context_for_evidence_questions():
    rows = [row("a"), row("b", "clarify", sets=[])]
    chunks = {"v1": chunk("v1", "nội dung")}
    records = d25.records_for(rows, {"a": ["v1"], "b": []}, chunks)
    assert records[0]["can_cu"][0]["van_ban"] == "45/2019/QH14"
    assert records[1]["can_cu"] == []
    with pytest.raises(ValueError):
        d25.records_for(rows, {"a": [], "b": []}, chunks)
    with pytest.raises(ValueError):
        d25.records_for(rows, {"a": ["v1"], "b": ["v1"]}, chunks)


def test_context_profiles_use_all_required_membership_and_summary():
    rows = [
        row("a", sets=[["v1", "v2"]]),
        row("b", sets=[["v1", "v2"]]),
        row("c", sets=[["v1"]]),
        row("d", "clarify", sets=[]),
    ]
    chunks = {"x": chunk("v1", "a"), "y": chunk("v2", "b"), "z": chunk("v3", "c")}
    ids = {"a": ["x", "y"], "b": ["x"], "c": ["z"], "d": []}
    profiles = d25.context_profiles(rows, ids, chunks)
    assert profiles == {"a": "complete", "b": "partial", "c": "miss", "d": "not_required"}
    assert d25.context_summary(profiles) == dict(
        n=4, required=3, complete=1, partial=1, miss=1, not_required=1
    )


def test_flags_follow_the_d19_marks():
    assert d25.flags("A") == dict(correct=True, delivered=True)
    assert d25.flags("C") == dict(correct=True, delivered=False)
    for mark in "WPH":
        assert d25.flags(mark) == dict(correct=False, delivered=True)
    for mark in "NQE":
        assert d25.flags(mark) == dict(correct=False, delivered=False)
    for bad in ("", "A ", "AC", "PH", "Z", None):
        with pytest.raises(ValueError):
            d25.flags(bad)


def outcome_rows():
    rows = [row("a"), row("b"), row("c"), row("d", "clarify", sets=[])]
    preds = [
        prediction("answer\nnội dung"),
        prediction("answer\nkhác"),
        prediction("clarify\nhỏi lại"),
        prediction("clarify\nhỏi lại"),
    ]
    marks = {"a": "A", "b": "W", "c": "H", "d": "C"}
    return rows, preds, marks


TEST_PROTOCOL = {"model": "synthetic", "revision": "a" * 40, "task": "test"}


def bound(rows, preds, marks):
    review = d25.create_review_record(
        rows,
        preds,
        marks,
        reviewer="test_ai",
        protocol=TEST_PROTOCOL,
        run_id="test-run",
    )
    return d25.bind_marks(rows, preds, review, records=None)


def test_e6_outcomes_and_summary_use_the_same_contract_as_d19():
    rows, preds, marks = outcome_rows()
    bound_marks = bound(rows, preds, marks)
    outcomes = d25.e6_outcomes(rows, preds, bound_marks)
    assert [o.success for o in outcomes] == [True, False, False, True]
    summary = d25.summarize_arm(outcomes, preds, bound_marks)
    assert summary["successes"] == 2
    assert summary["overall_success"] == pytest.approx(0.5)
    assert summary["prompt_tokens"] == 400
    assert summary["marks"] == {"A": 1, "C": 1, "H": 1, "W": 1}
    assert summary["invalid"] == 0


def test_e6_outcomes_refuses_wrong_marks_and_bad_review():
    rows, preds, marks = outcome_rows()
    bound_marks = bound(rows, preds, marks)
    with pytest.raises(ValueError):
        d25.e6_outcomes(rows, preds, {"a": "A"})
    with pytest.raises(ValueError):
        d25.e6_outcomes(rows, preds[:3], bound_marks)
    bad = bound(rows, preds, dict(marks, d="A"))
    with pytest.raises(ValueError):
        d25.e6_outcomes(rows, preds, bad)
    assert evaluator.ACTIONS == ("answer", "calculate", "clarify", "abstain", "out_of_scope", "escalate")


def test_bound_marks_reject_changed_output_or_input_hash():
    rows, preds, marks = outcome_rows()
    bound_marks = bound(rows, preds, marks)
    changed = [dict(pred, text="answer\nMẫu sai không có căn cứ.") if i == 0 else pred for i, pred in enumerate(preds)]
    with pytest.raises(ValueError):
        d25.e6_outcomes(rows, changed, bound_marks)
    changed_input = [dict(pred, input_sha256="b" * 64) if i == 0 else pred for i, pred in enumerate(preds)]
    with pytest.raises(ValueError):
        d25.e6_outcomes(rows, changed_input, bound_marks)
    wrong_sid = dict(bound_marks)
    wrong_sid["marks"] = {
        **bound_marks["marks"],
        "a": dict(bound_marks["marks"]["a"], sample_id="b"),
    }
    with pytest.raises(ValueError):
        d25.e6_outcomes(rows, preds, wrong_sid)


def test_failure_breakdown_and_confusion_partition_the_failures():
    rows, preds, marks = outcome_rows()
    outcomes = d25.e6_outcomes(rows, preds, bound(rows, preds, marks))
    assert d25.failure_breakdown(outcomes) == dict(
        invalid_action=0, invalid_action_correct_content=0, wrong_action=1, content_error=1
    )
    assert d25.action_confusion(rows, outcomes) == {
        "answer": {"answer": 2, "clarify": 1},
        "clarify": {"clarify": 1},
    }


def test_slice_success_and_context_diagnostics_are_computed_on_small_sample():
    rows, preds, marks = outcome_rows()
    outcomes = d25.e6_outcomes(rows, preds, bound(rows, preds, marks))
    assert d25.slice_success(rows, outcomes, "topic") == {
        "leave": {"n": 4, "successes": 2, "success_rate": 0.5}
    }
    profiles = {"a": "complete", "b": "partial", "c": "miss", "d": "not_required"}
    diagnostics = d25.context_diagnostics(rows, {"E6": outcomes, "Oracle": outcomes}, profiles)
    assert diagnostics["complete"]["n"] == 1
    assert diagnostics["complete"]["E6"]["successes"] == 1
    assert diagnostics["complete"]["e6_gains_vs_oracle"] == 0
    assert diagnostics["miss"]["E6"]["successes"] == 0


def test_router_summary_counts_action_date_and_evidence_agreement():
    audit = [
        dict(expected="answer", predicted="answer", applicable_date="2024-01-01", expected_date="2024-01-01", needs_evidence=True),
        dict(expected="answer", predicted="clarify", applicable_date=None, expected_date="2024-01-01", needs_evidence=False),
        dict(expected="clarify", predicted="clarify", applicable_date="2024-01-01", expected_date=None, needs_evidence=False),
        dict(expected="abstain", predicted="out_of_scope", applicable_date="2024-01-01", expected_date="2024-01-01", needs_evidence=True),
    ]
    summary = d25.router_summary(audit)
    assert summary["n"] == 4
    assert summary["action_matches"] == 2
    assert summary["date_matches"] == 2
    assert summary["needs_evidence_matches"] == 2
    assert summary["confusion"]["answer"] == {"answer": 1, "clarify": 1}


def test_protocol_extension_defaults_and_validation():
    original = dev_generate.protocol()
    assert original["context"] == dev_generate.CONTEXT == 2048
    assert original["parallel"] == dev_generate.BATCH == 12
    assert original["retrieval"] == "none"
    changed = dev_generate.protocol(context=4096, batch=6, retrieval="E6-best")
    assert (changed["context"], changed["parallel"], changed["retrieval"]) == (4096, 6, "E6-best")
    with pytest.raises(ValueError):
        dev_generate.protocol(context=dev_generate.MAX_NEW)
    with pytest.raises(ValueError):
        dev_generate.protocol(batch=0)
    with pytest.raises(ValueError):
        dev_generate.protocol(context="4096")


def test_local_fingerprint_matches_dev_generate_on_non_ascii():
    record = dict(ngay_hoi="2024-01-01", cau_hoi="Hỏi về phép năm", can_cu=[])
    assert d25.fingerprint(record) == dev_generate.fingerprint(record)


def test_load_marks_rejects_legacy_missing_or_unknown_mark(monkeypatch):
    rows = [row("a"), row("b")]
    preds = [prediction("answer\nmột"), prediction("answer\nhai")]
    monkeypatch.setattr(d25, "read", lambda path: {"a": "A", "b": "C"})
    with pytest.raises(ValueError):
        d25.load_marks(rows)
    document = bound(rows, preds, {"a": "A", "b": "C"})
    monkeypatch.setattr(d25, "read", lambda path: document)
    entries = d25.load_marks(rows, preds)
    assert {sid: entry["mark"] for sid, entry in entries.items()} == {"a": "A", "b": "C"}
    missing = {**document, "marks": {"a": document["marks"]["a"]}}
    monkeypatch.setattr(d25, "read", lambda path: missing)
    with pytest.raises(ValueError):
        d25.load_marks(rows)
    bad_mark = {
        **document,
        "marks": {
            **document["marks"],
            "b": dict(document["marks"]["b"], mark="Z"),
        },
    }
    monkeypatch.setattr(d25, "read", lambda path: bad_mark)
    with pytest.raises(ValueError):
        d25.load_marks(rows)
    tampered = dict(document)
    tampered["marks"] = {
        **document["marks"],
        "a": dict(document["marks"]["a"], output_sha256="0" * 64),
    }
    monkeypatch.setattr(d25, "read", lambda path: tampered)
    with pytest.raises(ValueError):
        d25.load_marks(rows, preds)


def test_verify_manifest_recomputes_hashes_profiles_and_requests():
    rows = [row("a")]
    rankings = {"a": ["c1"]}
    chunks = {"c1": chunk("v1", "nội dung")}
    requests = d25.records_for(rows, rankings, chunks)
    profiles = d25.context_profiles(rows, rankings, chunks)
    manifest = dict(
        dev_sha256=d25.fingerprint(rows),
        rankings_sha256=d25.fingerprint(rankings),
        requests_sha256=d25.fingerprint(requests),
        protocol=dev_generate.protocol(context=4096, batch=6, retrieval="E6-best"),
        context=d25.context_summary(profiles),
    )
    d25.verify_manifest(rows, manifest, profiles, requests, rankings=rankings, chunks=chunks)
    bad_manifest = dict(manifest, dev_sha256="0" * 64)
    with pytest.raises(ValueError):
        d25.verify_manifest(
            rows, bad_manifest, profiles, requests, rankings=rankings, chunks=chunks
        )
    bad_requests = [dict(requests[0], cau_hoi="Câu khác")]
    with pytest.raises(ValueError):
        d25.verify_manifest(
            rows, manifest, profiles, bad_requests, rankings=rankings, chunks=chunks
        )
    bad_profiles = {"a": "partial"}
    with pytest.raises(ValueError):
        d25.verify_manifest(
            rows, manifest, bad_profiles, requests, rankings=rankings, chunks=chunks
        )


def test_context_accounting_and_prompt_budget_separate_json_cost():
    records = [
        dict(ngay_hoi="2024-01-01", cau_hoi="Hỏi", can_cu=[]),
        dict(
            ngay_hoi="2024-01-01",
            cau_hoi="Hỏi",
            can_cu=[dict(van_ban="A", vi_tri=["Điều 1"], trich_dan="nội dung luật")],
        ),
    ]
    def count(text):
        return len(text.split())

    accounting = d25.context_accounting(records, count)
    assert accounting["n"] == 2 and accounting["with_context"] == 1
    assert accounting["content_tokens_total"] > 0
    assert accounting["serialized_tokens_total"] >= accounting["content_tokens_total"]
    assert accounting["json_overhead_tokens_total"] >= 0
    predictions = [
        dict(prompt_tokens=100, truncated=False),
        dict(prompt_tokens=200, truncated=True),
    ]
    budget = d25.prompt_budget(predictions, context=300, max_new=192)
    assert budget["over_limit"] == 1 and budget["max_prompt_tokens"] == 200
    assert budget["truncated"] == 1
