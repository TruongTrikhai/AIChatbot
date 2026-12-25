"""Close one reviewed wave and append it to the previous research snapshot.

Each snapshot gets its own directory and report. Earlier snapshots stay untouched.
Nothing here opens training.
"""

import argparse
from collections import Counter
from pathlib import Path

from src.training import silver_merge, silver_release as release, silver_review as review
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read

BASE = Path("outputs/silver/pre_d34/v3")
REVIEWERS = ("Codex", "Claude", "Gemini")


def ledger_for(rows, notes, versions):
    """One decision per candidate. The author of a sample can never review it."""
    marks = notes["marks"]
    check(notes["reviewer"] in REVIEWERS, "Unknown reviewer")
    check(marks.keys() == {r["sample_id"] for r in rows}, "Missing or unknown decision")
    entries = []
    for row in rows:
        mark = marks[row["sample_id"]]
        check(notes["reviewer"].casefold() not in row["author"].casefold(), "Author is reviewer")
        check(mark["decision"] in ("accept", "hold") and mark["reason"].strip(), "Bad decision")
        accept = mark["decision"] == "accept"
        entries.append(
            dict(
                sample_id=row["sample_id"],
                role=row["role"],
                split=row["split"],
                content_sha256=digest(row["messages"]),
                context_sha256=digest(row),
                author=row["author"],
                model=row["teacher_model_revision"],
                reviewer=notes["reviewer"],
                self_review=False,
                reviewed_at=notes["reviewed_at"],
                versions=versions[row["sample_id"]],
                checks=row["validation_scores"],
                decision=mark["decision"],
                reason=mark["reason"],
                review_status="ai_reviewed" if accept else "hold",
                human_approved=False,
                training_allowed=False,
            )
        )
    return dict(schema="silver-wave-v1", records=entries)


def previous(name):
    """The first wave extends the 516-example snapshot."""
    if name == "base":
        return {n: silver_merge.research(n) for n in release.SPLITS}
    return {n: research(name, n) for n in release.SPLITS}


def report_path(name):
    return Path(f"docs/silver_wave_{name}.json")


def close(name, screen, prior_name="base"):
    folder = BASE / screen
    summary = release.load(folder / "report.json")
    rows = release.locked(folder / "candidates.json", summary["candidates_sha256"])
    check(all(silver_merge.complete(r) for r in rows), "Unsafe candidate")
    notes = read(folder / "decisions.json")
    chunks, _, _ = silver_merge.silver_pairs.batch.d.environment()
    versions = {}
    for row in rows:
        versions[row["sample_id"]], _, errors = review.inspect(row, "S", chunks)
        check(not errors, "Unresolved check")
    ledger = ledger_for(rows, notes, versions)
    prior = previous(prior_name)
    check(
        prior_name != "base" or {n: digest(p) for n, p in prior.items()} == summary["previous"],
        "Screened against another snapshot",
    )
    by_id = {r["sample_id"]: r for r in rows}
    combined = silver_merge.merge(prior, release.split_rows(ledger, by_id))
    every = combined["train"] + combined["val"]
    s = release.screen
    out = BASE / f"release-{name}"
    freeze(out / "ledger.json", ledger)
    for n, part in combined.items():
        freeze(out / f"{n}.json", part)
    report = dict(
        name=name,
        screen=screen,
        prior=prior_name,
        previous={n: digest(p) for n, p in prior.items()},
        candidates_sha256=summary["candidates_sha256"],
        ledger_sha256=digest(ledger),
        split_sha256={n: digest(p) for n, p in combined.items()},
        reviewer=notes["reviewer"],
        outcomes=dict(
            Counter(
                f"{by_id[m['sample_id']]['expected_action']}/{m['decision']}"
                for m in ledger["records"]
            )
        ),
        counts={n: len(p) for n, p in combined.items()},
        actions={n: dict(Counter(r["expected_action"] for r in p)) for n, p in combined.items()},
        merged=s.stats(every),
        masks=s.old.mask_check(every),
        shortfall=max(0, 1500 - len(every)),
        human_approved=0,
        training_allowed=False,
        gate_c="pilot_only",
    )
    freeze(report_path(name), report)
    print({k: report[k] for k in ("outcomes", "counts", "actions", "shortfall")})


def research(name, split):
    """Rebuild a split from its base and ledger before returning it."""
    check(split in release.SPLITS, "Unknown split")
    report = release.load(report_path(name))
    rows = release.locked(BASE / report["screen"] / "candidates.json", report["candidates_sha256"])
    by_id = {r["sample_id"]: r for r in rows}
    out = BASE / f"release-{name}"
    ledger = release.locked(out / "ledger.json", report["ledger_sha256"])
    check(
        all(
            m["context_sha256"] == digest(by_id[m["sample_id"]])
            and m["reviewer"].casefold() not in m["author"].casefold()
            for m in ledger["records"]
        ),
        "Stale decision",
    )
    prior = previous(report["prior"])
    check({n: digest(p) for n, p in prior.items()} == report["previous"], "Changed base")
    expected = silver_merge.merge(prior, release.split_rows(ledger, by_id))[split]
    data = release.locked(out / f"{split}.json", report["split_sha256"][split])
    check(digest(data) == digest(expected), "Unexpected merged split")
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("name")
    cli.add_argument("screen")
    cli.add_argument("--prior", default="base")
    args = cli.parse_args()
    close(args.name, args.screen, args.prior)
