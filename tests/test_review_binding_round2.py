"""Round-2 regression tests: hash-bound review sheets, migration and full protocols."""

from copy import deepcopy

import pytest

from src.utils import e2e_dev_d26 as e2e
from src.utils import full_generation_d25 as d25
from src.utils import remediation_report as report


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


def predictions(records):
    return [
        dict(
            index=0,
            input_sha256=e2e.fingerprint(records[0]),
            text="answer\nTrả lời đúng A",
            truncated=False,
            latency_s=0.1,
            prompt_tokens=10,
            output_tokens=5,
        ),
        dict(
            index=1,
            input_sha256=e2e.fingerprint(records[1]),
            text="clarify\nHỏi lại đúng B",
            truncated=False,
            latency_s=0.1,
            prompt_tokens=10,
            output_tokens=5,
        ),
    ]


def test_plain_marks_cannot_be_rebound_and_output_change_requires_review():
    data = rows()
    preds = predictions(data)
    with pytest.raises(ValueError):
        d25.bind_marks(data, preds, {"a": "A", "b": "C"})
    review = d25.create_review_record(
        data,
        preds,
        {"a": "A", "b": "C"},
        reviewer="test_ai",
        protocol={"task": "test", "model": "synthetic"},
        run_id="run-1",
    )
    bound = d25.bind_marks(data, preds, review)
    assert bound["schema"] == d25.BOUND_SCHEMA_V2
    assert bound["reviewer_type"] == "ai"
    assert bound["human_approved"] == 0
    assert bound["protocol_sha256"] == d25.fingerprint(bound["protocol"])
    changed = deepcopy(preds)
    changed[0]["text"] = "Đáp án sai không có căn cứ."
    with pytest.raises(ValueError):
        d25.bind_marks(data, changed, review)
    with pytest.raises(ValueError):
        d25.validate_marks(data, changed, review)
    changed_protocol = deepcopy(review)
    changed_protocol["protocol"] = {"task": "other", "model": "synthetic"}
    with pytest.raises(ValueError):
        d25.validate_marks(
            data,
            preds,
            changed_protocol,
            protocol=review["protocol"],
        )
    wrong_run = deepcopy(review)
    wrong_run["run_id"] = "run-2"
    with pytest.raises(ValueError):
        d25.validate_marks(data, preds, wrong_run, run_id="run-1")


def test_ai_and_human_reviews_are_explicitly_distinguished():
    data = rows()
    preds = predictions(data)
    with pytest.raises(ValueError):
        d25.create_review_record(
            data,
            preds,
            {"a": "A", "b": "C"},
            reviewer="test_ai",
            reviewer_type="ai",
            human_approved=2,
            protocol={"task": "test"},
            run_id="run-1",
        )
    with pytest.raises(ValueError):
        d25.create_review_record(
            data,
            preds,
            {"a": "A", "b": "C"},
            reviewer="human_reviewer",
            reviewer_type="human",
            human_approved=0,
            protocol={"task": "test"},
            run_id="run-1",
        )
    human = d25.create_review_record(
        data,
        preds,
        {"a": "A", "b": "C"},
        reviewer="human_reviewer",
        reviewer_type="human",
        human_approved=2,
        protocol={"task": "test"},
        run_id="run-1",
    )
    assert human["review_status"] == "human_approved"
    tampered = deepcopy(human)
    tampered["review_status"] = "ai_approved"
    with pytest.raises(ValueError):
        d25.validate_marks(data, preds, tampered)


def test_legacy_migration_is_anchored_and_never_overwrites_changed_outputs(
    tmp_path, monkeypatch
):
    data = rows()
    preds = predictions(e2e.inference_records(data))
    e6 = tmp_path / "e6"
    e6.mkdir()
    d25.write(e6 / "requests.json", e2e.inference_records(data))
    d25.write(e6 / "marks.json", {"a": "A", "b": "C"})
    monkeypatch.setattr(d25, "E6", e6)
    monkeypatch.setattr(d25, "load_snapshot_dev", lambda: data)
    current = {"value": preds}
    monkeypatch.setattr(d25, "load_predictions", lambda requests: current["value"])
    destination = tmp_path / "marks_bound.json"
    with pytest.raises(ValueError):
        d25.migrate_marks(
            data, destination=destination, anchor_outputs_sha256="0" * 64
        )
    assert not destination.exists()
    document = d25.migrate_marks(
        data,
        destination=destination,
        anchor_outputs_sha256=d25.outputs_fingerprint(preds),
        protocol={"task": "test"},
        run_id="legacy-run",
    )
    assert document["schema"] == d25.BOUND_SCHEMA_V2
    assert destination.exists()
    assert d25.migrate_marks(data, destination=destination) == document
    changed = deepcopy(preds)
    changed[0]["text"] = "Đáp án đã bị đổi."
    current["value"] = changed
    with pytest.raises(ValueError):
        d25.migrate_marks(data, destination=destination)
    assert d25.read(destination) == document


