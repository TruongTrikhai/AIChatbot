"""Pre-D34. Does a stated calculation reach the validated calculator with the right inputs?

configs/calc_fresh.tsv was locked before `src/rag/calc_inputs.py` was written and is scored
once, after `freeze`. The router is the frozen checklist router; only input reading is new.
`settle` was added after that score, so `confirm` now refuses to run again.
"""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from src.ingestion.manifest import load_legal_manifest
from src.rag import calc_inputs
from src.rag.calculator import CalculatorRefusal
from src.rag.query_router import QueryRouter
from src.training import router_checklist as checklist, router_fresh as fresh, router_llm as base

ROOT = base.ROOT / "calculation"
CASES = Path("configs/calc_fresh.tsv")
LOCK = "12dbbe825f23101e37236dd806681fc5c7dc4368c30a15d1fe5f990b3fb9de9f"
KIND = dict(tinh_lam_them="overtime", tinh_phep_nam="annual_leave", tinh_thoi_viec="severance")


def compute(question, want, day, today, rule, calculator):
    """Return the calculation and None, or None and the question to ask back.

    Two parsers read the inputs. The older one is used alone only when the question names no
    known kind; if both read a value differently, nothing is computed.
    """
    kind = KIND.get(want) or rule.calculation
    if kind is None:
        return None, "Bạn muốn tính tiền làm thêm, số ngày phép năm hay trợ cấp thôi việc?"
    reading = calc_inputs.read(question, kind)
    facts = reading.facts if reading.ready else None
    if rule.action == "calculate" and rule.calculation == kind:
        if facts is None and reading.doubt is None:
            facts = rule.facts
        elif facts is not None and any(
            None not in (a := getattr(facts, name), b := getattr(rule.facts, name)) and a != b
            for name in calc_inputs.LABELS
            if hasattr(facts, name)
        ):
            facts = None
    if facts is None:
        return None, calc_inputs.ask(reading, kind)
    try:
        return calculator.calculate(kind, facts, day or today, query_date=today), None
    except CalculatorRefusal:
        return None, calc_inputs.ask(reading, kind)


def settle(question, want, action, day, today, rule, calculator, missing):
    """Final action and text for a question that may be a calculation.

    Added after the locked score. The router's word list for facts is coarser than the
    reader ("hai tiếng", "khuyết tật"), so a missing input is only reported if the reader
    also lacks it. An unclear event date still asks back.
    """
    if action != "calculate" and not (
        action == "clarify" and want in KIND and "event_date" not in missing
    ):
        return action, None
    result, asked = compute(question, want, day, today, rule, calculator)
    if result is None:
        return "clarify", asked
    return "calculate", "\n".join([result.explanation, *result.notes])


def fingerprint():
    files = ("src/rag/calc_inputs.py", "src/rag/calculator.py", "src/training/calc_fresh.py")
    parts = [Path(f).read_bytes().replace(b"\r\n", b"\n") for f in files]
    return sha256(b"\n".join(parts) + checklist.fingerprint().encode()).hexdigest()


def freeze():
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "frozen.json").open("x") as f:
        json.dump(dict(calculation=fingerprint()), f)
    print(fingerprint())


def load():
    raw = CASES.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != LOCK:
        raise ValueError("Locked questions changed")
    lines = raw.decode("utf8").splitlines()
    return [dict(zip(lines[0].split("\t"), x.split("\t"), strict=True)) for x in lines[1:]]


def expected(text):
    """A product, sum or quotient written out in the locked file, e.g. 12*7/12."""
    total = Decimal(0)
    for term in text.split("+"):
        value, *rest = term.replace("/", "*/").split("*")
        value = Decimal(value)
        for x in rest:
            value = value / Decimal(x[1:]) if x.startswith("/") else value * Decimal(x)
        total += value
    return total


def confirm():
    from src.rag.baseline import Baseline
    from src.rag.expansion import Expander
    from src.rag.vector_store import VectorStore

    if json.loads((ROOT / "frozen.json").read_text()) != dict(calculation=fingerprint()):
        raise ValueError("Calculation changed after freeze")
    rows, today = load(), fresh.AS_OF
    questions = [r["question"] for r in rows]
    slots = base.read_slots([dict(question=q, date=str(today)) for q in questions], ROOT / "slots")
    wants = checklist.read_wants(questions, ROOT / "wants")
    manifest, router = load_legal_manifest(), QueryRouter()
    details, old, new, routed = [], Counter(), Counter(), Counter()
    with VectorStore() as store:
        calculator = Baseline(store, Expander.local(store), None).calculator
        for row, slot, want in zip(rows, slots, wants, strict=True):
            q, goal = row["question"], row["action"]
            rule = router.route(q, today)
            action, day, missing = checklist.route(slot, want, q, str(today), manifest, rule)
            routed[goal, action] += 1
            result, asked = None, None
            if action == "calculate":
                result, asked = compute(q, want, day, today, rule, calculator)
                action = "calculate" if result else "clarify"
            before = None
            if rule.action == "calculate":
                try:
                    before = calculator.calculate(
                        rule.calculation, rule.facts, rule.applicable_date, query_date=today
                    ).result
                except CalculatorRefusal:
                    pass
            truth = expected(row["result"]) if goal == "calculate" else None

            def grade(value, chosen):
                if value is None:
                    return "right" if goal == "clarify" and chosen == "clarify" else "not_computed"
                same = truth is not None and abs(Decimal(value) - truth) <= Decimal("0.01")
                return "right" if same else "wrong_amount"

            verdict = grade(result.result if result else None, action)
            new[goal, verdict] += 1
            old[goal, grade(before, "clarify" if rule.action == "clarify" else rule.action)] += 1
            details.append(
                dict(question=q, goal=goal, action=action, want=want, verdict=verdict,
                     result=result.result if result else None, truth=str(truth), asked=asked,
                     missing=missing)
            )
    done = sum(v for (_, verdict), v in new.items() if verdict == "right")
    report = dict(
        n=len(rows), right=done, ci95=fresh.wilson(done, len(rows)),
        new={f"{a}:{b}": v for (a, b), v in sorted(new.items())},
        old={f"{a}:{b}": v for (a, b), v in sorted(old.items())},
        router={f"{a}->{b}": v for (a, b), v in sorted(routed.items())},
        details=details,
    )
    with (ROOT / "score.json").open("x", encoding="utf8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in report.items() if k != "details"}, indent=1))
    for d in details:
        if d["verdict"] != "right":
            print(d["goal"], d["action"], d["want"], d["result"], d["truth"], d["asked"], d["missing"], "|", d["question"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("freeze", "confirm"))
    globals()[cli.parse_args().step]()
