"""D23 retrieval-only experiments. Private requests/candidates stay under outputs/day23."""

import argparse
from collections import Counter
from datetime import date, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter

import numpy as np

from src.ingestion.corpus import TOKENIZERS
from src.ingestion.publish_corpus import DIGEST
from src.rag import bm25, dense, reranker
from src.rag.query_rewriter import rewrite
from src.rag.vector_store import Hit, VectorStore, rank
from src.training import evaluator
from src.training.retrieval_controls import (
    LexicalControl,
    pack,
    paired,
    segment,
    totals,
    score_shares,
    span,
    undated_lexical,
)
from src.rag.expansion import Expander
from src.training.eval_data import load_dev, checked_manifest
from src.utils.check_e6a import encode
from src.utils.check_reranker import validate
from src.utils.compute_logger import check_planned_run, ComputeRunRecord, append_run

ROOT = Path("outputs/day23")
DEPTHS = (10, 20, 40)
RRF = (10, 20, 40, 60, 100)
POOLS = (10, 15, 25)
MAX_DEPTH = max(DEPTHS)
BUDGET = 2400
SEED = 20261217


def save(name, payload):
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / name).write_text(
        json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2), "utf8"
    )


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def cases():
    rows = load_dev()
    samples = [r for r in rows if r["required_evidence_sets"]]
    if len(samples) != 93 or any(r["conversation_turns"] or r["event_end"] for r in samples):
        raise ValueError("Unexpected v1 Dev protocol")
    return samples


def day(row):
    return date.fromisoformat(row["applicable_date"])


def forms(row):
    pair = rewrite(row["query_text"])
    return list(dict.fromkeys([pair.original_query, pair.rewritten_query]))


def active(chunk, when):
    start, end = span(chunk)
    return start <= when.toordinal() < end


def log_gpu(name, model, metrics):
    start, end = map(datetime.fromisoformat, (metrics["start"], metrics["end"]))
    secs = (end - start).total_seconds()
    rid = start.strftime("%Y%m%dT%H%M%SZ-") + name
    save(rid + ".json", metrics)
    append_run(
        ComputeRunRecord(
            rid,
            "D23",
            "local_gpu",
            model,
            "RTX3050-Laptop",
            metrics["start"],
            metrics["end"],
            round(secs / 3600, 6),
            metrics["tokens"],
            0,
            round(metrics["tokens"] / secs, 3),
            metrics["peak_mib"],
            0,
            0,
            0,
            (ROOT / (rid + ".json")).as_posix(),
            name,
        )
    )


def vectors(rows):
    queries = sorted({q for r in rows for q in forms(r)})
    path = ROOT / "queries.npz"
    key = digest([queries, TOKENIZERS["bge"]])
    if not path.exists():
        result, metrics = encode(queries)
        log_gpu("dev-bge", "@".join(TOKENIZERS["bge"][:2]), metrics)
        np.savez(path, vectors=np.array([result[q] for q in queries], dtype=np.float32), key=key)
        save("encoder.json", metrics)
    with np.load(path, allow_pickle=False) as data:
        matrix = data["vectors"]
        if (
            str(data["key"]) != key
            or matrix.shape != (len(queries), dense.DIM)
            or not np.allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-5)
        ):
            raise ValueError("Stale or invalid query vectors")
        return dict(zip(queries, matrix, strict=True))


def prepare(rows, store):
    """Run the actual pinned SQLite analyzers and exact cosine on all eligible vectors."""
    vec = vectors(rows)
    chunks = list(store.chunks.values())
    _, matrix, _ = dense.load(chunks, dense.WORK / "local")
    spans = np.array([span(c) for c in chunks])
    results = {}
    times = {}
    for variant in (*bm25.VARIANTS, "dense"):
        path = ROOT / (variant + ".json")
        key = digest(
            [
                DIGEST,
                variant,
                MAX_DEPTH,
                [(r["sample_id"], forms(r), r["applicable_date"]) for r in rows],
                spans.tolist(),
                bm25.configuration(variant, DIGEST) if variant != "dense" else TOKENIZERS["bge"],
            ]
        )
        if not path.exists():
            rankings = {}
            latencies = []
            for r in rows:
                start = perf_counter()
                when = day(r)
                lists = []
                for q in forms(r):
                    if variant == "dense":
                        eligible = (spans[:, 0] <= when.toordinal()) & (
                            when.toordinal() < spans[:, 1]
                        )
                        scores = matrix @ vec[q]
                        order = np.argsort(-np.where(eligible, scores, -np.inf), kind="stable")[
                            :MAX_DEPTH
                        ]
                        if not eligible[order].all():
                            raise ValueError("Too few eligible vectors")
                        hits = [
                            (chunks[i]["chunk_id"], chunks[i]["version_id"], float(scores[i]))
                            for i in order
                        ]
                    else:
                        hits = bm25.search(q, when, variant, MAX_DEPTH)
                    if any(not active(store.chunks[cid], when) for cid, _, _ in hits):
                        raise ValueError("Inactive candidate")
                    lists.append(hits)
                rankings[r["sample_id"]] = lists
                latencies.append(perf_counter() - start)
            save(path.name, dict(key=key, rankings=rankings, times=latencies))
        data = json.loads(path.read_bytes())
        if data["key"] != key:
            raise ValueError("Candidate inputs changed")
        results[variant] = data["rankings"]
        times[variant] = evaluator.latency(data["times"])
        print(variant, times[variant], flush=True)
    return results, times