def test_e2e_review_binding_locks_protocol_outputs_and_rejects_stale_grades():
    data = rows()
    records = e2e.inference_records(data)
    document = e2e.inference_document(data)
    outputs = predictions(records)
    protocol = e2e.selection_protocol()
    lock = e2e.lock_outputs(records, outputs, protocol)
    approval = e2e.create_e2e_review_record(
        data,
        document,
        outputs,
        {"a": "A", "b": "C"},
        reviewer="test_ai",
        protocol=protocol,
        run_id=lock["run_id"],
        lock=lock,
    )
    assert approval["schema"] == d25.BOUND_SCHEMA_V2
    bound = e2e.bind_e2e_marks(data, document, outputs, approval, lock=lock)
    assert bound["outputs_sha256"] == d25.outputs_fingerprint(outputs)
    outcomes = e2e.score_locked(data, document, outputs, lock, bound, records=records)
    assert [o.success for o in outcomes] == [True, True]

    # Stale unbound grades are rejected.
    with pytest.raises(ValueError):
        e2e.bind_e2e_marks(
            data, document, outputs, {"a": "A", "b": "C"}, reviewer="audit_replay"
        )

    # Mutating every protocol facet is rejected, not only shared fields.
    for field, value in (
        ("system", "different system"),
        ("task", "different task"),
        ("retrieval", "different retrieval"),
        ("tokenizer_revision", "0" * 64),
        ("prompt_version", "other-prompt"),
        ("schema_version", "other-schema"),
    ):
        mutated = deepcopy(lock)
        mutated["protocol"][field] = value
        with pytest.raises(ValueError):
            e2e.validate_output_lock(records, outputs, mutated, protocol=protocol)
    digest = deepcopy(lock)
    digest["protocol_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        e2e.validate_output_lock(records, outputs, digest, protocol=protocol)
    incomplete = deepcopy(lock)
    del incomplete["protocol"]["tokenizer_revision"]
    with pytest.raises(ValueError):
        e2e.validate_output_lock(records, outputs, incomplete, protocol=protocol)

    # Changing the answer and creating a fresh lock cannot reuse the old approval.
    changed = deepcopy(outputs)
    changed[0]["text"] = "answer\nMẫu sai không có căn cứ."
    new_lock = e2e.lock_outputs(
        records, changed, protocol, run_id="round2-other-run"
    )
    with pytest.raises(ValueError):
        e2e.bind_e2e_marks(data, document, changed, approval, lock=new_lock)
    with pytest.raises(ValueError):
        e2e.score_locked(data, document, changed, new_lock, approval, records=records)

    with pytest.raises(ValueError):
        e2e.validate_protocol({"model": "x"})
    with pytest.raises(ValueError):
        e2e.create_e2e_review_record(
            data,
            document,
            outputs,
            {"a": "A", "b": "C"},
            reviewer="test_ai",
            human_approved=2,
            reviewer_type="ai",
            protocol=protocol,
            run_id=lock["run_id"],
            lock=lock,
        )


def test_protocol_fields_and_shared_comparison_are_separate():
    selection = e2e.selection_protocol()
    free = e2e.full_protocol(
        {k: selection[k] for k in e2e.SHARED_PROTOCOL_FIELDS}
        | {"retrieval": "none"},
        task="free_generation",
        system="another prompt",
        prompt_version="p2",
        schema_version="s2",
        retrieval_configuration={"mode": "none"},
    )
    assert e2e.shared_protocol(selection) == e2e.shared_protocol(free)
    with pytest.raises(ValueError):
        e2e.validate_protocol(selection, expected=free)
    e2e.validate_protocol(selection, expected=e2e.selection_protocol())


def test_normalized_binding_rejects_stale_plain_changes(tmp_path, monkeypatch):
    data = rows()
    records = e2e.inference_records(data)
    preds = predictions(records)
    by_id = {
        row["sample_id"]: dict(
            text="old output " + row["sample_id"], truncated=False, grade="C"
        )
        for row in data
    }
    folder = tmp_path / "normalized"
    folder.mkdir()
    monkeypatch.setattr(
        report,
        "_normalized_parts",
        lambda rows_arg, arm: (folder, records, preds, by_id),
    )
    changed_marks = {
        "a": dict(mark="A", output_sha256=d25.output_hash(preds[0])),
        "b": dict(mark="C", output_sha256="0" * 64),
    }
    with pytest.raises(ValueError):
        report.create_normalized_review_record(
            data,
            "E0",
            changed_marks,
            protocol={"task": "normalized"},
            run_id="normalized-run",
        )
    good_marks = {
        "a": dict(mark="A", output_sha256=d25.output_hash(preds[0])),
        "b": dict(mark="C", output_sha256=d25.output_hash(preds[1])),
    }
    approval = report.create_normalized_review_record(
        data,
        "E0",
        good_marks,
        protocol={"task": "normalized"},
        run_id="normalized-run",
    )
    assert approval["schema"] == d25.BOUND_SCHEMA_V2
    with pytest.raises(ValueError):
        report.bind_normalized_marks(data, "E0", {"a": "A", "b": "C"})
    changed = deepcopy(preds)
    changed[0]["text"] = "changed after review"
    monkeypatch.setattr(
        report,
        "_normalized_parts",
        lambda rows_arg, arm: (folder, records, changed, by_id),
    )
    with pytest.raises(ValueError):
        report.bind_normalized_marks(data, "E0", approval)
