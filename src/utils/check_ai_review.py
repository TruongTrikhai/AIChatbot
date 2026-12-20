"""Validate an AI review against the frozen original labels and provision versions."""

import argparse
import json
from datetime import date
from pathlib import Path

from src.ingestion.review_references import fingerprint, unique
from src.ingestion.reference_graph import ReferenceGraph
from src.utils.check_contract_block import _read


def validate(drafts, reviews, graph):
    originals = unique(drafts, "sample_id")
    checked = unique(reviews, "sample_id")
    if not originals or originals.keys() != checked.keys():
        raise ValueError("Different review coverage")
    flagged = edited = expanded = repeated = 0
    all_refs, extra_refs = set(), set()
    for key, old in originals.items():
        row = checked[key]
        log = row["review_log"]
        if log["original_sha256"] != fingerprint(old):
            raise ValueError("Changed draft")
        allowed = {"reference_answer", "reviewer", "review_status", "disagreement_notes", "notes"}
        if any(row[k] != old[k] for k in old.keys() - allowed):
            raise ValueError("Unexpected change to annotation")
        if (
            row["review_status"] != "ai_reviewed"
            or row["human_approved"] is not False
            or not row["reviewer"]
            or not row["reference_answer"].strip()
        ):
            raise ValueError("Invalid AI review")
        initial = log["initial"]
        if len(initial) < 2 or not all(initial):
            raise ValueError("Missing cross-review")
        checks = log["rechecks"]
        for item in [*initial.values(), *checks]:
            if item["status"] not in {"OK", "CHECK"} or not item["reason"].strip():
                raise ValueError("Invalid assessment")
        issue = any(v["status"] == "CHECK" for v in initial.values())
        added = row["supporting_version_ids"]
        changed = row["reference_answer"] != old["reference_answer"]
        if (issue or changed or added) and not (row.get("disagreement_notes") or "").strip():
            raise ValueError("Missing disposition")
        if (changed or added) and not checks:
            raise ValueError("Missing recheck")
        if any(c["model"] not in initial for c in checks) or (
            checks and checks[-1]["status"] != "OK"
        ):
            raise ValueError("Unresolved recheck")
        refs = {v for group in row["required_evidence_sets"] for v in group}
        if (not refs and added) or len(added) != len(set(added)) or refs.intersection(added):
            raise ValueError("Invalid supporting references")
        docs = {v.split("_")[0] for v in refs}
        for vid in refs.union(added):
            if (
                vid not in graph.nodes
                or vid.split("_")[0] not in docs
                or not graph.effective(vid, date.fromisoformat(row["applicable_date"]))
            ):
                raise ValueError("Unknown, unrelated or ineffective evidence")
        all_refs.update(refs)
        extra_refs.update(added)
        flagged += issue
        edited += changed
        repeated += bool(checks)
        expanded += bool(added)
    return dict(
        samples=len(originals),
        flagged=flagged,
        expanded=expanded,
        edited=edited,
        rechecked=repeated,
        citations=len(all_refs),
        supporting=len(extra_refs),
        combined=len(all_refs | extra_refs),
        human_approved=0,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("graph", type=Path)
    cli.add_argument("review", type=Path)
    cli.add_argument("drafts", type=Path, nargs="+")
    args = cli.parse_args()
    originals = [row for path in args.drafts for row in _read(path)]
    print(json.dumps(validate(originals, _read(args.review), ReferenceGraph.load(args.graph))))
