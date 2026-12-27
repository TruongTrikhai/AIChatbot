from src.training.gap_eval import score


def rows(*actions):
    return [dict(action=a) for a in actions]


def saved(before, after):
    pairs = dict(before=before, after=after)
    return {f"gap/{i:03}/{arm}": dict(action=a) for arm, found in pairs.items() for i, a in enumerate(found)}


def test_step_passes_only_with_more_right_and_few_answers_lost():
    asked = rows("clarify", *["answer"] * 8)
    good = score(asked, saved(["answer"] * 9, ["clarify"] + ["answer"] * 8))
    assert good["passed"] and good["after"]["right"] == 9 and good["after"]["lost"] == 0
    assert not score(asked, saved(["answer"] * 9, ["answer"] * 9))["passed"]
    many = rows(*["clarify"] * 9, *["answer"] * 4)
    assert score(many, saved(["answer"] * 13, ["clarify"] * 12 + ["answer"]))["passed"]
    assert not score(many, saved(["answer"] * 13, ["clarify"] * 13))["passed"]
