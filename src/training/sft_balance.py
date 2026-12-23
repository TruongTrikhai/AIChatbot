"""Create a source-disjoint review queue from existing drafts. No training export."""

from collections import Counter
import json
from pathlib import Path

from src.training.sft_readiness import (
    ROOT,
    check,
    read,
    freeze,
    digest,
    prev,
    d,
    sc,
    articles,
    dev_versions,
    load_dev,
    teacher_articles,
    legacy,
    question,
    mask_check,
)
from src.training import sft_judge as judge
from src.training.sft_validation_d31 import cached
from src.utils.split_audit import inspect_pairs


def candidates():
    report = read(Path("docs/sft_judge.json"))
    marks = read(judge.FOLDER / "marks.json")
    check(digest(marks) == report["marks_sha256"], "Changed independent ratings")
    current = judge.material()
    val = [r for r in current if r["split"] == "val"]
    new = [
        r for r in current if r["split"] == "train" and judge.agreement(r, marks[r["sample_id"]])
    ]
    early_hash = read(sc.BASE)["jsonl_sha256"]["pilot_drafts"]
    early = map(json.loads, d.checked(prev.ROOT / "v1/pilot_drafts.jsonl", early_hash).splitlines())
    stops = [r for r in early if not r["failures"] and r["kind"] in {"partial", "missing"}]
    _, old = legacy()
    rows = [r for r in old if r["split"] == "train"] + stops + new
    check(
        all(
            r["sample_id"] == digest(r["messages"])[:20]
            and r["training_allowed"] is False
            and r["review_status"] == "pending_human"
            and not r["failures"]
            and not r["duplicate_flags"]
            for r in rows
        ),
        "Ineligible row",
    )
    return rows, val


def select(rows, forbidden):
    # Absolute counts are caps for a small human-review packet, never quotas for training.
    caps = {"answer": 34, "clarify": 8, "abstain": 8, "out_of_scope": 3}
    retained = []
    counts = Counter()
    for i in sorted(set(range(len(rows))) - forbidden, key=lambda i: rows[i]["sample_id"]):
        r = rows[i]
        action = r["expected_action"]
        if counts[action] < caps.get(action, 0):
            retained.append(r)
            counts[action] += 1
    return retained


def run():
    rows, val = candidates()
    qs = [question(r) for r in rows + val]
    checks = [r["query_text"] for r in load_dev()]
    transfer = read(Path("outputs/staged/transfer/locked.json"))
    check(
        digest(transfer) == read(Path("docs/teacher_transfer.json"))["protocol_sha256"],
        "Wrong transfer set",
    )
    checks.extend(r["question"] for r in transfer["cases"])
    texts = qs + checks
    raw, meta = cached(ROOT, "bge", texts, day="D32")
    vectors = d.mining.valid_vectors(raw, len(texts))
    _, pairs = inspect_pairs(
        [dict(query_text=q) for q in qs[: len(rows)]],
        [dict(query_text=q) for q in texts[len(rows) :]],
        vectors,
    )
    forbidden = set()
    for p in pairs:
        forbidden.add(p["i"])
        if p["j"] < len(rows):
            forbidden.add(p["j"])
    val_keys = set().union(*(sc.source_keys(r) for r in val))
    protect = teacher_articles() | articles(v for x in load_dev() for v in dev_versions(x))
    for i, r in enumerate(rows):
        if sc.source_keys(r) & val_keys or articles(r["source_version_ids"]) & protect:
            forbidden.add(i)
    ready = select(rows, forbidden)
    check(ready and len({r["sample_id"] for r in ready}) == len(ready), "Invalid queue")
    prev.view(ready, "balanced", folder=ROOT)
    report = dict(
        start=len(rows),
        similarity_pairs=len(pairs),
        blocked=len(forbidden),
        review=len(ready),
        actions=dict(Counter(r["expected_action"] for r in ready)),
        kinds=dict(Counter(r["kind"] for r in ready)),
        by_prompt=dict(Counter(r["prompt_version"] for r in ready)),
        questions_sha256=digest(texts),
        review_sha256=digest(ready),
        validation_rows=len(val),
        validation_pairs=len(val) * len(ready),
        mask=mask_check(ready),
        embedding=meta,
        training_allowed=False,
        human_approved=0,
    )
    freeze(Path("docs/sft_balance.json"), report)
    print(report)


if __name__ == "__main__":
    run()
