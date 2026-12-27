import pytest
import yaml

from src.utils.release_gates import CRITERIA, compare


def score(**changes):
    return dict(
        overall_success=0.8, answer_correctness=0.9, marks=dict(A=100, W=3), temporal=dict(n=50, right=50),
        by_action=dict(out_of_scope=dict(recall=1.0)), quotes=dict(n=9, good=9),
    ) | changes


@pytest.mark.parametrize(
    "changes,critical,failed",
    [
        ({}, 0, []),
        (dict(overall_success=0.74), 0, ["overall_success"]),
        (dict(marks=dict(W=5, H=5, X=3)), 0, ["wrong_or_unsupported_replies_max"]),
        (dict(quotes=dict(n=9, good=8)), 0, ["quotes_found_word_for_word"]),
        ({}, 4, ["critical_errors"]),
    ],
)
def test_one_missed_limit_by_one_grader_is_enough_to_fail(changes, critical, failed):
    limits = yaml.safe_load(CRITERIA.read_text("utf8"))["minimum_prototype_gates"]
    good = dict(final=score())
    scores = dict(blind_test=dict(claude=good, codex=dict(final=score(**changes))), release_adversarial=dict(claude=good))
    assert [r[2] for r in compare(limits, scores, critical) if not r[-1]] == failed