def combine(lists, depth, k=None):
    votes = {str(i): ls[:depth] for i, ls in enumerate(lists)}
    return [x[0] for x in rank(votes, hybrid=k is not None, k=k or 60)]


def evaluate(rows, rankings, chunks):
    ids = {sid: [chunks[c]["version_id"] for c in cs] for sid, cs in rankings.items()}
    scores = evaluator.retrieval(rows, ids)
    # These rows are already filtered. Report exclusions once in the protocol.
    scores.pop("excluded")
    return scores


def preference(m):
    return m["all_required@10"], m["evidence_recall@5"], m["mrr@5"]


def select(rows, results, chunks):
    singles = {
        v: {sid: combine(lists, 10)[:10] for sid, lists in ranks.items()}
        for v, ranks in results.items()
    }
    metrics = {v: evaluate(rows, r, chunks) for v, r in singles.items()}
    best = max(bm25.VARIANTS, key=lambda v: preference(metrics[v]))
    grid = []
    winner = None
    for depth in DEPTHS:
        for k in RRF:
            merged = {
                sid: combine(lists + results["dense"][sid], depth, k)[: max(POOLS)]
                for sid, lists in results[best].items()
            }
            metric = evaluate(rows, merged, chunks)
            grid.append(dict(depth=depth, k=k, metrics=metric))
            if winner is None or preference(metric) > preference(winner["metrics"]):
                winner = grid[-1]
                rankings = merged
    return best, winner, rankings, singles, metrics, grid


def rerank(rows, rankings, chunks):
    pairs = [
        (r["query_text"], chunks[cid]["embedding_text"])
        for r in rows
        for cid in rankings[r["sample_id"]]
    ]
    path = ROOT / "rerank.json"
    if not path.exists():
        check_planned_run("local_gpu", 0)
        env = {**os.environ, "HF_HUB_OFFLINE": "1"}
        env.pop("PYTHONPATH", None)
        proc = subprocess.run(
            ["outputs/day12/cuda/Scripts/python.exe", "-m", "src.rag.reranker"],
            input=json.dumps(pairs).encode(),
            stdout=subprocess.PIPE,
            check=True,
            timeout=1200,
            env=env,
        )
        report = json.loads(proc.stdout)
        validate(report, pairs)
        log_gpu(
            "dev-rerank",
            reranker.MODEL + "@" + reranker.REVISION,
            {k: v for k, v in report.items() if k != "logits"},
        )
        save(path.name, report)
    report = json.loads(path.read_bytes())
    logits = iter(validate(report, pairs))
    scores = {r["sample_id"]: {cid: next(logits) for cid in rankings[r["sample_id"]]} for r in rows}
    sweep = {}
    candidates = {}
    for n in POOLS:
        if n > min(map(len, rankings.values())):
            continue
        reranked = {
            sid: sorted(ids[:n], key=lambda c: -scores[sid][c]) for sid, ids in rankings.items()
        }
        sweep[n] = evaluate(rows, reranked, chunks)
        candidates[n] = reranked
    pool = max(sweep, key=lambda n: preference(sweep[n]))
    return (
        pool,
        candidates[pool],
        sweep,
        dict(pairs=len(pairs), elapsed=report["elapsed"], peak_mib=report["peak_mib"]),
    )


def multi(row):
    return min(map(len, evaluator._sets(row))) > 1


