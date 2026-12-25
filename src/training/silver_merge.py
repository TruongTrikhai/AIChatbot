"""Close the pre-D34 review and merge accepted samples into a new research snapshot.

close    Needs the locked evaluation snapshot. Earlier snapshots stay untouched.
preview  Same checks except that snapshot. Writes counts only, never a dataset.
Nothing here opens training.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from src.training import silver_pairs, silver_release as release, silver_review as review
from src.training.sft_pilot_d31 import CORPUS, check
from src.training.teacher_pilot import digest, freeze, read

BASE = Path("outputs/silver/pre_d34/v2")
ROOT = BASE / "release"
REPORT = Path("docs/silver_pre_d34.json")
PREVIEW = BASE / "review/preview.json"
INPUTS = {"s": BASE / "selection_v2", "p": BASE / "pilot100"}


def reselected(row, token):
    """New ID for a reused draft. The parent keeps its original flags and stays quarantined."""
    broken = [k for k, v in row["validation_scores"].items() if v is not True]
    check(row["failures"] == broken == ["duplicate_screen"], "Reselection only clears duplicates")
    parent = row["sample_id"]
    return row | dict(
        sample_id=digest([parent, token])[:20],
        parent_sample_id=parent,
        parent_duplicate_flags=row["duplicate_flags"],
        reselection_sha256=token,
        duplicate_flags=[],
        failures=[],
        validation_scores=row["validation_scores"] | dict(duplicate_screen=True),
        review_status="pending_ai",
        disposition="await_review",
    )


def complete(row):
    """Only refusals and escalations may skip the date check, because they cite nothing."""
    skipped = {k for k, v in row["validation_scores"].items() if v is None}
    return (
        not row["failures"]
        and not row["duplicate_flags"]
        and bool(row["validation_scores"])
        and False not in row["validation_scores"].values()
        and (not skipped or (skipped == {"temporal"} and not row["sources"]))
    )


def candidates():
    """Alias to row, bound to the digests recorded by each screening run."""
    result = {}
    for tag, folder in INPUTS.items():
        name = "report.json" if tag == "s" else "screen.json"
        report = release.load(folder / name)
        rows = release.locked(folder / "candidates.json", report["candidates_sha256"])
        if tag == "s":
            reasons = read(folder / "reasons.json")
            check(not {r["sample_id"] for r in rows} & reasons.keys(), "Excluded draft")
            rows = [reselected(r, digest(report)) for r in rows]
        for n, row in enumerate(rows, 1):
            check(complete(row), "Unsafe candidate")
            result[f"{tag}{n:02}"] = row
    check(len({r["sample_id"] for r in result.values()}) == len(result), "Repeated sample")
    return result


def decide(rows, marks, critique, versions, reviewed_at):
    check(marks.keys() == rows.keys(), "Missing decision")
    entries = []
    for alias, row in rows.items():
        mark = marks[alias]
        check(mark["decision"] in ("accept", "hold") and mark["reason"].strip(), "Bad decision")
        accept = mark["decision"] == "accept"
        entries.append(
            dict(
                sample_id=row["sample_id"],
                alias=alias,
                role=row["role"],
                split=row["split"],
                content_sha256=digest(row["messages"]),
                context_sha256=digest(row),
                author=row["author"],
                model=row["teacher_model_revision"],
                reviewer="Codex",
                self_review=False,
                rereview=False,
                reviewed_at=reviewed_at,
                critique=critique["suggest_hold"].get(alias),
                versions=versions[alias],
                checks=row["validation_scores"],
                decision=mark["decision"],
                reason=mark["reason"],
                review_status="ai_reviewed" if accept else "hold",
                human_approved=False,
                training_allowed=False,
            )
        )
    return dict(schema="silver-pre-d34-v1", records=entries)


def merge(prior, added):
    """Append accepted rows and refuse shared sources, IDs or cross-split leakage."""
    keys = release.screen.sc.source_keys
    combined = {name: prior[name] + added[name] for name in release.SPLITS}
    train, val = [set().union(*(keys(r) for r in combined[n])) for n in release.SPLITS]
    check(not train & val, "Cross-split overlap")
    rows = combined["train"] + combined["val"]
    check(len({r["sample_id"] for r in rows}) == len(rows), "Repeated sample")
    return combined


def corpus(rows):
    """Load the public corpus, pinned to the digest stored in scenario rows.

    Point selections lack that field. review.inspect compares their passages one by one.
    """
    raw = CORPUS.read_bytes()
    pins = {r["corpus_sha256"] for r in rows if r["role"] == "scenario"}
    check(pins == {sha256(raw).hexdigest()}, "Changed corpus")
    return {r["chunk_id"]: r for r in map(json.loads, raw.decode("utf8").splitlines())}


def assemble(verified):
    rows = candidates()
    notes = read(BASE / "review/decisions.json")
    critique = read(BASE / "review/critique.json")
    chunks = silver_pairs.batch.d.environment()[0] if verified else corpus(rows.values())
    versions = {}
    for alias, row in rows.items():
        versions[alias], _, errors = review.inspect(row, "S", chunks)
        # Refusals and escalations carry no source by design.
        check(not errors and (versions[alias] or row["kind"] in ("outside", "dispute")), alias)
    ledger = decide(rows, notes["marks"], critique, versions, notes["reviewed_at"])
    by_id = {r["sample_id"]: r for r in rows.values()}
    review.validate(ledger, by_id, digest(ledger))
    added = release.split_rows(ledger, by_id)
    prior = {name: silver_pairs.research(name) for name in release.SPLITS}
    combined = merge(prior, added)
    every = combined["train"] + combined["val"]
    s = release.screen
    report = dict(
        evaluation_snapshot_verified=verified,
        inputs={tag: digest(read(folder / "candidates.json")) for tag, folder in INPUTS.items()},
        critique_sha256=digest(critique),
        previous={name: digest(part) for name, part in prior.items()},
        ledger_sha256=digest(ledger),
        split_sha256={name: digest(part) for name, part in combined.items()},
        reviewed=len(rows),
        outcomes=dict(Counter(f"{m['alias'][0]}/{m['decision']}" for m in ledger["records"])),
        counts={name: len(part) for name, part in combined.items()},
        actions=dict(Counter(r["expected_action"] for r in every)),
        merged=s.stats(every),
        masks=s.old.mask_check(every),
        shortfall=max(0, 1500 - len(every)),
        human_approved=0,
        training_allowed=False,
        gate_c="pilot_only",
    )
    print({k: report[k] for k in ("outcomes", "counts", "actions", "shortfall")})
    return ledger, combined, report


def preview():
    """Counts for planning while the evaluation snapshot is unreadable."""
    ledger, combined, report = assemble(False)
    rows = combined["train"] + combined["val"]
    sizes = [r["token_counts"]["total"] for r in rows]
    report |= dict(
        status="provisional",
        tokens=dict(mean=sum(sizes) / len(sizes), max=max(sizes)),
        sourced_accepted=sum(
            m["alias"][0] == "p" and m["decision"] == "accept" and bool(m["versions"])
            for m in ledger["records"]
        ),
    )
    freeze(PREVIEW, report)


def close():
    ledger, combined, report = assemble(True)
    freeze(ROOT / "ledger.json", ledger)
    for name, part in combined.items():
        freeze(ROOT / f"{name}.json", part)
    freeze(REPORT, report)


def research(split):
    """Rebuild the split from its base and the ledger before returning it."""
    check(split in release.SPLITS, "Unknown split")
    report = release.load(REPORT)
    by_id = {r["sample_id"]: r for r in candidates().values()}
    ledger = release.load(ROOT / "ledger.json")
    review.validate(ledger, by_id, report["ledger_sha256"])
    prior = {name: silver_pairs.research(name) for name in release.SPLITS}
    check({n: digest(p) for n, p in prior.items()} == report["previous"], "Changed base")
    expected = merge(prior, release.split_rows(ledger, by_id))[split]
    data = release.locked(ROOT / f"{split}.json", report["split_sha256"][split])
    check(digest(data) == digest(expected), "Unexpected merged split")
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("close", "preview"))
    globals()[cli.parse_args().step]()
