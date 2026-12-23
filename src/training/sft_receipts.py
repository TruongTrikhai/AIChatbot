"""Import offline notes and track conflicts. A receipt cannot authorize training."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read
from src.training.teacher_review import unique_fields

ROOT = Path("outputs/sft_recovery")
GRADES = {"ok", "fix", "reject", "uncertain"}


def packet(name):
    if name in {"validation_all", "train_review", "train_held", "disagreements", "balanced"}:
        return read(Path("outputs/d335") / f"{name}.json")
    if name == "transfer":
        page = Path("outputs/staged/transfer/short/priority.html").read_text(encoding="utf8")
        return json.loads(
            page.split('id="packet">')[1].split("</script>")[0], object_pairs_hook=unique_fields
        )
    if name in {"scenarios", "scenario_holds"}:
        return read(Path("outputs/sft_scenarios") / f"{name}.json")
    if name == "day32":
        return read(Path("outputs/day32/review_packet.json"))
    if name == "priority":
        page = Path("outputs/staged/fresh/short/priority.html").read_text(encoding="utf8")
        return json.loads(
            page.split('id="packet">')[1].split("</script>")[0], object_pairs_hook=unique_fields
        )
    check(name in {"teacher", "pilot", "strata", "unresolved"}, "Unknown review set")
    return read(ROOT / f"{name}.json")


def validate(bundle, payload):
    expected = {r["sample_id"] for r in bundle["rows"]}
    check(
        len(expected) == len(bundle["rows"]) and digest(bundle["rows"]) == bundle["digest"],
        "Invalid packet",
    )
    check(
        isinstance(payload, dict)
        and set(payload) == {"reviewer", "marks", "packet"}
        and payload["packet"] == bundle["digest"],
        "Stale review",
    )
    reviewer = payload["reviewer"]
    check(
        isinstance(reviewer, str)
        and reviewer.strip()
        and reviewer == reviewer.strip()
        and len(reviewer) <= 120,
        "Missing reviewer",
    )
    marks = payload["marks"]
    check(isinstance(marks, dict) and marks and marks.keys() <= expected, "Unknown sample")
    for mark in marks.values():
        check(
            isinstance(mark, dict)
            and set(mark) == {"grade", "note"}
            and isinstance(mark["grade"], str)
            and mark["grade"] in GRADES
            and isinstance(mark["note"], str)
            and mark["note"].strip(),
            "Missing grade or reason",
        )
    return payload


def audit(bundle, folder, submission=None):
    check(
        bundle["rows"]
        and digest(bundle["rows"]) == bundle["digest"]
        and len({r["sample_id"] for r in bundle["rows"]}) == len(bundle["rows"]),
        "Invalid packet",
    )
    ledger = folder / bundle["digest"]
    receipts = []
    for path in sorted(ledger.glob("*.json")):
        receipt = json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique_fields)
        check(path.stem == digest(receipt), "Changed review")
        receipts.append(validate(bundle, receipt))
    if submission:
        payload = validate(
            bundle,
            json.loads(submission.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields),
        )
        check(payload not in receipts, "Repeated review")
        freeze(ledger / (digest(payload) + ".json"), payload)
        receipts.append(payload)
    history = defaultdict(set)
    for item in receipts:
        for uid, mark in item["marks"].items():
            history[uid].add(mark["grade"])
    expected = {r["sample_id"] for r in bundle["rows"]}
    return dict(
        packet=bundle["digest"],
        receipts=len(receipts),
        reviewed=len(history),
        missing=sorted(expected - history.keys()),
        conflicts=sorted(k for k, v in history.items() if len(v) > 1),
        needs_action=sorted(k for k, v in history.items() if v != {"ok"}),
        identity_verified=False,
        training_allowed=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "queue",
        choices=[
            "day32",
            "priority",
            "pilot",
            "teacher",
            "strata",
            "unresolved",
            "scenarios",
            "scenario_holds",
            "validation_all",
            "train_review",
            "train_held",
            "disagreements",
            "transfer",
            "balanced",
        ],
    )
    parser.add_argument("submission", type=Path, nargs="?")
    args = parser.parse_args()
    result = audit(packet(args.queue), ROOT / "receipts", args.submission)
    print(json.dumps(result, ensure_ascii=False, indent=2))