def averages(values):
    return {k: sum(v[k] for v in values) / len(values) for k in values[0]}


def chunk_control(rows, chunks, count):
    raw = list(chunks.values())
    legal = segment(raw)
    sizes = totals(legal)
    # v1 has one version per provision. Avoid silently crediting a different version.
    provision = {c["version_id"]: c["provision_id"] for c in raw}
    if len(provision) != len(set(provision.values())):
        raise ValueError("Revisit provision mapping for a new corpus")
    arms = {}
    for width in (200, 400, None):
        pieces = segment(raw, width)
        if totals(pieces) != sizes or "".join(p.text for p in pieces) != "".join(
            p.text for p in legal
        ):
            raise ValueError("Corpus mismatch")
        index = LexicalControl(pieces)
        measures = []
        for row in rows:
            order = index.search(forms(row), day(row), limit=60)
            n, context = pack([p.text for p in order], count, BUDGET)
            if n == 60:
                raise ValueError("Increase depth for equal-budget comparison")
            values = dict(tokens=count(context), used=n)
            values.update(
                {
                    f"{key}_budget": v
                    for key, v in score_shares(row, totals(order[:n]), sizes).items()
                }
            )
            for k in (5, 10):
                hits = totals(order[: min(k, n)])
                values.update(
                    {f"{key}@{k}": v for key, v in score_shares(row, hits, sizes).items()}
                )
            measures.append(values)
        key = f"fixed{width}" if width else "legal"
        arms[key] = dict(
            pieces=len(pieces),
            all=averages(measures),
            multi=averages([v for v, r in zip(measures, rows, strict=True) if multi(r)]),
            peak=max(v["tokens"] for v in measures),
            scores=[v["all_required@10"] for v in measures],
            budget_scores=[v["all_required_budget"] for v in measures],
        )
    for key in ("fixed200", "fixed400"):
        arms[key]["legal_minus_fixed"] = paired(rows, arms[key]["scores"], arms["legal"]["scores"])
        arms[key]["budget_delta"] = paired(
            rows, arms[key]["budget_scores"], arms["legal"]["budget_scores"]
        )
    for v in arms.values():
        del v["scores"], v["budget_scores"]
    return arms


def question_scores(rows, rankings, chunks, k=10):
    return [
        evaluator.at_k(r, [chunks[c]["version_id"] for c in rankings[r["sample_id"]]], k)
        for r in rows
    ]


def paired_coverage(rows, a, b, chunks, k=10):
    return paired(
        rows,
        *[[v["all_required"] for v in question_scores(rows, arm, chunks, k)] for arm in (a, b)],
    )


def temporal_control(rows, chunks, hybrid, summary):
    vec = vectors(rows)
    ordered = list(chunks.values())
    _, matrix, _ = dense.load(ordered, dense.WORK / "local")
    depth = summary["depth"]
    lexical = undated_lexical(vec, summary["tokenizer_config"]["variant"], depth)
    off = {}
    for r in rows:
        votes = [lexical[q] for q in forms(r)]
        for q in forms(r):
            scores = matrix @ vec[q]
            votes.append(
                [
                    (ordered[i]["chunk_id"], ordered[i]["version_id"], float(scores[i]))
                    for i in np.argsort(-scores, kind="stable")[:depth]
                ]
            )
        off[r["sample_id"]] = combine(votes, depth, summary["rrf_k"])[:10]

    def validity(ranks):
        values = []
        for r in rows:
            top = ranks[r["sample_id"]][:10]
            if len(top) != 10:
                raise ValueError("Incomplete temporal top ten")
            values.append(sum(active(chunks[c], day(r)) for c in top))
        return values

    summary["temporal"] = {}
    for label, predicate in (
        ("all", lambda r: True),
        ("noncurrent", lambda r: r["temporal_regime"] != "current"),
        ("historical", lambda r: r["temporal_regime"] == "historical"),
        ("transitional", lambda r: r["temporal_regime"] == "transitional"),
        ("upcoming", lambda r: r["temporal_regime"] == "upcoming_not_effective"),
        ("past_event", lambda r: r["applicable_date"] < r["query_date"]),
    ):
        subset = [r for r in rows if predicate(r)]

        def measure(ranks):
            values = [n for n, r in zip(validity(ranks), rows, strict=True) if predicate(r)]
            scores = question_scores(subset, ranks, chunks)
            return dict(
                n=len(values),
                valid_hits=sum(values),
                valid_lists=values.count(10),
                **averages(scores),
            )

        summary["temporal"][label] = dict(
            off=measure(off),
            on=measure(hybrid),
            coverage_delta=paired_coverage(subset, off, hybrid, chunks),
        )
    if summary["temporal"]["all"]["on"]["valid_lists"] != len(rows):
        raise ValueError("Active filter failed")
    summary["temporal"]["valid_fraction_delta"] = paired(
        rows, [n / 10 for n in validity(off)], [n / 10 for n in validity(hybrid)]
    )
    summary["temporal"]["off_metrics"] = evaluate(rows, off, chunks)
    return off


