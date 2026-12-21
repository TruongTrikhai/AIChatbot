"""Generate, review and evaluate E0 and Oracle on the frozen Dev set locally."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime
import json
from pathlib import Path
import time

from src.rag.vector_store import VectorStore
from src.training import dev_generate, evaluator
from src.training.eval_data import load_dev

ROOT = Path("outputs/day19")
ARMS = ("E0", "Oracle")


def requests(rows, chunks):
    """Inject a complete valid evidence set plus its supporting passages, in source order."""
    versions = defaultdict(list)
    for chunk in chunks:
        versions[chunk["version_id"]].append(chunk)
    samples = []
    for arm in ARMS:
        for row in rows:
            if row["split"] != "dev" or row["conversation_turns"]:
                raise ValueError("Expected single-turn Dev questions")
            context = []
            if arm == "Oracle" and row["required_evidence_sets"]:
                required = min(row["required_evidence_sets"], key=lambda s: (len(s), sorted(s)))
                ids = sorted(set(required) | set(row["supporting_version_ids"]))
                for vid in ids:
                    parts = sorted(versions[vid], key=lambda c: c["start"])
                    if not parts:
                        raise ValueError("Unknown version")
                    first = parts[0]
                    if any(x["end"] != y["start"] for x, y in zip(parts, parts[1:])):
                        raise ValueError("Non-contiguous version text")
                    context.append(
                        dict(
                            van_ban=first["doc_number"],
                            vi_tri=first["hierarchy_path"],
                            tu_ngay=first["valid_from"],
                            den_truoc=first["valid_to"],
                            trich_dan="".join(x["verbatim_text"] for x in parts),
                        )
                    )
            samples.append(
                dict(ngay_hoi=row["query_date"], cau_hoi=row["query_text"], can_cu=context)
            )
    return samples


def payload():
    rows = load_dev()
    with VectorStore() as store:
        return rows, requests(rows, store.chunks.values())


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False), "utf8"
    )


def bm25_diagnostic():
    """Lexical Dev control with gold date. No router, rewriter, inference or model selection."""
    rows = load_dev()
    predictions = {}
    times = []
    with VectorStore() as store:
        for row in rows:
            if not row["required_evidence_sets"]:
                continue
            when = date.fromisoformat(row["applicable_date"])
            t = time.perf_counter()
            hits = store.search(row["query_text"], when, "E1", limit=10)
            times.append(time.perf_counter() - t)
            predictions[row["sample_id"]] = [hit.chunk["version_id"] for hit in hits]
        tokenizer = store.config.bm25_tokenizer
    write(
        ROOT / "bm25.json",
        dict(
            rankings=predictions,
            times=times,
            input_sha256=dev_generate.fingerprint(rows),
            tokenizer=tokenizer,
        ),
    )
    return evaluator.retrieval(rows, predictions)


def read_predictions(rows, records, root):
    folder = root / "local"
    meta = json.loads((folder / "run.json").read_bytes())
    if meta != dict(
        protocol=dev_generate.protocol(), payload_sha256=dev_generate.fingerprint(records)
    ):
        raise ValueError("Generation inputs changed")
    results = {}
    for i, record in enumerate(records):
        path = folder / f"{i:03}.json"
        if not path.is_file():
            continue
        pred = json.loads(path.read_bytes())
        row = rows[i % len(rows)]
        if pred["index"] != i or pred["input_sha256"] != dev_generate.fingerprint(record):
            raise ValueError("Prediction does not match request")
        token = dev_generate.fingerprint([row, record, pred["text"], pred["truncated"]])[:20]
        results[i] = dict(pred, review_key=token, sample_id=row["sample_id"])
    return results


def load_reviews(folder):
    path = folder / "grades.jsonl"
    reviews = {}
    if path.is_file():
        for line in path.read_bytes().splitlines():
            row = json.loads(line)
            if row["review_key"] in reviews:
                raise ValueError("Duplicate grade")
            reviews[row["review_key"]] = row
    return reviews


def pending(limit=12):
    """Display private entries locally in an order that omits arm names and IDs."""
    rows, records = payload()
    results = read_predictions(rows, records, ROOT)
    seen = set(load_reviews(ROOT))
    queue = []
    for i, p in sorted(results.items(), key=lambda x: x[1]["review_key"]):
        if p["review_key"] in seen:
            continue
        seen.add(p["review_key"])
        r = rows[i % len(rows)]
        queue.append(
            dict(
                review_key=p["review_key"],
                question=r["query_text"],
                target=r["expected_action"],
                reference=r["reference_answer"],
                output=p["text"],
                truncated=p["truncated"],
            )
        )
    print("predictions", len(results), "pending", len(queue))
    return queue[:limit]


def grade(record, mark, reviewer="codex_ai"):
    """One local, content-based review per unique (input, output, rubric) pair."""
    if not reviewer.strip() or mark not in {"A", "C", "W", "P", "H", "N", "Q", "E"}:
        raise ValueError("Unknown review mark")
    return dict(
        review_key=record["review_key"],
        reviewer=reviewer,
        mark=mark,
        delivered=mark in {"A", "W", "P", "H"},
        correct=mark in {"A", "C"},
    )


def save_marks(folder, marks, reviewer):
    """Commit only the displayed keys. New predictions cannot reorder a pending batch."""
    queue = json.loads((folder / "review_queue.json").read_bytes())
    if not marks or len(queue) != len(marks):
        raise ValueError("Expected one mark per pending output")
    grades = [grade(row, mark, reviewer) for row, mark in zip(queue, marks, strict=True)]
    keys = {g["review_key"] for g in grades}
    if len(keys) != len(queue) or keys.intersection(load_reviews(folder)):
        raise ValueError("Duplicate review")
    with (folder / "grades.jsonl").open("a", encoding="utf8") as f:
        f.writelines(json.dumps(g) + "\n" for g in grades)


def report():
    rows, records = payload()
    results = read_predictions(rows, records, ROOT)
    if set(results) != set(range(len(records))):
        raise ValueError("Incomplete run")
    reviews = load_reviews(ROOT)
    if set(reviews) != {v["review_key"] for v in results.values()}:
        raise ValueError("Incomplete or stale review")
    lexical = json.loads((ROOT / "bm25.json").read_bytes())
    if lexical["input_sha256"] != dev_generate.fingerprint(rows):
        raise ValueError("Lexical snapshot changed")
    rankings = lexical["rankings"]
    by_arm = {}
    stats = dict(
        bm25=dict(
            **evaluator.retrieval(rows, rankings),
            **evaluator.latency(lexical["times"]),
            tokenizer=lexical["tokenizer"],
        )
    )
    if len(lexical["times"]) != stats["bm25"]["n"]:
        raise ValueError("Missing BM25 timings")
    stats["bm25_by_cardinality"] = {}
    for size in ("single", "multi"):
        subset = [r for r in rows if r["evidence_cardinality"] == size]
        stats["bm25_by_cardinality"][size] = evaluator.retrieval(
            subset, {r["sample_id"]: rankings[r["sample_id"]] for r in subset}
        )
    for n, name in enumerate(ARMS):
        predictions = [results[i + n * len(rows)] for i in range(len(rows))]
        grades = [dict(reviews[x["review_key"]], sample_id=x["sample_id"]) for x in predictions]
        if any(
            grade(g, g["mark"], g["reviewer"]) != {k: v for k, v in g.items() if k != "sample_id"}
            for g in grades
        ):
            raise ValueError("Invalid review")
        outcomes = evaluator.assess(rows, predictions, grades)
        by_arm[name] = outcomes
        metrics = evaluator.summarize(outcomes)
        metrics.update(
            prompt_tokens=sum(x["prompt_tokens"] for x in predictions),
            output_tokens=sum(x["output_tokens"] for x in predictions),
            marks=dict(Counter(g["mark"] for g in grades)),
        )
        slices = {}
        for field in (
            "expected_action",
            "topic",
            "difficulty",
            "temporal_regime",
            "evidence_cardinality",
        ):
            parts = defaultdict(list)
            for r, outcome in zip(rows, outcomes, strict=True):
                parts[r[field]].append(outcome)
            slices[field] = {
                k: dict(n=len(v), successes=sum(o.success for o in v)) for k, v in parts.items()
            }
        metrics["slices"] = slices
        stats[name] = metrics
        write(
            ROOT / f"{name}_scored.json",
            [
                dict(**p, grade=g["mark"], action=o.predicted, success=o.success)
                for p, g, o in zip(predictions, grades, outcomes, strict=True)
            ],
        )
    a, b = by_arm.values()
    stats["paired"] = evaluator.paired_bootstrap(a, b)
    stats["reviewers"] = dict(Counter(g["reviewer"] for g in reviews.values()))
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        if r["required_evidence_sets"]:
            groups["evidence"].append(i)
            score = evaluator.at_k(r, rankings[r["sample_id"]], 10)
            groups["bm25_complete" if score["all_required"] else "bm25_incomplete"].append(i)
            if not score["all_required"]:
                groups["bm25_partial" if score["hit"] else "bm25_miss"].append(i)
        else:
            groups["no_evidence"].append(i)
    stats["diagnostics"] = {}
    for key, indices in groups.items():
        left = [a[i] for i in indices]
        right = [b[i] for i in indices]
        stats["diagnostics"][key] = dict(
            n=len(indices),
            e0=sum(x.success for x in left),
            oracle=sum(x.success for x in right),
            e0_correct_content=sum(x.correct and not x.truncated for x in left),
            oracle_correct_content=sum(y.correct and not y.truncated for y in right),
            e0_delivered=sum(x.delivered for x in left),
            oracle_delivered=sum(y.delivered for y in right),
            gains=sum(y.success and not x.success for x, y in zip(left, right, strict=True)),
            losses=sum(x.success and not y.success for x, y in zip(left, right, strict=True)),
            paired=evaluator.paired_bootstrap(left, right)["overall_success"],
        )
    if "no_evidence" in groups:
        stats["diagnostics"]["no_evidence"]["identical_outputs"] = sum(
            results[i]["review_key"] == results[i + len(rows)]["review_key"]
            for i in groups["no_evidence"]
        )
    starts = [datetime.fromisoformat(p["start"]) for p in results.values()]
    ends = [datetime.fromisoformat(p["end"]) for p in results.values()]
    seconds = (max(ends) - min(starts)).total_seconds()
    stats["runtime"] = dict(
        start=min(starts).isoformat(),
        end=max(ends).isoformat(),
        wall_s=seconds,
        max_prompt_tokens=max(p["prompt_tokens"] for p in results.values()),
        output_tokens_per_second=sum(p["output_tokens"] for p in results.values()) / seconds,
        requests_per_second=len(results) / seconds,
        unique_reviews=len(reviews),
    )
    write(ROOT / "metrics.json", stats)
    return stats


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--generate", action="store_true")
    modes.add_argument("--bm25", action="store_true")
    modes.add_argument("--report", action="store_true")
    modes.add_argument("--review", action="store_true", help="Display next private review batch")
    modes.add_argument("--mark", help="Save one code per displayed output, in order")
    cli.add_argument("--reviewer", default="local_reviewer")
    args = cli.parse_args()
    if args.generate:
        dev_generate.generate(payload()[1], ROOT / "local")
    elif args.bm25:
        print(bm25_diagnostic())
    elif args.review:
        queue = pending()
        write(ROOT / "review_queue.json", [{"review_key": r["review_key"]} for r in queue])
        print(json.dumps(queue, ensure_ascii=False, indent=2))
    elif args.mark is not None:
        save_marks(ROOT, args.mark, args.reviewer)
    else:
        print(json.dumps(report(), indent=2))
