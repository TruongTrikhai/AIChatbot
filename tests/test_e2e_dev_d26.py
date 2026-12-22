"""Remediation E2E Dev inference isolation, output locking and protocol normalization."""

from copy import deepcopy

import pytest

from src.training import dev_generate
from src.utils import e2e_dev_d26 as e2e


def rows():
    return [
        dict(
            sample_id="a",
            query_text="Câu hỏi A",
            query_date="2024-01-01",
            scenario_group_id="g1",
            expected_action="answer",
            required_evidence_sets=[["v1"]],
            applicable_date="2024-01-01",
            reference_answer="Trả lời A",
        ),
        dict(
            sample_id="b",
            query_text="Câu hỏi B",
            query_date="2024-01-02",
            scenario_group_id="g2",
            expected_action="clarify",
            required_evidence_sets=[],
            applicable_date="2024-01-02",
            reference_answer="Hỏi lại B",
        ),
    ]


def sample_outputs(records):
    return [
        dict(
            index=0,
            input_sha256=e2e.fingerprint(records[0]),
            text="answer\nTrả lời A",
            truncated=False,
            latency_s=0.1,
            prompt_tokens=10,
            output_tokens=5,
        ),
        dict(
            index=1,
            input_sha256=e2e.fingerprint(records[1]),
            text="clarify\nHỏi lại B",
            truncated=False,
            latency_s=0.1,
            prompt_tokens=10,
            output_tokens=5,
        ),
    ]


def test_inference_inputs_ignore_gold_label_changes_in_a_copy():
    original = rows()
    document = e2e.inference_document(original)
    mutated = deepcopy(original)
    mutated[0]["expected_action"] = "abstain"
    mutated[0]["required_evidence_sets"] = []
    mutated[1]["reference_answer"] = "Nhãn khác"
    mutated[1]["applicable_date"] = "2020-01-01"
    assert e2e.inference_records(mutated) == e2e.inference_records(original)
    assert e2e.fingerprint(e2e.inference_records(mutated)) == document["requests_sha256"]
    assert e2e.validate_inference_document(mutated, document) == document["records"]
    assert set(document["records"][0]) == {"ngay_hoi", "cau_hoi"}


def test_prepared_document_is_bound_to_records_and_lock():
    data = rows()
    records = e2e.inference_records(data)
    prepared = dict(
        schema=e2e.PREPARED_SCHEMA,
        requests_sha256=e2e.fingerprint(records),
        contexts=[
            dict(
                index=index,
                input_sha256=e2e.fingerprint(record),
                decision={},
                candidates=[],
                trace={},
            )
            for index, record in enumerate(records)
        ],
    )
    assert e2e.validate_prepared_document(prepared, records)
    bad = deepcopy(prepared)
    bad["contexts"][0]["input_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        e2e.validate_prepared_document(bad, records)
    outputs = sample_outputs(records)
    lock = e2e.lock_outputs(records, outputs, e2e.selection_protocol())
    lock["prepared_sha256"] = e2e.fingerprint(prepared)
    assert e2e.validate_output_lock(
        records, outputs, lock, protocol=e2e.selection_protocol(), prepared=prepared
    )
    with pytest.raises(ValueError):
        e2e.validate_output_lock(
            records, outputs, lock, protocol=e2e.selection_protocol(), prepared=bad
        )


def test_lock_and_score_require_bound_marks_and_unchanged_outputs():
    data = rows()
    records = e2e.inference_records(data)
    document = e2e.inference_document(data)
    outputs = sample_outputs(records)
    lock = e2e.lock_outputs(records, outputs, e2e.selection_protocol())
    marks = e2e.create_e2e_review_record(
        data,
        document,
        outputs,
        {"a": "A", "b": "C"},
        reviewer="test_ai",
        human_approved=0,
        protocol=lock["protocol"],
        run_id=lock["run_id"],
        lock=lock,
    )
    outcomes = e2e.score_locked(data, document, outputs, lock, marks, records=records)
    assert [outcome.success for outcome in outcomes] == [True, True]
    changed = deepcopy(outputs)
    changed[0]["text"] = "answer\nMẫu sai không có căn cứ."
    with pytest.raises(ValueError):
        e2e.validate_output_lock(records, changed, lock)
    with pytest.raises(ValueError):
        e2e.score_locked(data, document, changed, lock, marks, records=records)
    with pytest.raises(ValueError):
        e2e.score_locked(data, document, outputs, lock, marks, records=records[:1])


def test_e2e_and_free_generation_protocols_share_normalized_window_and_batch():
    selection = e2e.selection_protocol()
    free = dev_generate.protocol(context=4096, batch=6, retrieval="none")
    assert e2e.shared_protocol(selection) == e2e.shared_protocol(free)
    assert selection["context"] == free["context"] == 4096
    assert selection["parallel"] == free["parallel"] == 6
    assert selection["max_new_tokens"] == free["max_new_tokens"] == 192
    assert e2e.shared_protocol(selection) != e2e.shared_protocol(
        dev_generate.protocol(context=2048, batch=12, retrieval="none")
    )


def test_stage_failures_and_e6_transitions_are_diagnostic():
    from src.training import evaluator
    from src.utils import remediation_report as report

    data = rows()
    outputs = [
        dict(
            index=0,
            branch="direct",
            text="out_of_scope\nunsupported_domain",
            meta=dict(reason_code="unsupported_domain"),
        ),
        dict(
            index=1,
            branch="retrieval_generation_verifier",
            text="abstain\nmissing_exception_basis",
            meta=dict(reason_code="missing_exception_basis"),
        ),
    ]
    outcomes = [
        evaluator.Outcome("a", "g1", "answer", "out_of_scope", False, False, 0.1, False),
        evaluator.Outcome("b", "g2", "clarify", "abstain", False, False, 0.1, False),
    ]
    stats = report.stage_failures(data, outputs, outcomes)
    assert stats["branches"] == {"direct": 1, "retrieval_generation_verifier": 1}
    assert stats["stage_failures"]["router_direct_action"] == 1
    assert stats["stage_failures"]["verifier_or_l4"] == 1
    old = [
        evaluator.Outcome("a", "g1", "answer", "answer", True, True, 0.1, False),
        evaluator.Outcome("b", "g2", "clarify", "clarify", True, False, 0.1, False),
    ]
    block = report.transitions(data, old, outcomes)
    assert block["counts"] == {"e6_only": 2}
    assert block["by_expected_action"]["answer"]["e6_only"] == 1


def test_run_prepared_direct_route_locks_a_valid_action():
    data = rows()
    data[0]["query_text"] = "Tôi cần làm hộ chiếu"
    data = data[:1]
    records = e2e.inference_records(data)
    prepared = dict(
        schema=e2e.PREPARED_SCHEMA,
        requests_sha256=e2e.fingerprint(records),
        contexts=[
            dict(
                index=0,
                input_sha256=e2e.fingerprint(records[0]),
                decision={},
                candidates=[],
                trace={},
            )
        ],
    )

    class Store:
        chunks = {}
        change_dates = ()

    class Expander:
        graph = None

        @staticmethod
        def count(text):
            return len(text.split())

    outputs, lock = e2e.run_prepared(
        data,
        prepared,
        Store(),
        Expander(),
        generate_cached=lambda entry: None,
        protocol=e2e.selection_protocol(),
    )
    assert outputs[0]["text"].startswith("out_of_scope\n")
    assert lock["schema"] == e2e.LOCK_SCHEMA
    assert e2e.validate_output_lock(records, outputs, lock)
