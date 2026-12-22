"""D29. Diagnose the base reranker on Dev and the separate, unapproved D27 draft."""

from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess

from configs.settings import settings
from src.rag import reranker
from src.rag.expansion import Expander
from src.rag.vector_store import VectorStore
from src.training import evaluator, retriever_mining as mining
from src.training.retrieval_controls import paired
from src.training.teacher_pilot import digest, freeze, read
from src.utils import ablation_dev as dev
from src.utils import dense_gate_d28 as gate
from src.utils.check_reranker import validate
from src.utils.compute_logger import (
    ComputeRunRecord,
    append_run,
    check_planned_run,
    load_runs,
    summarize_cu_by_stage,
)
from src.utils.dense_gate_d28 import require
from src.utils.freeze_splits import verify_inputs

OUT = Path("outputs/day29")
WIDTH = 40
BASE = 25
LIST_DIGESTS = {
    "dense": "dbed0420b19ae60e79bc4c43925fad928ba21ee250098da31a8a6581bd8dcd32",
    "whitespace": "e6d97aa7c98b6af9e85a82871dd12de6c965ad05108e6f070155dc09df0d48dc",
}


def load_pool(rows, chunks):
    report = read(gate.BASELINE)
    prior = read(Path("docs/dense_gate_d28.json"))
    manifest = verify_inputs()
    cfg = settings.retrieval
    require(
        report["dev_sha256"] == manifest["splits"]["dev"]["sha256"] == prior["inputs"]["dev_sha256"]
        and report["corpus_sha256"] == dev.DIGEST
        and report["parameters"]["reranker"] == reranker.REVISION
        and cfg.reranker_model == reranker.MODEL
        and (
            cfg.bm25_tokenizer,
            cfg.top_k_bm25,
            cfg.top_k_dense,
            cfg.rrf_k,
            cfg.top_k_fused,
            cfg.top_k_rerank,
            cfg.expansion_token_budget,
            cfg.expansion_max_hops,
        )
        == ("whitespace", 40, 40, 20, BASE, 5, 1200, 1),
        "Incompatible Dev baseline",
    )
    saved = read(dev.ROOT / "rankings.json")
    require(dev.digest(saved) == gate.RANKINGS, "D23 ranking drift")
    inputs = {}
    for source, expected in LIST_DIGESTS.items():
        data = read(dev.ROOT / (source + ".json"))["rankings"]
        require(dev.digest(data) == expected, "Source lists changed")
        inputs[source] = data
    pool = {}
    for row in rows:
        sid = row["sample_id"]
        ids = dev.combine(inputs["whitespace"][sid] + inputs["dense"][sid], 40, 20)[:WIDTH]
        require(
            len(set(ids)) == WIDTH
            and ids[:BASE] == saved["E3"][sid]
            and all(dev.active(chunks[c], dev.day(row)) for c in ids),
            "Dev pool mismatch",
        )
        pool[sid] = ids
    return pool, saved


def draft_cases(chunks):
    audit = gate.audit_draft()
    draft = [
        json.loads(line)
        for line in (mining.WORK / "draft/retriever_triplets.jsonl").read_bytes().splitlines()
    ]
    rows = mining.cohort({"items": draft})
    require(len(rows) == audit["pending"], "Invalid draft size")
    refs = gate.references()
    for r in rows:
        candidate = r["candidate"]
        require(
            not mining.exclusions(r, refs)(candidate["version_id"])
            and r["review_status"] == "pending_human"
            and r["ai_status"] in {"likely_negative", "ambiguous"},
            "Unsafe draft",
        )
        for vid, ids in r["chunk_ids"].items():
            require(ids and all(chunks[c]["version_id"] == vid for c in ids), "Version drift")
    return audit, rows


def draft_ids(r):
    # The candidate is the exact mined chunk. Do not add support as positive evidence.
    positives = sorted(set().union(*evaluator._sets(r)))
    return [c for v in positives for c in r["chunk_ids"][v]] + [r["candidate"]["chunk_id"]]


def make_pairs(rows, ids, chunks):
    return [(r["query_text"], chunks[c]["embedding_text"]) for r in rows for c in ids(r)]


