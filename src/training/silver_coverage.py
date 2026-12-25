"""Measure unused evidence after all locked v2.2 designs. Never produce training labels."""

from collections import Counter
from pathlib import Path
import re

from src.training import (
    silver_batch as batch,
    silver_cases,
    silver_pairs,
    silver_release as release,
)
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze


def inventory(pool, used):
    check(used <= pool.keys(), "Source inventory drift")
    remaining = []
    for cid in sorted(pool.keys() - used):
        row = pool[cid]
        text = batch.prev.text(row)
        suitable = batch.prev.suitable(row)
        if row["kind"] in ("area", "article"):
            category = "article_or_area"
        elif not suitable:
            category = "outside_short_text_filter"
        elif row["kind"] == "point":
            category = "needs_parent_and_competitor"
        elif len(text.split()) < 15 or not text.endswith("."):
            category = "outside_pair_length_or_ending"
        else:
            category = "unpaired_clause"
        remaining.append(
            dict(
                chunk_id=cid,
                content_hash=row["content_hash"],
                category=category,
                split=batch.prev.side(batch.d.mining.article(row["version_id"])),
                explicit_reference=bool(re.search(r"\b(?:khoản|điểm|Điều)\s+\w+", text)),
            )
        )
    return remaining


def main():
    pool = batch.available()
    summary = release.load(release.REPORT)["screen"]
    plans = release.locked(batch.ROOT / "design.json", summary["design_sha256"])
    point = release.locked(silver_cases.ROOT / "design.json", summary["case_design_sha256"])
    pairs = release.locked(
        silver_pairs.ROOT / "pilot.json",
        release.load(Path("docs/silver_pairs.json"))["screen"]["pilot_sha256"],
    )
    used = (
        set(plans["sources"])
        | set(pairs["sources"])
        | {k for p in point["items"] for k in p["context"]}
    )
    remaining = inventory(pool, used)
    counts = Counter(r["category"] for r in remaining)
    check(sum(counts.values()) + len(used) == len(pool), "Incomplete inventory")
    clauses = [r for r in remaining if r["category"] == "unpaired_clause"]
    report = dict(
        pool=len(pool),
        used_in_designs=len(used),
        remaining=len(remaining),
        categories=dict(counts),
        unpaired_by_split=dict(Counter(r["split"] for r in clauses)),
        unpaired_with_references=sum(r["explicit_reference"] for r in clauses),
        inventory_sha256=digest(remaining),
        training_allowed=False,
    )
    freeze(silver_pairs.ROOT / "unused.json", remaining)
    freeze(Path("docs/silver_coverage.json"), report)
    print(report)


if __name__ == "__main__":
    main()
