"""Offline post-audit of D33 predictions. Never promote a row to training."""

from collections import Counter
import re

from src.training import teacher_check_d33 as check
from src.training import teacher_slots_d33 as slots
from src.training import teacher_review as review
from src.training.teacher_guard_d32 import context
from src.training.teacher_pilot import digest, read, freeze

ROOT = slots.ROOT.parent / "audit_v2"


def words(text):
    return set(re.findall(r"\w+", text.lower().replace("bhxh", "bảo hiểm xã hội")))


def issues(prompt, previous, candidate):
    if not candidate:
        return ["invalid_output"]
    if candidate["action"] != "answer":
        return []
    question, _, sources = context(prompt)
    refs = set(candidate["sources"])
    if not refs or not refs.issubset(sources):
        return ["invalid_sources"]
    text = candidate["text"].lower()
    reasons = []
    if (
        previous
        and previous["action"] == "answer"
        and len(previous["sources"]) == 1
        and refs == set("AB")
    ):
        original = previous["sources"]
        (extra,) = refs - {original}
        matches = words(question) & words(text) & (words(sources[extra]) - words(sources[original]))
        if len(matches) < 2:
            reasons.append("unsupported_expansion")
    # A negated obligation with the very same exception can invert the rule.
    body = " ".join(sources[k] for k in sorted(refs)).lower()
    for m in re.finditer(r"\bkhông (phải [^,.;!?]{3,80}),\s*trừ\b", text):
        positive = re.escape(m[1]) + r"(?: theo [^,.;!?]{1,120})?,\s*trừ\b"
        if re.search(positive, body) and not re.search(r"không " + positive, body):
            reasons.append("possible_negation_flip")
            break
    return reasons


def audit(pilot, previous, candidate, marks, baseline_marks):
    before = review.worksheet(pilot, [previous])
    after = review.worksheet(pilot, [candidate])
    old_labels = review.validate_reviews(before, baseline_marks)
    new_labels = review.validate_reviews(after, marks)
    flags = []
    rows = []
    for request, a, b in zip(
        slots.original.requests(pilot), previous["outputs"], candidate["outputs"], strict=True
    ):
        if request["id"] != a["id"] or a["id"] != b["id"]:
            raise ValueError("Misaligned audit inputs")
        problems = issues(request["prompt"], review.parse(a), review.parse(b))
        if problems:
            flags.append(dict(id=b["id"], reasons=problems))
        # A citation expansion can be reverted to the exact, already-reviewed response.
        # Potential polarity conflicts stay in the denominator as failed outputs.
        if problems == ["unsupported_expansion"]:
            b = a
        elif problems:
            b = b | dict(raw="")
        rows.append(b)
    revised = candidate | dict(
        outputs=rows, policy="d33-post-audit", parent_sha256=digest(candidate)
    )
    sheet = review.worksheet(pilot, [revised])
    labels = old_labels | new_labels
    bound = dict(
        reviewer="codex_ai",
        sheet_sha256=digest(sheet),
        marks={
            str(i): labels[t["key"]]
            for i, t in enumerate(sheet["items"])
            if t["response"] is not None
        },
    )
    report, _ = slots.old.diagnostics(pilot, revised, bound)
    return (
        report | dict(flags=dict(Counter(reason for f in flags for reason in f["reasons"]))),
        flags,
        revised,
    )


def main():
    pilots = slots.pilots() | dict(check=check.prepare())
    results = {}
    for k, pilot in pilots.items():
        if k == "check":
            path = check.ROOT
            old = read(path / "previous.json")
            candidate = read(path / "candidate.json")
            marks = read(path / "candidate_marks.json")
            prior_marks = read(path / "previous_marks.json")
        else:
            old = read(slots.old.ROOT / k / "guarded.json")
            candidate = read(slots.ROOT / k / "candidate.json")
            marks = read(slots.ROOT / k / "marks.json")
            prior_marks = read(slots.old.ROOT / k / "guarded_marks.json")
        results[k], flags, record = audit(pilot, old, candidate, marks, prior_marks)
        freeze(ROOT / k / "flags.json", flags)
        freeze(ROOT / k / "diagnostic.json", record)
        print(k, results[k]["flags"], results[k]["metrics"]["overall"])
    freeze(ROOT / "report.json", dict(post_hoc=True, training_allowed=False, results=results))


if __name__ == "__main__":
    main()