def score(pairs, name):
    path = OUT / (name + ".json")
    cached = path.exists()
    if not cached:
        check_planned_run("local_gpu", 0)
        env = {**os.environ, "HF_HUB_OFFLINE": "1"}
        env.pop("PYTHONPATH", None)
        proc = subprocess.run(
            ["outputs/day12/cuda/Scripts/python.exe", "-m", "src.rag.reranker"],
            input=json.dumps(pairs).encode(),
            stdout=subprocess.PIPE,
            check=True,
            timeout=900,
            env=env,
        )
        result = json.loads(proc.stdout)
        validate(result, pairs)
        freeze(path, result)
    result = read(path)
    logits = validate(result, pairs)
    start, end = (datetime.fromisoformat(result[key]) for key in ("start", "end"))
    seconds = (end - start).total_seconds()
    rid = "d29-" + name + "-" + digest(result)[:16]
    runs = load_runs()
    if cached:
        require(
            any(
                r["run_id"] == rid and r["day"] == "D29" and r["artifact_path"] == path.as_posix()
                for r in runs
            ),
            "Cached reranker scores differ from compute ledger",
        )
    else:
        cu = float(runs[-1]["cu_after"])
        append_run(
            ComputeRunRecord(
                rid,
                "D29",
                "local_gpu",
                reranker.MODEL + "@" + reranker.REVISION,
                result["gpu"],
                result["start"],
                result["end"],
                round(seconds / 3600, 7),
                result["tokens"],
                0,
                round(result["tokens"] / result["elapsed"], 3),
                result["peak_mib"],
                cu,
                cu,
                0,
                path.as_posix(),
                "reranker_diagnostic",
            )
        )
    metrics = {
        k: result[k] for k in ("gpu", "tokens", "peak_mib", "elapsed", "batch", "input_sha256")
    }
    return logits, dict(**metrics, pairs=len(pairs), logits_digest=dev.digest(logits))


def inputs(store):
    rows = dev.cases()
    pool, saved = load_pool(rows, store.chunks)
    audit, draft = draft_cases(store.chunks)
    probes, pmeta = score(make_pairs(draft, draft_ids, store.chunks), "draft")
    logits, meta = score(make_pairs(rows, lambda r: pool[r["sample_id"]], store.chunks), "dev40")
    return rows, pool, saved, audit, draft, probes, logits, dict(dev40=meta, draft=pmeta)


def draft_comparison(row, scores):
    """A candidate outranks the full proof if no alternative is complete above it."""
    require(set(scores) == set(draft_ids(row)), "Incomplete probe scores")
    complete = max(
        min(max(scores[c] for c in row["chunk_ids"][v]) for v in group)
        for group in evaluator._sets(row)
    )
    candidate = scores[row["candidate"]["chunk_id"]]
    if complete == candidate:
        return "tie"
    return "proof_above" if complete > candidate else "candidate_above"


def draft_summary(rows, logits, *, priority=None):
    counts = {"ambiguous": Counter(), "likely_negative": Counter()}
    pos = 0
    for number, r in enumerate(rows, 1):
        ids = draft_ids(r)
        require(not r["duplicate_flags"] and len(set(ids)) == len(ids), "Contaminated draft")
        scores = dict(zip(ids, logits[pos : pos + len(ids)], strict=True))
        outcome = draft_comparison(r, scores)
        counts[r["ai_status"]][outcome] += 1
        if priority is not None and outcome != "proof_above":
            priority.append(
                dict(
                    number=number,
                    sample_id=r["sample_id"],
                    candidate=r["candidate"]["chunk_id"],
                    outcome=outcome,
                )
            )
        pos += len(ids)
    require(pos == len(logits), "Extra probe scores")
    return {
        name: dict(
            n=sum(group.values()),
            **{k: group[k] for k in ("proof_above", "tie", "candidate_above")},
        )
        for name, group in counts.items()
    }


def order(pool, rows, logits, limit):
    require(0 < limit <= WIDTH and len(logits) == len(rows) * WIDTH, "Invalid rerank dimensions")
    orders = {}
    for i, r in enumerate(rows):
        sid = r["sample_id"]
        candidates = pool[sid]
        require(len(candidates) == len(set(candidates)) == WIDTH, "Invalid candidate pool")
        scores = dict(zip(candidates, logits[i * WIDTH : (i + 1) * WIDTH], strict=True))
        # Exact ties retain the original E3 order.
        orders[sid] = sorted(candidates[:limit], key=lambda cid: -scores[cid])
    return orders


