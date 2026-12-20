"""Pilot metrics use artificial local pairs, never the evaluation corpus."""

from copy import deepcopy
import json

import pytest

from src.utils.annotation_pilot import summarize


@pytest.fixture
def pair(tmp_path):
    draft = {
        "sample_id": "case",
        "scenario_group_id": "group",
        "paraphrase_family_id": "family",
        "pilot_only": True,
        "split": "unassigned",
        "review_status": "draft",
        "query_text": "private question",
        "reference_answer": "private answer",
        "minutes_per_sample": 1,
        "difficulty": "easy",
        "expected_action": "answer",
        "topic": "wage_overtime",
        "applicable_date": "2025-12-31",
        "temporal_regime": "historical",
        "required_evidence_sets": [["74-2024-ND-CP_D3_K1_v1"]],
        "evidence_cardinality": "single",
    }
    review = dict(deepcopy(draft), reviewer="model", review_status="ai_reviewed")

    def run(before=None, after=None, *, self_review=False):
        paths = [tmp_path / "a.jsonl", tmp_path / "b.jsonl"]
        for path, rows in zip(paths, (before or [draft], after or [review])):
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf8")
        return summarize(*paths, self_review=self_review)

    return draft, review, run


def test_nearest_rank_p90_join_by_id_and_private_output(pair):
    draft, review, run = pair
    before = [dict(draft, sample_id=str(i), minutes_per_sample=i) for i in range(1, 11)]
    after = [dict(review, sample_id=str(i), minutes_per_sample=i) for i in range(10, 0, -1)]
    after[1]["applicable_date"] = "2025-10-01"
    after[1]["required_evidence_sets"] = [["74-2024-ND-CP_D5_K1_v1"]]
    after[2]["expected_action"] = "calculate"
    after[2]["expected_calculation"] = {
        "rule_id": "rule",
        "rule_version": "1",
        "inputs": {"a": 1},
        "expected_result": "1",
        "unit": "day",
    }
    result = run(before, after)
    assert result["p90_minutes"] == 9 and result["mean_minutes"] == 5.5
    assert result["revision_rate"] == 0.2
    assert result["revision_reasons"] == {"time": 1, "evidence": 1, "action": 1, "other": 0}
    assert "private" not in json.dumps(result)


def test_reviewer_notes_alone_do_not_change_label(pair):
    _, review, run = pair
    review["disagreement_notes"] = "Reviewed"
    assert run()["revisions"] == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"review_status": "draft"},
        {"pilot_only": False},
        {"split": "blind_test"},
        {"sample_id": "other"},
        {"query_text": "edited"},
        {"expected_action": "clarify"},
        {"expected_action": "calculate"},
        {"required_evidence_sets": [[]]},
        {"applicable_date": "2026-01-01"},
        {"required_evidence_sets": [["bad-id"]]},
        {"topic": "leave"},
        {"temporal_regime": "missing_date"},
        {"temporal_regime": "not_applicable"},
        {"temporal_regime": "out_of_coverage"},
        {"evidence_cardinality": "multi"},
    ],
)
def test_reject_mixed_inputs_and_incomplete_or_expired_evidence(pair, changes):
    _, review, run = pair
    review.update(changes)
    with pytest.raises(ValueError):
        run()


@pytest.mark.parametrize("minutes", [0, -1, True, float("inf"), float("nan")])
def test_invalid_timing(pair, minutes):
    draft, review, run = pair
    draft["minutes_per_sample"] = review["minutes_per_sample"] = minutes
    with pytest.raises(ValueError):
        run()


def test_duplicate_id_rejected(pair):
    draft, _, run = pair
    with pytest.raises(ValueError, match="duplicate"):
        run(before=[draft, draft])


def test_reject_non_finite_calculation(pair):
    _, review, run = pair
    review["expected_action"] = "calculate"
    review["expected_calculation"] = {
        "rule_id": "rule",
        "rule_version": "1",
        "inputs": {"a": 1},
        "expected_result": "NaN",
        "unit": "day",
    }
    with pytest.raises(ValueError, match="finite"):
        run()


@pytest.fixture
def delayed(pair):
    draft, review, run = pair
    draft.update(annotator="author", drafted_at="2026-01-01T10:00:00+07:00")
    review.update(
        draft,
        reviewer="author",
        review_status="ai_self_reviewed",
        reviewed_at="2026-01-01T05:00:00+00:00",
        self_review_notes="checked",
    )
    return review, run


def test_self_review_at_two_hours_and_valid_month(delayed):
    review, run = delayed
    review.update(event_start="2025-12-01", event_end="2025-12-31")
    stats = run(self_review=True)
    assert stats["minimum_review_delay_seconds"] == 7200
    assert stats["revision_reasons"]["time"] == stats["revisions"] == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"reviewed_at": "2026-01-01T04:59:59+00:00"},
        {"reviewed_at": "2026-01-01T05:00:00"},
        {"reviewed_at": "2999-01-01T05:00:00+00:00"},
        {"reviewer": "different"},
        {"drafted_at": "2026-01-01T00:00:00+00:00"},
        {"self_review_notes": " "},
        {"review_status": "ai_reviewed"},
        {"event_start": "2025-12-01"},
        {"event_start": "2025-12-01", "event_end": "2025-12-29"},
        {"event_start": "2025-12-01", "event_end": "2026-01-01"},
        {"event_start": "2025-12-01", "event_end": "2025-12-31", "event_date": "2025-12-31"},
    ],
)
def test_reject_false_self_review_or_invalid_event_window(delayed, changes):
    review, run = delayed
    review.update(changes)
    with pytest.raises(ValueError):
        run(self_review=True)