def expansion_control(rows, store, e4, expander, summary):
    chunks = store.chunks
    masks = [
        ("base", False, False),
        ("parents", True, False),
        ("refs", False, True),
        ("both", True, True),
    ]
    experiment = {}
    orders = {}
    for label, parents, refs in masks:
        rankings = {}
        data = []
        times = []
        for r in rows:
            sid = r["sample_id"]
            seed = e4[sid][:5]
            used, context = pack(
                [chunks[c]["embedding_text"] for c in seed], expander.count, BUDGET // 2
            )
            seed = seed[:used]
            hits = [Hit(chunks[c], 0, {}, {}) for c in seed]
            start = perf_counter()
            addition = expander.expand(
                hits, day(r), parents=parents, references=refs, budget=BUDGET // 2, max_hops=1
            )
            times.append(perf_counter() - start)
            full = context + ("\n\n" + addition.context if addition.context else "")
            tokens = expander.count(full)
            if tokens > BUDGET or any(not active(c, day(r)) for c in addition.chunks):
                raise ValueError("Expansion exceeded budget or lost validity")
            rankings[sid] = seed + [c["chunk_id"] for c in addition.chunks]
            data.append(
                dict(
                    tokens=tokens,
                    seeds=used,
                    added=len(addition.additions),
                    deferred=len(addition.deferred),
                )
            )
        scores = question_scores(rows, rankings, chunks, k=len(chunks))
        combined = [s | d for s, d in zip(scores, data, strict=True)]
        experiment[label] = dict(
            all=averages(combined),
            multi=averages([v for v, r in zip(combined, rows, strict=True) if multi(r)]),
            metrics=evaluate(rows, rankings, chunks),
            latency=evaluator.latency(times),
            peak=max(v["tokens"] for v in data),
        )
        orders[label] = rankings
    for name, base in (("parents", "base"), ("refs", "base"), ("both", "parents")):
        subset = [r for r in rows if multi(r)]
        experiment[name]["multi_delta"] = paired_coverage(
            subset, orders[base], orders[name], chunks, k=len(chunks)
        )
    summary["full_budget_control"] = budget_control(
        rows, chunks, e4, orders["both"], expander.count
    )
    summary["expansion"] = experiment
    return orders


def budget_control(rows, chunks, e4, expanded, count):
    """Could extra E4 seeds alone explain the gain, given the entire context allowance?"""
    baseline = {}
    costs = []
    for row in rows:
        sid = row["sample_id"]
        n, context = pack([chunks[c]["embedding_text"] for c in e4[sid]], count, BUDGET)
        baseline[sid] = e4[sid][:n]
        costs.append(count(context))
    scores = question_scores(rows, baseline, chunks, k=len(chunks))
    subset = [r for r in rows if multi(r)]
    return dict(
        all=averages(scores),
        multi=averages([s for s, r in zip(scores, rows, strict=True) if multi(r)]),
        tokens=sum(costs) / len(costs),
        peak=max(costs),
        mean_pieces=sum(map(len, baseline.values())) / len(rows),
        expanded_minus_e4=paired_coverage(rows, baseline, expanded, chunks, k=len(chunks)),
        multi_delta=paired_coverage(subset, baseline, expanded, chunks, k=len(chunks)),
    )


def cross_validate(rows, results, chunks):
    groups = sorted({r["scenario_group_id"] for r in rows})
    np.random.default_rng(SEED).shuffle(groups)
    folds = []
    held = {}
    for i in range(5):
        selected = set(groups[i::5])
        train = [r for r in rows if r["scenario_group_id"] not in selected]
        test = [r for r in rows if r["scenario_group_id"] in selected]
        train_lists = {
            name: {r["sample_id"]: lists[r["sample_id"]] for r in train}
            for name, lists in results.items()
        }
        best, winner, *_ = select(train, train_lists, chunks)
        folds.append(dict(variant=best, depth=winner["depth"], k=winner["k"], n=len(test)))
        for r in test:
            sid = r["sample_id"]
            held[sid] = combine(
                results[best][sid] + results["dense"][sid], winner["depth"], winner["k"]
            )[:10]
    return dict(folds=folds, held_out=evaluate(rows, held, chunks))