def measure(rows, rankings, chunks, cutoff):
    values = dev.question_scores(rows, rankings, chunks, cutoff)
    return dict(
        full=[v["all_required"] for v in values],
        recall=[v["evidence_recall"] for v in values],
        rr=[v["rr"] for v in values],
    )


def summarize(rows, metrics):
    result = {}
    for name, values in metrics.items():
        result[name] = dict(
            complete=sum(values["full"]),
            multi_complete=sum(
                v for v, r in zip(values["full"], rows, strict=True) if dev.multi(r)
            ),
            recall=sum(values["recall"]) / len(rows),
            mrr=sum(values["rr"]) / len(rows),
        )
    return result


def compare(rows, left, right):
    out = {
        name: paired(rows, left[name]["full"], right[name]["full"])
        for name in ("top5", "top10", "expanded10", "budget")
    }
    out["recall5"] = paired(rows, left["top5"]["recall"], right["top5"]["recall"])
    return out


def analyze(rows, store, pool, saved, logits):
    chunks = store.chunks
    expander = Expander.local(store)
    arms = {
        "off": saved["E3"],
        "baseline": saved["E4"],
        "fresh25": order(pool, rows, logits, BASE),
        "fresh40": order(pool, rows, logits, WIDTH),
    }
    metrics = {}
    expanded = {}
    for name, ranking in arms.items():
        expansion = dev.expansion_control(rows, store, ranking, expander, {})["both"]
        expanded[name] = expansion
        metrics[name] = dict(
            top5=measure(rows, ranking, chunks, 5),
            top10=measure(rows, ranking, chunks, 10),
            expanded10=measure(rows, expansion, chunks, 10),
            budget=measure(rows, expansion, chunks, len(chunks)),
        )
    require(expanded["baseline"] == saved["both"], "Expansion replay mismatch")
    summary = {k: summarize(rows, v) for k, v in metrics.items()}
    before = read(Path("docs/dense_gate_d28.json"))["dev"]["full_sets"]
    require(
        [summary["baseline"][key]["complete"] for key in ("top10", "expanded10", "budget")]
        == [before[k] for k in ("E4_10", "expanded_10", "expanded")],
        "D28 score drift",
    )
    pool_counts = {str(n): sum(measure(rows, pool, chunks, n)["full"]) for n in (BASE, WIDTH)}
    drift = {
        str(k): sum(arms["baseline"][sid][:k] != arms["fresh25"][sid][:k] for sid in pool)
        for k in (5, 10, BASE)
    }
    comparisons = {
        f"{b}_vs_{a}": compare(rows, metrics[a], metrics[b])
        for a, b in [
            ("off", "baseline"),
            ("baseline", "fresh25"),
            ("off", "fresh25"),
            ("fresh25", "fresh40"),
        ]
    }
    return dict(
        n=len(rows),
        multi=sum(map(dev.multi, rows)),
        pool_complete=pool_counts,
        arms=summary,
        order_changes_vs_d23=drift,
        paired=comparisons,
    )


def run():
    with VectorStore() as store:
        rows, pool, saved, audit, draft, probes, logits, hardware = inputs(store)
        priority = []
        probe_summary = draft_summary(draft, probes, priority=priority)
        diagnostic = analyze(rows, store, pool, saved, logits)
    freeze(OUT / "priority_review.json", dict(sheet_sha256=audit["sheet_sha256"], items=priority))
    used = summarize_cu_by_stage()
    return dict(
        day="D29",
        model=reranker.MODEL,
        revision=reranker.REVISION,
        dev_sha256=read(gate.BASELINE)["dev_sha256"],
        corpus_sha256=dev.DIGEST,
        source_digests=LIST_DIGESTS,
        rankings_digest=gate.RANKINGS,
        audit=audit,
        draft_probes=probe_summary,
        dev=diagnostic,
        gpu=hardware,
        decision=dict(
            reranker_gate="closed",
            hard_negative_weakness="not_established",
            fine_tune="skipped",
            E8="not_run",
            E9="not_run",
            reindexed=False,
            uploaded_model=False,
            default_pool=BASE,
        ),
        budget=dict(
            d29_cu=0,
            reranker_cap=settings.compute.reranker_training,
            reranker_used=used["reranker"],
        ),
    )


if __name__ == "__main__":
    report = run()
    freeze(OUT / "reranker_gate.json", report)
    print(json.dumps(report, indent=2))
