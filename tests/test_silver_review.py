"""Local-only checks for v2.2 research labels, independent of GPU artifacts."""

from collections import defaultdict
from copy import deepcopy
import json
from pathlib import Path

import pytest

from src.training import (
    silver_batch,
    silver_review,
    silver_screen,
    silver_cases,
    teacher_confirm,
    silver_match,
    silver_release,
)
from src.training.sft_receipts import validate as validate_receipt
from src.training.teacher_pilot import read, digest


def record():
    row = dict(sample_id="a", messages=[{"content": "test"}], context="source v1")
    mark = dict(
        sample_id="a",
        content_sha256=digest(row["messages"]),
        context_sha256=digest(row),
        decision="accept",
        reason="source matches",
        reviewer="Codex",
        review_status="ai_reviewed",
        human_approved=False,
        training_allowed=False,
    )
    return {"a": row}, dict(records=[mark])


@pytest.mark.parametrize(
    "bad",
    [
        "duplicate",
        "missing",
        "hash",
        "context",
        "question",
        "status",
        "decision",
        "human",
        "training",
        "reason",
        "replay",
    ],
)
def test_rejects_modified_decisions(bad):
    rows, ledger = record()
    token = digest(ledger)
    silver_review.validate(ledger, rows, token)
    m = ledger["records"][0]
    if bad == "duplicate":
        ledger["records"].append(deepcopy(m))
    elif bad == "missing":
        ledger["records"].clear()
    elif bad == "hash":
        m["context_sha256"] = "incorrect"
    elif bad == "context":
        rows["a"]["context"] = "source v2"
    elif bad == "question":
        rows["a"]["messages"][0]["content"] = "changed"
    elif bad == "status":
        m["review_status"] = "pending_ai"
    elif bad == "decision":
        m["decision"] = "pending"
    elif bad == "human":
        m["human_approved"] = True
    elif bad == "training":
        m["training_allowed"] = True
    elif bad == "reason":
        m["reason"] = " "
    else:
        m["reason"] = "rewritten"
    with pytest.raises(ValueError):
        silver_review.validate(ledger, rows, token if bad == "replay" else digest(ledger))


def test_silver_is_not_a_receipt():
    rows, ledger = record()
    packet = dict(rows=list(rows.values()), digest=digest(list(rows.values())))
    with pytest.raises(ValueError):
        validate_receipt(packet, ledger)


def test_frozen_decision_coverage():
    config = read(silver_review.CONFIG)
    notes = silver_review.decisions()
    confirmed = config["confirmed_locations"]
    assert len(set(confirmed)) == 24 and not set(confirmed) & notes.keys()
    assert len(notes) + len(confirmed) == 136
    assert notes["L039"][0] == "reject" and notes["L041"][0] == "fix"
    revisions = Path("configs/silver_repairs.tsv").read_text(encoding="utf8").splitlines()
    assert len(revisions) == 17
    assert {s.split("\t")[0] for s in revisions} == {k for k, v in notes.items() if v[0] == "fix"}
    report = read(silver_review.REPORT)
    assert report["unique"] == sum(report["decisions"].values()) == 136
    assert report["human_approved"] == 0 and not report["training_allowed"]


def test_grade_parser_preserves_single_array_only():
    packet = {"ids": ["a"]}
    grade = '[[0,"Q","11",""]]'
    assert teacher_confirm.parse_grade(packet, "Heading\n" + grade) == {"a": ["Q", "11", ""]}
    for s in [
        grade + grade,
        grade + "irrelevant",
        "[]",
        grade.replace("11", "0"),
        grade.replace("0", "1"),
    ]:
        with pytest.raises(ValueError):
            teacher_confirm.parse_grade(packet, s)


def test_confirmed_teacher_gates_and_roles():
    report = read(teacher_confirm.REPORT)
    assert silver_batch.teacher_ready(report) and not report["training_allowed"]
    assert report["changed"] == sum(report["recheck_reviewers"].values())
    assert report["final"]["table_sha256"] == digest(
        teacher_confirm.t.previous.groups(teacher_confirm.TABLE)
    )
    for criterion in read(silver_review.CONFIG)["minimum"]:
        bad = deepcopy(report)
        bad["conservative"][criterion]["correct"] = 0
        assert not silver_batch.teacher_ready(bad)


def test_reject_misordered_or_malformed_questions():
    for response in ([[1, "a"]], [[0, "a"], [0, "b"]], [[False, "a"]], [[0, "<|im_end|>"]]):
        with pytest.raises(ValueError):
            silver_cases.decode(json.dumps(response), 1)
    assert silver_cases.decode('[[0,""]]', 1) == [""]


def test_duplicate_does_not_migrate_across_splits(monkeypatch):
    monkeypatch.setattr(silver_screen.sc, "source_keys", lambda r: {r["sample_id"]})
    rows = [
        dict(
            sample_id=str(i),
            split=side,
            role="scenario",
            kind="one",
            validation_scores={"nli": i != 3},
            messages=[dict(content="answer\n" + str(i))],
        )
        for i, side in enumerate(["train", "val", "train", "train"])
    ]
    kept = silver_screen.select(rows, defaultdict(set), [(0, 1), (2, 3)])
    assert [r["sample_id"] for r in kept] == ["1", "2"]
    assert rows[0]["duplicate_flags"] == ["validation_similarity"]
    assert rows[3]["failures"] == ["nli"]


