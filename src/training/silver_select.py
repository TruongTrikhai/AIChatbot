"""Pre-D34. Reselect earlier drafts without letting the lookup control take SFT slots.

Every threshold stays the same. The control still guards the validation side.
Accepted samples are fixed. Earlier AI holds are never reopened here.
"""

from collections import Counter, defaultdict
from pathlib import Path

from src.training import silver_pairs, silver_release as release, silver_screen as s
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read
from src.utils.split_audit import key

ROOT = Path("outputs/silver/pre_d34/v2/selection_v2")
OLD = s.ROOT / "0-1-2-3-4-5-6-7-cases"


def answer(row):
    return key(row["messages"][-1]["content"].split("\n", 1)[1])


def parts_of(rows):
    """Recover the original batch boundaries so cached embeddings are reused."""
    sizes = [sum(r["role"] == "lookup_control" for r in rows)]
    sizes += [len(read(s.batch.ROOT / str(i) / "records.json")) for i in range(8)]
    sizes.append(len(rows) - sum(sizes))
    out = []
    start = 0
    for n in sizes:
        out.append(rows[start : start + n])
        start += n
    check(all(r["role"] == "case_quote" for r in out[-1]), "Unexpected batch order")
    return out


def reselect(rows, external, links, accepted, held, extra_answers=frozenset()):
    """Return new candidate indices plus one recorded reason for each other draft."""
    linked = defaultdict(set)
    for i, j in links:
        linked[i].add(j)
        linked[j].add(i)
    is_control = [r["role"] == "lookup_control" for r in rows]
    fixed = {i for i, r in enumerate(rows) if r["sample_id"] in accepted}
    check(len(fixed) == len(accepted) and not any(is_control[i] for i in fixed), "Missing base")
    keys = {
        side: set().union(
            *(
                s.sc.source_keys(r)
                for i, r in enumerate(rows)
                if r["split"] == side and (i in fixed or side == "val")
            )
        )
        for side in ("train", "val")
    }
    answers = {answer(rows[i]) for i in fixed} | set(extra_answers)
    reason = {}
    pool = []
    for i, r in enumerate(rows):
        if is_control[i] or i in fixed:
            continue
        other = "val" if r["split"] == "train" else "train"
        broken = [k for k, v in r["validation_scores"].items() if v is False]
        if r["sample_id"] in held:
            reason[i] = "ai_hold"
        elif set(broken) - {"duplicate_screen"}:
            reason[i] = "failed_checks"
        elif external.get(i):
            reason[i] = "protected_similarity"
        elif s.sc.source_keys(r) & keys[other]:
            reason[i] = "other_split_source"
        elif any(
            rows[j]["split"] != r["split"] and (r["split"] == "train" or is_control[j])
            for j in linked[i]
        ):
            # Train yields to every validation draft, including the rejected ones.
            reason[i] = "other_split_similarity"
        elif linked[i] & fixed:
            reason[i] = "similar_to_accepted"
        elif answer(r) in answers:
            reason[i] = "accepted_answer"
        else:
            pool.append(i)
    keep = []
    # Fewest rivals first, then a stable ID. Scenario questions rank before extraction.
    alive = set(pool)
    order = sorted(
        pool,
        key=lambda i: (
            rows[i]["role"] != "scenario",
            len(linked[i] & alive),
            rows[i]["sample_id"],
        ),
    )
    for i in order:
        r = rows[i]
        other = "val" if r["split"] == "train" else "train"
        if linked[i] & set(keep):
            reason[i] = "similar_to_new"
        elif answer(r) in answers:
            reason[i] = "repeated_new_answer"
        elif s.sc.source_keys(r) & keys[other]:
            reason[i] = "other_split_source"
        else:
            keep.append(i)
            answers.add(answer(r))
            keys[r["split"]] |= s.sc.source_keys(r)
    return keep, reason


def main():
    rows = read(OLD / "rows.json")
    check(digest(rows) == read(OLD / "report.json")["rows_sha256"], "Changed drafts")
    base = [r for name in release.SPLITS for r in silver_pairs.research(name)]
    ids = {r["sample_id"] for r in rows}
    accepted = {r["sample_id"] for r in base} & ids
    held = {r["sample_id"] for r in read(OLD / "candidates.json")} - accepted
    hits, links = s.similarity(parts_of(rows))
    # Two accepted pair questions were screened in another run.
    extra = [r for r in base if r["sample_id"] not in ids]
    prompts = [s.old.question(r) for r in rows]
    known = {v for r in extra for v in s.sc.source_keys(r)}
    keep, reason = reselect(rows, hits, links, accepted, held, {answer(r) for r in extra})
    texts = [prompts[i] for i in keep]
    late, _ = s.prev.leakage(
        [dict(query_text=q) for q in texts],
        texts + [s.old.question(r) for r in extra],
        s.vectors(texts + [s.old.question(r) for r in extra]),
    )
    for n, i in enumerate(list(keep)):
        if late.get(n) or s.sc.source_keys(rows[i]) & known:
            reason[i] = "accepted_pair"
    keep = [i for i in keep if i not in reason]
    twins = defaultdict(list)
    for r in rows:
        twins[answer(r)].append(r)
    pairs = []
    for i, r in enumerate(rows):
        if r["role"] == "case_quote" and "repeated_answer" in r["duplicate_flags"]:
            pairs.append(
                dict(
                    sample_id=r["sample_id"],
                    controls=[
                        dict(sample_id=x["sample_id"], quarantined=bool(x["failures"]))
                        for x in twins[answer(r)]
                        if x["role"] == "lookup_control"
                    ],
                    outcome="candidate" if i in keep else reason[i],
                )
            )
    chosen = [rows[i] for i in keep]
    freeze(ROOT / "candidates.json", chosen)
    freeze(ROOT / "reasons.json", {rows[i]["sample_id"]: v for i, v in sorted(reason.items())})
    freeze(ROOT / "pairs.json", pairs)
    report = dict(
        base=len(base),
        candidates=len(chosen),
        by_kind=dict(Counter(f"{r['role']}/{r['kind']}/{r['split']}" for r in chosen)),
        reasons=dict(Counter(reason.values())),
        twin_pairs=len(pairs),
        twin_outcomes=dict(Counter(p["outcome"] for p in pairs)),
        candidates_sha256=digest(chosen),
        thresholds_changed=False,
        training_allowed=False,
    )
    freeze(ROOT / "report.json", report)
    print(report)


if __name__ == "__main__":
    main()
