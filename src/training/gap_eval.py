"""One score of the step that asks back after reading the law (gate decision 42).

160 questions that Codex wrote and nobody read. The same pipeline runs with and without the step.
`freeze` fixes the code, the questions and the rule; `run` answers; `score` compares the actions.
"""

import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from src.rag.baseline import Baseline
from src.training import pipeline_eval

QUESTIONS = Path("outputs/router_lora/test/out.json")
ROOT = Path("outputs/gap_eval")
LOCK = ROOT / "frozen.json"
TODAY = date(2026, 12, 27)
ACTIONS = ("answer", "calculate", "clarify", "abstain", "escalate", "out_of_scope")
ARMS = ("before", "after")
SLACK = 3  # answerable questions that may be lost beyond those lost before


def snapshot():
    files = sorted(Path("src/rag").glob("*.py")) + [Path(__file__).relative_to(Path.cwd()), QUESTIONS]
    return {p.as_posix(): sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in files}


def questions():
    if json.loads(LOCK.read_text("utf8")) != snapshot():
        raise SystemExit("Changed since the freeze")
    return json.loads(QUESTIONS.read_text("utf8"))["items"]


def systems(store, expander, models):
    base = [store, expander, models.generate]
    return {arm: Baseline(*base, read=models.read, write=models.write, ask=arm == "after") for arm in ARMS}


def table(rows, actions):
    """Right answers by expected action, and what the others became."""
    result = {}
    for action in ACTIONS:
        found = Counter(a for r, a in zip(rows, actions, strict=True) if r["action"] == action)
        if found:
            result[action] = dict(right=found[action], n=sum(found.values()), became=dict(found))
    return dict(right=sum(v["right"] for v in result.values()), n=len(rows), by_action=result)


def lost(rows, actions):
    """Questions that can be answered but were asked back or declined."""
    can = ("answer", "calculate")
    return sum(r["action"] in can and a not in can for r, a in zip(rows, actions, strict=True))


def score(rows, saved):
    actions = {arm: [saved[f"gap/{i:03}/{arm}"]["action"] for i in range(len(rows))] for arm in ARMS}
    result = {arm: table(rows, found) | dict(lost=lost(rows, found)) for arm, found in actions.items()}
    before, after = (result[arm] for arm in ARMS)
    return result | dict(passed=after["right"] > before["right"] and after["lost"] <= before["lost"] + SLACK)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("freeze", "run", "score"))
    cli.add_argument("--gpu", choices=("T4", "L4", "G4", "A100"), default="L4")
    args = cli.parse_args()
    if args.step == "freeze":
        if LOCK.exists():
            raise SystemExit("Already frozen")
        ROOT.mkdir(parents=True, exist_ok=True)
        LOCK.write_text(json.dumps(snapshot(), indent=1), "utf8")
    elif args.step == "run":
        items = [("gap", f"{i:03}", r["question"], TODAY, ARMS) for i, r in enumerate(questions())]
        pipeline_eval.execute(items, ROOT, args.gpu, build=systems)
    else:
        result = score(questions(), json.loads((ROOT / "responses.json").read_text("utf8")))
        (ROOT / "score.json").write_text(json.dumps(result, indent=1), "utf8")
        print(json.dumps(result, indent=1))