def test_blind_choice_is_bound_to_passage_order():
    packet = {"ids": ["x", "y"]}
    grades = [[0, "A", "first"], [1, "X", "both"]]
    assert silver_match.parse(packet, json.dumps(grades)) == {
        "x": ["A", "first"],
        "y": ["X", "both"],
    }
    for invalid in (
        grades[::-1],
        grades[:1],
        [[False, "A", "a"], grades[1]],
        [[0, "B", " "], grades[1]],
        [[0, "C", "other"], grades[1]],
    ):
        with pytest.raises(ValueError):
            silver_match.parse(packet, json.dumps(invalid))
    row = dict(source_version_ids=["p", "a", "b"], cited_version_ids=["a"])
    assert silver_release.choice(row) == "A"
    row["source_version_ids"] = ["p", "b", "a"]
    assert silver_release.choice(row) == "B"
    row["cited_version_ids"] = ["p"]
    with pytest.raises(ValueError):
        silver_release.choice(row)


def test_pairs_preserve_prior_splits_and_gate():
    from src.training import silver_pairs

    original = read(silver_release.REPORT)
    merged = read(Path("docs/silver_pairs.json"))
    assert merged["screen"]["previous"] == original["split_sha256"]
    assert merged["screen"]["generated"] == len(
        silver_pairs.TABLE.read_text(encoding="utf8").splitlines()
    )
    assert merged["screen"]["stats"]["passed"] == len(silver_pairs.NOTES) == merged["peer_review"]
    assert merged["accepted"] == sum(ok for ok, _ in silver_pairs.NOTES.values())
    assert (
        merged["merged"]["passed"]
        == original["accepted"] + merged["accepted"]
        == merged["masks"]["checked"]
    )
    assert merged["merged"]["cross_document_answers"] == 2
    assert merged["shortfall"] == 1054 and merged["training_allowed"] is False
    assert merged["gate_c"] == "pilot_only" and merged["day34"] == "skipped"
    with pytest.raises(ValueError):
        silver_pairs.research("dev")


def test_unused_inventory_is_disjoint_and_complete():
    from src.training import silver_coverage

    report = read(Path("docs/silver_coverage.json"))
    assert report["remaining"] == sum(report["categories"].values())
    assert report["remaining"] + report["used_in_designs"] == report["pool"]
    assert sum(report["unpaired_by_split"].values()) == report["categories"]["unpaired_clause"]
    assert report["training_allowed"] is False
    with pytest.raises(ValueError):
        silver_coverage.inventory({}, {"unknown"})


def test_release_consistent_with_no_training_gate():
    spec = read(silver_release.SPEC)
    report = read(silver_release.REPORT)
    assert digest(spec) == report["config_sha256"]
    assert digest(read(teacher_confirm.REPORT)) == spec["teacher_sha256"]
    assert digest(report["screen"]) == spec["screen_sha256"]
    assert report["generated"] == 1547 and report["reviewed"] == report["accepted"] + report["held"]
    assert (
        report["accepted"]
        == report["masks"]["checked"]
        == sum(report["all_accepted"]["by_split"].values())
    )
    assert report["shortfall"] + report["accepted"] == 1500 and report["shortfall"] > 0
    assert not report["training_allowed"] and report["gate_c"] == "pilot_only"
    for name, role in (("scenarios", "scenario"), ("selection", "case_quote")):
        lines = Path(f"configs/silver_{name}.tsv").read_text(encoding="utf8").splitlines()
        assert digest(lines) == spec[name + "_sha256"]
        assert len(silver_release.notes(lines)) == sum(report["by_role"][role].values())
        with pytest.raises(ValueError):
            silver_release.notes(lines + lines[:1])


def test_reader_rejects_changed_data_and_duplicate_json_fields(tmp_path):
    path = tmp_path / "draft.json"
    path.write_text('{"id":"a","id":"b"}', encoding="utf8")
    with pytest.raises(ValueError):
        silver_release.load(path)
    path.write_text('{"id":"b"}', encoding="utf8")
    with pytest.raises(ValueError):
        silver_release.locked(path, digest({"id": "a"}))
    with pytest.raises(ValueError):
        silver_release.research("blind_test")


def test_split_reader_separates_roles_and_checks_overlap(monkeypatch):
    monkeypatch.setattr(silver_screen.sc, "source_keys", lambda r: {r["group"]})
    rows = {
        "x": dict(split="train", role="scenario", group="a"),
        "y": dict(split="val", role="case_quote", group="a"),
    }
    marks = [
        dict(sample_id=uid, role=r["role"], split=r["split"], decision="accept")
        for uid, r in rows.items()
    ]
    ledger = dict(records=marks)
    with pytest.raises(ValueError, match="overlap"):
        silver_release.split_rows(ledger, rows)
    marks[1]["decision"] = "hold"
    slices = silver_release.split_rows(ledger, rows)
    assert slices["val"] == [] and not slices["train"][0]["training_allowed"]
    assert (
        not slices["train"][0]["human_approved"]
        and slices["train"][0]["review_status"] == "ai_reviewed"
    )
    for field, value in [("role", "lookup_control"), ("split", "val"), ("decision", "fix")]:
        bad = deepcopy(ledger)
        bad["records"][0][field] = value
        with pytest.raises(ValueError):
            silver_release.split_rows(bad, rows)
