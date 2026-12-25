"""Replay all checks on the union of selected scenario batches and the point control."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from src.training import (
    silver_points as points,
    silver_batch as batch,
    silver_repairs as repairs,
    silver_cases,
)
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import read, freeze, digest
from src.utils.split_audit import key

ROOT = Path("outputs/silver/screen")
d, prev, sc, old = batch.d, batch.prev, batch.sc, batch.old


def assemble(index, block, chunks, calc):
    folder = batch.ROOT / str(index)
    p = batch.prepare(block, batch.questions(folder, block, False), chunks)
    freeze(folder / "pilot.json", p)
    return assess(folder, p, chunks, calc, generated_on="2026-12-24")


def assess(folder, p, chunks, calc, generated_on):
    outputs = batch.generate(folder, p, False)
    cases = []
    excluded = {}
    for item in p["cases"]:
        uid = item["id"]
        out = outputs[uid]
        answer = out["response"]
        if not answer or out["issues"]:
            excluded[uid] = out["issues"] or ["empty_response"]
            continue
        if answer["action"] != d.ACTIONS[item["kind"]] or (
            answer["sources"] and answer["sources"] != item["target"]
        ):
            excluded[uid] = ["intent_or_source"]
            continue
        if batch.t.context(item["prompt"])[1] != d.DAY:
            excluded[uid] = ["date_override"]
            continue
        sources = dict(zip("AB", item["sources"], strict=True))
        claims = [(sources[k], out["claims"][k].strip()) for k in answer["sources"]]
        cases.append(
            dict(
                context=item["sources"],
                query_text=item["question"],
                text=answer["text"],
                kind=item["kind"],
                applicable_date=d.DAY.isoformat(),
                topic=item["topic"],
                split=item["split"],
                group="+".join(item["groups"]),
                claims=claims,
            )
        )
    freeze(folder / "excluded.json", excluded)
    cfg = prev.config("guarded_teacher")
    cfg.update(
        prompt_version="v22",
        generated_on=generated_on,
        author="Gemini",
        teacher_model_revision=batch.t.MODELS["write"],
    )
    cfg["generation_config"].update(
        input_sha256=digest(p),
        outputs_sha256=digest(outputs),
        teacher_sha256=read(batch.confirm.REPORT)["lock_sha256"],
        route=batch.t.MODELS["route"],
    )
    flags = [
        dict(
            scenario_group_id=c["group"],
            paraphrase_family_id=c["group"],
            direct_flags=[],
            duplicate_flags=[],
        )
        for c in cases
    ]
    scores, _ = repairs.nli(cases, chunks, folder)
    rows = d.records(cases, chunks, calc, scores, flags, cfg, prev.counter())
    for c, r in zip(cases, rows, strict=True):
        r.update(
            role="scenario",
            split=c["split"],
            review_status="pending_ai",
            human_approved=False,
            required_evidence_sets=[r["cited_version_ids"]] if c["claims"] else [],
            acceptable_alternative_evidence_sets=[],
        )
        if c["claims"]:
            tests = [
                dict(
                    input_sha256=digest(pair),
                    verdict=d.classify_scores(scores[pair], prev.thresholds()),
                )
                for pair in sc.ablations(c, chunks)
            ]
            r["ablations"] = tests
            r["validation_scores"].update(
                numbers=all(
                    sc.numeric_support(v, chunks[k]["verbatim_text"]) for k, v in c["claims"]
                ),
                answer_hidden=all(key(v) not in key(c["query_text"]) for _, v in c["claims"]),
                source_removed=bool(tests) and all(t["verdict"] != "supported" for t in tests),
            )
    check(len(rows) + len(excluded) == len(p["cases"]), "Missing drafts")
    freeze(folder / "records.json", rows)
    return rows, excluded


def vectors(texts):
    import numpy as np

    results = []
    for i in range(0, len(texts), 500):
        part = texts[i : i + 500]
        raw, _ = old.cached(ROOT, "bge", part, day="D32")
        results.append(d.mining.valid_vectors(raw, len(part)))
    return np.vstack(results)


def controls():
    prompts = prev.controls()
    for folder in ("transfer", "confirm"):
        pilot = (
            read(batch.confirm.ROOT / "lock.json")["pilot"]
            if folder == "confirm"
            else batch.t.prepare(batch.t.TRANSFER)
        )
        prompts.extend(c["question"] for c in pilot["cases"])
    prompts.extend(r["query_text"] for r in old.load_dev())
    prompts.extend(old.question(r) for subset in old.legacy() for r in subset)
    for name in ("validation_all", "train_review", "train_held", "balanced"):
        prompts.extend(old.question(r) for r in read(old.ROOT / f"{name}.json")["rows"])
    return list(dict.fromkeys(prompts))


def similarity(parts):
    import numpy as np

    external = controls()
    comparisons = [vectors(external)]
    prompts = []
    for rows in parts:
        texts = [old.question(r) for r in rows]
        prompts.extend(texts)
        comparisons.append(vectors(texts))
    # Repeated questions are all rejected, including across batches.
    indices = defaultdict(list)
    for i, q in enumerate(prompts):
        indices[key(q)].append(i)
    chosen = [ids[0] for ids in indices.values()]
    unique = [prompts[i] for i in chosen]
    stack = np.vstack([np.vstack(comparisons[1:])[chosen], comparisons[0]])
    hits, links = prev.leakage([dict(query_text=q) for q in unique], unique + external, stack)
    flags = defaultdict(set, {chosen[i]: set(v) for i, v in hits.items()})
    for ids in indices.values():
        if len(ids) > 1:
            for i in ids:
                flags[i].add("exact_duplicate")
    return flags, [(chosen[i], chosen[j]) for i, j in links]


def select(rows, hits, links):
    blocked = set()
    valkeys = set().union(*(sc.source_keys(r) for r in rows if r["split"] == "val"))
    for i, r in enumerate(rows):
        if r["split"] == "train" and sc.source_keys(r) & valkeys:
            hits[i].add("validation_overlap")
        if hits.get(i) or any(v is False for v in r["validation_scores"].values()):
            blocked.add(i)
    for i, j in links:
        if rows[i]["split"] != rows[j]["split"]:
            idx = i if rows[i]["split"] == "train" else j
            blocked.add(idx)
            hits[idx].add("validation_similarity")
    used = set()
    for i in sorted(
        set(range(len(rows))) - blocked,
        key=lambda i: (
            rows[i]["role"] != "scenario",
            rows[i]["kind"] != "both",
            rows[i]["sample_id"],
        ),
    ):
        answer = key(rows[i]["messages"][-1]["content"].split("\n", 1)[1])
        if answer in used:
            blocked.add(i)
            hits[i].add("repeated_answer")
        used.add(answer)
    before = blocked.copy()
    prev.suppress(blocked, links, rows)
    check(all(i in blocked or j in blocked for i, j in links), "Unresolved duplicate")
    for i, r in enumerate(rows):
        if i in blocked - before:
            hits[i].add("similar_draft")
        r["duplicate_flags"] = sorted(hits.get(i, ()))
        r["validation_scores"]["duplicate_screen"] = not r["duplicate_flags"]
        r["failures"] = sorted(k for k, v in r["validation_scores"].items() if v is False)
        check(bool(r["failures"]) == (i in blocked), "Missing quarantine reason")
        r["review_status"] = "hold" if r["failures"] else "pending_ai"
        r["disposition"] = "quarantine" if r["failures"] else "await_review"
    keep = [r for r in rows if not r["failures"]]
    for p in ("train", "val"):
        keys = set().union(*(sc.source_keys(r) for r in keep if r["split"] == p))
        if p == "train":
            train = keys
        else:
            check(not train & keys, "Split leakage")
    return keep


def stats(rows):
    kept = [r for r in rows if not r["failures"]]
    return dict(
        screened=len(rows),
        passed=len(kept),
        by_split=dict(Counter(r["split"] for r in kept)),
        by_action=dict(Counter(r["expected_action"] for r in kept)),
        by_sources=dict(Counter(str(len(r["cited_version_ids"])) for r in kept)),
        by_difficulty=dict(Counter(r["difficulty"] for r in kept)),
        by_date=dict(Counter(r["applicable_date"] for r in kept)),
        topics=len({r["topic"] for r in kept}),
        cross_document_answers=sum(
            len({v.split("_")[0] for v in r["cited_version_ids"]}) > 1 for r in kept
        ),
        failures=dict(Counter(k for r in rows for k in r["failures"])),
        checks={
            k: dict(applicable=len(v), passed=sum(v))
            for k in sorted({k for r in rows for k in r["validation_scores"]})
            if (
                v := [
                    r["validation_scores"][k]
                    for r in rows
                    if r["validation_scores"].get(k) is not None
                ]
            )
        },
    )


def run(indices, include_cases=False):
    check(
        len(set(indices)) == len(indices) and all(0 <= i <= 7 for i in indices), "Invalid batch IDs"
    )
    plan = batch.design()
    freeze(batch.ROOT / "design.json", plan)
    chunks, _, calc = d.environment()
    calc.gate.graph.urls = sc.portals(chunks.values())
    parts = [read(points.ROOT / "raw.json")]
    # Rebuild each quote against the trusted corpus and the pinned design.
    regenerated = points.design(batch.available())
    check(
        [d.chat(c, chunks)[1:] for c in regenerated] == [r["messages"][1:] for r in parts[0]],
        "Changed point inputs",
    )
    excluded = {}
    for i in indices:
        rows, bad = assemble(i, (plan["blocks"] + [plan["remaining"]])[i], chunks, calc)
        parts.append(rows)
        excluded[str(i)] = bad
    if include_cases:
        parts.append(silver_cases.build(chunks, calc))
    hits, links = similarity(parts)
    rows = sum(parts, [])
    masks = points.masks(rows)
    keep = select(rows, hits, links)
    folder = ROOT / (
        ("-".join(map(str, indices)) or "control") + ("-cases" if include_cases else "")
    )
    freeze(folder / "rows.json", rows)
    freeze(folder / "candidates.json", keep)
    report = dict(
        design_sha256=digest(plan),
        indices=indices,
        early_rejections={i: len(v) for i, v in excluded.items()},
        scenarios=stats(sum(parts[1:], [])),
        control=stats(parts[0]),
        masks=masks,
        similarity_links=len(links),
        rows_sha256=digest(rows),
        candidates_sha256=digest(keep),
        cross_alerts_after_screen=0,
        human_approved=0,
        training_allowed=False,
    )
    if include_cases:
        report.update(
            case_quote=stats(parts[-1]),
            guarded=stats(sum(parts[1:-1], [])),
            skipped=len(read(silver_cases.ROOT / "skipped.json")),
            case_design_sha256=digest(read(silver_cases.ROOT / "design.json")),
        )
    freeze(folder / "report.json", report)
    print(folder, len(rows), len(keep), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("indices", nargs="*", type=int)
    cli.add_argument("--cases", action="store_true")
    args = cli.parse_args()
    run(args.indices, args.cases)
