"""Day 45: compare the frozen release test with the limits in `configs/release_criteria.yaml`.

`python -m src.utils.release_gates` prints one line per limit and the release tier. The limits of
the code (quotes aside) are covered by the test suite and are not repeated here.
"""

import argparse
import json
from pathlib import Path

import yaml

CRITERIA, SCORES = Path("configs/release_criteria.yaml"), Path("docs/blind_d43.json")
GRADES = Path("outputs/day43/grading")
WRONG = "WHX"
SETS = dict(blind="blind_test", release_adversarial="release_adversarial")  # name in the criteria, in the results


def values(score):
    """The final system's figures that have a limit."""
    scope = score["by_action"]["out_of_scope"]
    return dict(
        overall_success=score["overall_success"],
        answer_correctness=score["answer_correctness"],
        wrong_or_unsupported_replies_max=sum(score["marks"].get(m, 0) for m in WRONG),
        temporal_validity=score["temporal"]["right"] / score["temporal"]["n"],
        out_of_scope_recall=scope["recall"],
    )


def compare(limits, scores, critical):
    """(set, grader, limit, value, wanted, met) for each limit and grader."""
    rows = []
    for name, stored in SETS.items():
        for grader, score in scores[stored].items():
            found = values(score["final"])
            for limit, wanted in limits[name].items():
                value = found[limit]
                met = value is not None and (value <= wanted if limit.endswith("_max") else value >= wanted)
                rows.append((name, grader, limit, value, wanted, met))
            quotes = score["final"]["quotes"]
            rows.append((name, grader, "quotes_found_word_for_word", quotes["good"], quotes["n"], quotes["good"] == quotes["n"]))
    wanted = limits["both_sets"]["critical_errors_marked_by_both_graders_max"]
    return [*rows, ("both", "both", "critical_errors", critical, wanted, critical <= wanted)]


def shared_critical(folder=GRADES):
    """Replies of the final system that both graders call critical."""
    count = 0
    for home in (folder / name for name in SETS.values()):
        key = json.loads((home / "key.json").read_text("utf8"))
        marked = [
            {g["id"] for g in json.loads((home / f"{grader}.json").read_text("utf8"))["grades"] if g["critical"]}
            for grader in ("claude", "codex")
        ]
        count += sum(arm == "final" for item in set.intersection(*marked) for arm, _ in key[item])
    return count


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    limits = yaml.safe_load(CRITERIA.read_text("utf8"))["minimum_prototype_gates"]
    rows = compare(limits, json.loads(SCORES.read_text("utf8")), shared_critical())
    for name, grader, limit, value, wanted, met in rows:
        print("met " if met else "FAIL", name, grader, limit, round(value, 3), "limit", wanted)
    print("Tier 2 limits met" if all(r[-1] for r in rows) else "Tier 1 only")