def audit_dense(rows, store, lists):
    store.encoder = vectors(rows).__getitem__
    checked = 0
    for row in rows:
        for q, expected in zip(forms(row), lists[row["sample_id"]], strict=True):
            actual = store._dense(q, day(row), MAX_DEPTH)
            if [c[0] for c in expected] != [c[0] for c in actual]:
                raise ValueError("Cosine control diverged from Qdrant")
            checked += 1
    return dict(queries=checked, depth=MAX_DEPTH, mismatches=0)


def complete(rows, store, results, singles, hybrid, e4, summary):
    chunks = store.chunks
    best = summary["tokenizer_config"]["variant"]
    e1 = singles[best]
    e2 = singles["dense"]
    main = dict(E1=e1, E2=e2, E3=hybrid, E4=e4)
    summary["main"] = {key: evaluate(rows, arm, chunks) for key, arm in main.items()}
    summary["deltas"] = {
        b + "_minus_" + a: paired_coverage(rows, main[a], main[b], chunks)
        for a, b in (("E1", "E3"), ("E2", "E3"), ("E3", "E4"))
    }
    summary["cv"] = cross_validate(rows, results, chunks)
    summary["qdrant"] = audit_dense(rows, store, results["dense"])
    summary["tokenizer_deltas"] = {
        name: paired_coverage(rows, arm, e1, chunks)
        for name, arm in singles.items()
        if name in bm25.VARIANTS and name != best
    }
    summary["pool_coverage"] = {
        n: averages(question_scores(rows, hybrid, chunks, n))
        for n in POOLS
        if n <= min(map(len, hybrid.values()))
    }
    summary["encoder"] = json.loads((ROOT / "encoder.json").read_bytes())
    summary["index_sha256"] = sha256(bm25.index_path(best).read_bytes()).hexdigest()
    summary["cases"] = dict(
        included=len(rows),
        excluded=120 - len(rows),
        multi=sum(map(multi, rows)),
        regimes=dict(Counter(r["temporal_regime"] for r in rows)),
        rewritten=sum(len(forms(r)) > 1 for r in rows),
    )
    expander = Expander.local(store)
    summary["inactive_gold"] = sum(
        not any(
            all(expander.graph.effective(vid, day(r)) for vid in group)
            for group in evaluator._sets(r)
        )
        for r in rows
    )
    summary["chunking"] = chunk_control(rows, chunks, expander.count)
    print("chunking measured", flush=True)
    expanded = expansion_control(rows, store, e4, expander, summary)
    print("expansion measured", flush=True)
    off = temporal_control(rows, chunks, hybrid, summary)
    save("rankings.json", dict(**main, **expanded, temporal_off=off))
    summary["parameters"] = dict(
        seed=SEED,
        bootstrap=10000,
        budget=BUDGET,
        expansion_hops=1,
        seed_k=5,
        bge=TOKENIZERS["bge"][:2],
        reranker=reranker.REVISION,
        qwen=TOKENIZERS["qwen"][:2],
    )
    save("report.json", summary)
    print("D23 complete", summary["main"]["E4"])


def run(prepare_only=False):
    rows = cases()
    with VectorStore() as store:
        chunks = store.chunks
        results, times = prepare(rows, store)
        best, winner, hybrid, singles, metrics, grid = select(rows, results, chunks)
        print(best, winner, flush=True)
        pool, e4, sweep, gpu = rerank(rows, hybrid, chunks)
        print(pool, gpu, flush=True)
        summary = dict(
            dev_sha256=checked_manifest()["splits"]["dev"]["sha256"],
            corpus_sha256=DIGEST,
            tokenizer_config=json.loads(bm25.configuration(best, DIGEST)),
            index=bm25.index_path(best).name,
            depth=winner["depth"],
            rrf_k=winner["k"],
            pool=pool,
            singles=metrics,
            grid=grid,
            reranker=sweep,
            latency=times,
            gpu=gpu,
        )
        save("selection.json", summary)
        if not prepare_only:
            complete(rows, store, results, singles, hybrid, e4, summary)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--prepare", action="store_true")
    run(cli.parse_args().prepare)
