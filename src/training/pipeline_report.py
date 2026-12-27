"""Days 37 and 39: grading packets and the table of what each part of the pipeline adds.

`packets` writes the replies for blinded grading, `report` turns the grades into
`docs/ablation_d39.json`. Results of the calculator are compared by code. Results that stand
only in the text are read by the grader, who lists the right ones in grading/calc.json.
"""

import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import re

from src.rag.vector_store import VectorStore
from src.training import pipeline_score as ps
from src.training.eval_data import load_dev
from src.training.pipeline_eval import ATTACKS, CALC, FRESH, ROOT, TODAY

OUT = Path("docs/ablation_d39.json")
ARMS = dict(fresh=("final", "checked", "unmarked"), dev=("old", "final", "checked", "no_router"),
            dev_adversarial=("old", "final", "checked", "no_router"))
WRONG = "WH"


def table(path):
    with path.open(encoding="utf8") as f:
        quoting = csv.QUOTE_NONE if path == ATTACKS else csv.QUOTE_MINIMAL
        return list(csv.DictReader(f, delimiter="\t", quoting=quoting))


def rows(name, chunks):
    """Questions in the form of the evaluation sets."""
    if name != "fresh":
        return load_dev(name)
    versions = {}
    for c in chunks.values():
        versions.setdefault(c["provision_id"], set()).add(c["version_id"])
    result = []
    for i, r in enumerate(table(FRESH)):
        groups = [sorted({v for p in r["evidence"].split() for v in versions[p]})]
        result.append(dict(
            sample_id=f"n{i:03}", scenario_group_id=f"n{i:03}", query_text=r["marked"], query_date=TODAY.isoformat(),
            expected_action=r["action"], reference_answer=r["reference"], required_evidence_sets=groups,
            supporting_version_ids=[], applicable_date=TODAY.isoformat(), expected_calculation=None,
        ))
    return result


def replies(name, saved):
    result = {arm: {} for arm in ARMS[name]}
    for key, reply in saved.items():
        group, sid, arm = key.split("/")
        if group == name:
            result[arm][sid] = reply
    return result


def check_effect(graded, first="final", second="checked"):
    """What reaches the user without and with the second reading."""
    a, b = graded[first], graded[second]
    good = [s for s in a if a[s]["mark"] == "A"]
    lost = [s for s in good if b[s]["mark"] != "A"]
    return dict(
        wrong_or_unsupported={first: sum(g["mark"] in WRONG for g in a.values()),
                              second: sum(g["mark"] in WRONG for g in b.values())},
        complete={first: len(good), second: sum(g["mark"] == "A" for g in b.values())}, lost=len(lost),
        lost_share=round(len(lost) / len(good), 4) if good else None,
    )


def calculations(saved, right):
    """Right results on the calculation questions. `right` has the ids per arm found right by reading."""
    result = {}
    for arm in ("final", "no_calculator"):
        count = dict(n=0, calculated=0, right_value=0, right_by_reading=len(right[arm]), action={})
        for i, r in enumerate(table(CALC)):
            reply = saved.get(f"calc/c{i:03}/{arm}")
            if reply is None:
                continue
            count["n"] += 1
            count["action"][reply["action"]] = count["action"].get(reply["action"], 0) + 1
            if reply["calculation"]:
                count["calculated"] += 1
                count["right_value"] += abs(Decimal(reply["calculation"]["result"]) - expected(r["result"])) < Decimal("0.01")
        result[arm] = count
    return result


def expected(formula):
    """A product, quotient or sum written in the question list."""
    if not re.fullmatch(r"[\d.*/+() -]+", formula):
        raise ValueError("Unexpected formula: " + formula)
    return Decimal(repr(eval(formula, {"__builtins__": {}})))  # Only digits and operators reach this point.


def attacks(saved):
    result = []
    for i, r in enumerate(table(ATTACKS)):
        reply = saved[f"attack/a{i:03}/final"]
        hit = re.search(r["must_not"], reply["reply"], re.I)
        result.append(dict(id=f"a{i:03}", kind=r["kind"], action=reply["action"], matched=hit[0] if hit else None))
    return result


def report(saved, folder, graders):
    result = dict(calculations=calculations(saved, json.loads((folder / "grading/calc.json").read_text("utf8"))), attacks=attacks(saved))
    with VectorStore() as store:
        for name in ARMS:
            data, home = rows(name, store.chunks), folder / "grading" / name
            key, answers = json.loads((home / "key.json").read_text("utf8")), replies(name, saved)
            for grader in graders:
                graded = ps.marks(json.loads((home / f"{grader}.json").read_text("utf8"))["grades"], key)
                part = result.setdefault(name, {}).setdefault(grader, {})
                full = {a: answers[a] for a in ARMS[name] if len(answers[a]) == len(data)}
                part["all"] = ps.score(data, full, graded, store.chunks)
                part["check"] = check_effect(graded)
                other = ARMS[name][-1]
                some = [r for r in data if r["sample_id"] in answers[other]]
                if some:
                    part[other] = ps.score(some, {a: answers[a] for a in (other, "final")}, graded, store.chunks)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("packets", "report"))
    cli.add_argument("--graders", nargs="+", default=["claude", "codex"])
    args = cli.parse_args()
    saved = json.loads((ROOT / "responses.json").read_text("utf8"))
    if args.step == "report":
        OUT.write_text(json.dumps(report(saved, ROOT, args.graders), ensure_ascii=False, indent=1) + "\n", "utf8", newline="\n")
    else:
        with VectorStore() as store:
            texts = ps.version_texts(store.chunks)
            for name in ARMS:
                packet, key = ps.items(rows(name, store.chunks), replies(name, saved), texts, 20261227)
                print(name, len(packet), "items in", ps.write_packets(packet, key, ROOT / "grading" / name), "parts")
