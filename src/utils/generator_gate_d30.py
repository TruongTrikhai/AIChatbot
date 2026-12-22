"""Day 30. Freeze the retrieval arm before a new paired Dev-only base-generator run."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess
import threading

from configs.settings import settings
from src.rag import reranker
from src.rag.vector_store import VectorStore
from src.training import dev_generate as gen
from src.training.eval_data import load_dev
from src.training.teacher_pilot import freeze, read
from src.utils import ablation_dev as dev
from src.utils import benchmark_dev
from src.utils import full_generation_d25 as d25
from src.utils.compute_logger import ComputeRunRecord, append_run, check_planned_run, load_runs
from src.utils.dense_gate_d28 import RANKINGS, require
from src.utils.freeze_splits import verify_inputs

OUT = Path("outputs/day30")
RUN = OUT / "paired"
PIN = Path("configs/best_retriever_d30.json")
ARMS = ("best", "oracle")
PROTOCOL = gen.protocol(context=4096, batch=6, retrieval="D30-paired")
fp = gen.fingerprint


def selection(snapshot, rankings):
    previous = read(Path("docs/dense_gate_d28.json"))
    rerank = read(Path("docs/reranker_gate_d29.json"))
    d23 = read(dev.ROOT / "rankings.json")
    cfg = settings.retrieval
    require(
        previous["decision"]["embedding_gate"] == rerank["decision"]["reranker_gate"] == "closed"
        and previous["inputs"]["dev_sha256"]
        == rerank["dev_sha256"]
        == snapshot["splits"]["dev"]["sha256"]
        and previous["inputs"]["corpus_sha256"] == rerank["corpus_sha256"] == dev.DIGEST
        and fp(d23) == RANKINGS == rerank["rankings_digest"]
        and rankings == d23["both"],
        "Prior gates or rankings changed",
    )
    require(
        (
            cfg.bm25_tokenizer,
            cfg.top_k_dense,
            cfg.top_k_bm25,
            cfg.rrf_k,
            cfg.top_k_fused,
            cfg.top_k_rerank,
            cfg.expansion_token_budget,
            cfg.expansion_max_hops,
            cfg.embedding_model,
            cfg.reranker_model,
        )
        == (
            "whitespace",
            40,
            40,
            20,
            25,
            5,
            1200,
            1,
            previous["inputs"]["model"][0],
            reranker.MODEL,
        )
        and reranker.REVISION == rerank["revision"]
        and len(rankings) == 93,
        "Retrieval config drift",
    )
    return dict(
        schema="d30-best-v1",
        arm="E6-best",
        dev_sha256=rerank["dev_sha256"],
        corpus_sha256=dev.DIGEST,
        rankings_sha256=fp(rankings),
        dense=previous["inputs"]["model"],
        dense_index_sha256=previous["inputs"]["dense_index_sha256"],
        bm25_index_sha256=previous["inputs"]["bm25_sha256"],
        bm25="whitespace",
        queries=["original", "rewrite"],
        depth_per_list=40,
        rrf_k=20,
        rerank_pool=25,
        reranker=[reranker.MODEL, reranker.REVISION],
        seed_k=5,
        seed_budget=1200,
        expansion_budget=1200,
        parents=True,
        references=True,
        hops=1,
        temporal=True,
        applicable_date="dev_label",
        ablation={k: "not_run" for k in ("E7", "E8", "E9")},
        dense_gate_sha256=fp(previous),
        reranker_gate_sha256=fp(rerank),
    )


def combine(rows, arms):
    packed = []
    indices = {k: [] for k in ARMS}
    for row, a, b in zip(rows, arms["best"], arms["oracle"], strict=True):
        for item in (a, b):
            require(
                set(item) == {"ngay_hoi", "cau_hoi", "can_cu"}
                and item["ngay_hoi"] == row["query_date"]
                and item["cau_hoi"] == row["query_text"]
                and bool(item["can_cu"]) == bool(row["required_evidence_sets"]),
                "Invalid Dev prompt",
            )
        indices["best"].append(len(packed))
        packed.append(a)
        if b != a:
            packed.append(b)
        indices["oracle"].append(len(packed) - 1)
    return packed, indices


def prepare(*, pin=False):
    snapshot = verify_inputs()
    rows = load_dev()
    rankings = read(dev.ROOT / "rankings.json")["both"]
    spec = selection(snapshot, rankings)
    if pin:
        freeze(PIN, spec)
    require(spec == read(PIN), "Frozen retriever changed")
    with VectorStore() as store:
        chunks = store.chunks
        best = d25.records_for(rows, rankings, chunks)
        profiles = d25.context_profiles(rows, rankings, chunks)
        d25.verify_manifest(
            rows, read(d25.E6 / "manifest.json"), profiles, best, rankings=rankings, chunks=chunks
        )
        # D19 selects the shortest complete option plus supporting versions.
        versions = {c["version_id"]: c for c in chunks.values()}
        for row in rows:
            if row["required_evidence_sets"]:
                proof = min(row["required_evidence_sets"], key=lambda v: (len(v), sorted(v)))
                require(
                    all(
                        dev.active(versions[v], dev.day(row))
                        for v in [*proof, *row["supporting_version_ids"]]
                    ),
                    "Oracle version outside its validity interval",
                )
        oracle = benchmark_dev.requests(rows, chunks.values())[len(rows) :]
        require(
            fp(oracle) == "ce85a01f550b9dacd96b761d17947cf17645b2a86a0b5382bfad8b40e5549a61",
            "D19 Oracle changed",
        )
    arms = dict(best=best, oracle=oracle)
    packed, indices = combine(rows, arms)
    require(len(rows) == 120 and len(packed) == 213, "Unexpected paired payload")
    require(
        all(
            (a == b) == (not bool(row["required_evidence_sets"]))
            for row, a, b in zip(rows, best, oracle, strict=True)
        ),
        "Unexpected shared prompt",
    )
    manifest = dict(
        selection_sha256=fp(spec),
        protocol=PROTOCOL,
        payload_sha256=fp(packed),
        indices=indices,
        arm_inputs={k: fp(v) for k, v in arms.items()},
    )
    freeze(OUT / "manifest.json", manifest)
    return rows, arms, profiles, packed, manifest


def sample_gpu(stop):
    with (OUT / "memory.jsonl").open("a", encoding="utf8") as f:
        while not stop.is_set():
            try:
                usage = subprocess.check_output(
                    ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                    timeout=10,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                print(json.dumps([gen.now(), int(usage.splitlines()[0])]), file=f, flush=True)
            except (ValueError, OSError, subprocess.SubprocessError):
                pass
            stop.wait(5)


def generate():
    _, _, _, packed, manifest = prepare(pin=True)
    if (OUT / "lock.json").exists():
        predictions(packed, manifest)
        return
    if all((RUN / f"{i:03}.json").exists() for i in range(len(packed))):
        require((RUN / "sessions.jsonl").is_file(), "Generation has not closed")
        predictions(packed, manifest)
        return
    check_planned_run("local_gpu", 0)
    stop = threading.Event()
    thread = threading.Thread(target=sample_gpu, args=(stop,))
    thread.start()
    try:
        gen.generate(packed, RUN, context=4096, batch=6, retrieval=PROTOCOL["retrieval"])
    finally:
        stop.set()
        thread.join()
    predictions(packed, manifest)


def replay_retrieval():
    """Verify pinned inputs and regenerate the ordered selection without an LLM."""
    from src.utils import dense_gate_d28 as gate

    rows = dev.cases()
    with VectorStore() as store:
        ranks, inputs = gate.replay(rows, store, read(gate.BASELINE))
    pin = read(PIN)
    require(
        fp(ranks["expanded"]) == pin["rankings_sha256"]
        and inputs["bm25_sha256"] == pin["bm25_index_sha256"]
        and inputs["dense_index_sha256"] == pin["dense_index_sha256"],
        "E6 retrieval drift",
    )
    freeze(
        OUT / "replay.json", dict(input_sha256=fp(inputs), pin_sha256=fp(pin), matched=len(rows))
    )


def check_prediction(pred, i, record):
    require(
        pred["index"] == i
        and pred["input_sha256"] == fp(record)
        and type(pred["truncated"]) is bool
        and isinstance(pred["text"], str)
        and 0 < pred["prompt_tokens"] <= PROTOCOL["context"] - gen.MAX_NEW
        and 0 <= pred["output_tokens"] <= gen.MAX_NEW
        and 0 < pred["latency_s"] < float("inf"),
        "Invalid prediction or context overrun",
    )


def predictions(packed, manifest, partial=False):
    expected = dict(protocol=PROTOCOL, payload_sha256=fp(packed))
    require(read(RUN / "run.json") == expected, "Run does not match current protocol")
    files = {p.name for p in RUN.glob("[0-9]*.json")}
    wanted = {f"{i:03}.json" for i in range(len(packed))}
    require(files <= wanted and (partial or files == wanted), "Incomplete or extra predictions")
    raw = {}
    for i, record in enumerate(packed):
        name = f"{i:03}.json"
        if name in files:
            pred = read(RUN / name)
            check_prediction(pred, i, record)
            raw[i] = pred
    if not partial:
        freeze(
            OUT / "lock.json",
            dict(manifest_sha256=fp(manifest), outputs_sha256=fp(list(raw.values()))),
        )
    mapped = {
        arm: [
            dict(raw[k], index=i) if k in raw else None
            for i, k in enumerate(manifest["indices"][arm])
        ]
        for arm in ARMS
    }
    return raw, mapped


def history(rows, arms):
    from src.utils.remediation_report import _normalized_arm

    previous = d25.load_predictions(arms["best"])
    marks = d25.load_marks(rows, previous, records=arms["best"])
    _, _, document, records = _normalized_arm(rows, "Oracle")
    require(records == arms["oracle"], "Oracle context changed")
    for folder in [d25.E6 / "local", d25.REMEDIATION.parent / "generation/Oracle_normalized"]:
        spec = read(folder / "run.json")["protocol"]
        require(
            spec | {"retrieval": PROTOCOL["retrieval"]} == PROTOCOL, "Unmatched generator protocol"
        )
    return {"best": marks, "oracle": document["marks"]}


def decisions(rows, mapped, prior, *, all_pending=False):
    """Mask arm names. Recheck all no-context, changed and disputed responses."""
    pending = {}
    keys = {arm: {} for arm in ARMS}
    reused = {}
    for i, row in enumerate(rows):
        sid = row["sample_id"]
        old = [prior[arm][sid] for arm in ARMS]
        disagreement = (
            old[0]["output_sha256"] == old[1]["output_sha256"] and old[0]["mark"] != old[1]["mark"]
        )
        for arm in ARMS:
            pred = mapped[arm][i]
            if pred is None:
                continue
            output = d25.output_hash(pred)
            key = fp([row, pred["input_sha256"], output])
            keys[arm][sid] = key
            entry = prior[arm][sid]
            if (
                not all_pending
                and row["required_evidence_sets"]
                and not disagreement
                and entry["input_sha256"] == pred["input_sha256"]
                and entry["output_sha256"] == output
            ):
                reused[key] = entry["mark"]
            else:
                pending[key] = dict(
                    query=row["query_text"],
                    expected=row["expected_action"],
                    reference=row["reference_answer"],
                    text=pred["text"],
                    truncated=pred["truncated"],
                )
    for key in pending:
        reused.pop(key, None)
    return keys, reused, pending


def checked_grades(folder):
    labels = {}
    for p in folder.glob("*.json"):
        item = read(p)
        require(item["key"] == p.stem and item["reviewer"] == "codex_ai", "Review changed")
        d25.flags(item["mark"])
        labels[p.stem] = item["mark"]
    return labels


def queue(*, second=False):
    rows, arms, _, packed, manifest = prepare()
    raw, mapped = predictions(packed, manifest, partial=True)
    prior = history(rows, arms)
    _, reused, pending = decisions(rows, mapped, prior)
    if second:
        _, _, all_items = decisions(rows, mapped, prior, all_pending=True)
        pending = {k: all_items[k] for k in reused}
    done = checked_grades(OUT / ("second_pass" if second else "reviews"))
    require(done.keys() <= pending.keys(), "Reviewed output changed")
    items = {k: pending[k] for k in sorted(pending) if k not in done}
    print(
        "Completed", len(raw), "reused", len(reused), "reviewed", len(done), "pending", len(items)
    )
    return items


def review(key, mark, *, second=False):
    d25.flags(mark)
    require(len(key) == 64 and all(c in "0123456789abcdef" for c in key), "Review key required")
    freeze(
        OUT / ("second_pass" if second else "reviews") / (key + ".json"),
        dict(key=key, mark=mark, reviewer="codex_ai"),
    )


def accounting(raw, manifest):
    sessions = [json.loads(line) for line in (RUN / "sessions.jsonl").read_bytes().splitlines()]
    require(
        sessions and len(raw) == len(set(k for v in manifest["indices"].values() for k in v)),
        "Missing run data",
    )
    seconds = sum(
        (datetime.fromisoformat(s["end"]) - datetime.fromisoformat(s["start"])).total_seconds()
        for s in sessions
    )
    memory = [json.loads(line)[1] for line in (OUT / "memory.jsonl").read_bytes().splitlines()]
    start = sessions[0]["start"]
    end = sessions[-1]["end"]
    require(seconds > 0 and memory and max(memory) > 0, "Missing runtime metrics")
    require(
        all(
            any(s["start"] <= p["start"] <= p["end"] <= s["end"] for s in sessions)
            for p in raw.values()
        ),
        "Prediction outside recorded sessions",
    )
    tokens = sum(p["prompt_tokens"] for p in raw.values())
    generated = sum(p["output_tokens"] for p in raw.values())
    run_id = "d30-paired-" + fp(read(OUT / "lock.json"))[:16]
    runs = load_runs()
    existing = [r for r in runs if r["run_id"] == run_id]
    if existing:
        item = existing[0]
        require(
            len(existing) == 1
            and item["started_at"] == start
            and item["ended_at"] == end
            and int(item["input_tokens"]) == tokens
            and int(item["output_tokens"]) == generated
            and float(item["cu_used"]) == 0,
            "D30 ledger mismatch",
        )
    else:
        cu = float(runs[-1]["cu_after"])
        append_run(
            ComputeRunRecord(
                run_id,
                "D30",
                "local_gpu",
                gen.MODEL + "@" + gen.REVISION,
                "RTX 3050 Laptop GPU",
                start,
                end,
                round(seconds / 3600, 7),
                tokens,
                generated,
                round(generated / seconds, 3),
                max(memory),
                cu,
                cu,
                0,
                (OUT / "lock.json").as_posix(),
                "paired_best_oracle",
            )
        )
    return dict(
        run_id=run_id,
        start=start,
        end=end,
        seconds=seconds,
        unique_requests=len(raw),
        input_tokens=tokens,
        output_tokens=generated,
        peak_device_mib=max(memory),
        memory_samples=len(memory),
        sessions=len(sessions),
        output_tokens_per_second=generated / seconds,
        cu_used=0,
    )


def bucket(items):
    return dict(
        successes=sum(x.success for x in items),
        correct_content=sum(x.correct and not x.truncated for x in items),
        matched_action=sum(x.predicted == x.expected for x in items),
        failures=d25.failure_breakdown(items),
    )


def rechecked_grades(reused, fresh):
    second = checked_grades(OUT / "second_pass")
    require(
        second.keys() == reused.keys() and not (fresh.keys() & second.keys()),
        "Incomplete or stale second pass",
    )
    return fresh | second


def evaluate(*, recheck=False):
    from src.training import evaluator

    rows, arms, profiles, packed, manifest = prepare()
    replay = read(OUT / "replay.json")
    require(
        replay["pin_sha256"] == fp(read(PIN)) and replay["matched"] == 93, "Unverified retrieval"
    )
    raw, mapped = predictions(packed, manifest)
    runtime = accounting(raw, manifest)
    runtime["prompt_budget"] = d25.prompt_budget(list(raw.values()), context=PROTOCOL["context"])
    runtime["shared_requests"] = sum(len(a) for a in mapped.values()) - len(raw)

    old = history(rows, arms)
    keys, reused, pending = decisions(rows, mapped, old)
    fresh = checked_grades(OUT / "reviews")
    require(fresh.keys() == pending.keys(), "Pending or stale content grades")
    grades = rechecked_grades(reused, fresh) if recheck else reused | fresh
    outcomes = {}
    metrics = {}
    bound = {}
    for arm in ARMS:
        labels = {sid: grades[k] for sid, k in keys[arm].items()}
        run_id = runtime["run_id"] + "-" + arm + ("-recheck" if recheck else "")
        predictions_arm = mapped[arm]
        document = d25.create_review_record(
            rows,
            predictions_arm,
            labels,
            protocol=PROTOCOL,
            records=arms[arm],
            run_id=run_id,
            reviewer="codex_ai" if recheck else "codex_ai+matched_prior_ai",
            reviewer_type="ai",
            history=[dict(source="d30_all_ai", reused=0)]
            if recheck
            else [
                dict(
                    source="d25_normalized",
                    prior_marks_sha256=fp(old[arm]),
                    reused=sum(k in reused for k in keys[arm].values()),
                )
            ],
        )
        path = OUT / (arm + ("_final_review.json" if recheck else "_review.json"))
        freeze(path, document)
        d25.validate_marks(
            rows, predictions_arm, read(path), records=arms[arm], protocol=PROTOCOL, run_id=run_id
        )
        bound[arm] = fp(document)
        out = d25.e6_outcomes(rows, predictions_arm, document, records=arms[arm])
        outcomes[arm] = out
        metrics[arm] = dict(
            **d25.summarize_arm(out, predictions_arm, document),
            failure_breakdown=d25.failure_breakdown(out),
            confusion=d25.action_confusion(rows, out),
            by_slice={
                field: d25.slice_success(rows, out, field)
                for field in ("topic", "difficulty", "temporal_regime", "evidence_cardinality")
            },
        )
    best, oracle = outcomes["best"], outcomes["oracle"]
    for i, row in enumerate(rows):
        if recheck and d25.output_hash(mapped["best"][i]) == d25.output_hash(mapped["oracle"][i]):
            sid = row["sample_id"]
            require(
                grades[keys["best"][sid]] == grades[keys["oracle"][sid]],
                "Same output graded differently",
            )
        if arms["best"][i] == arms["oracle"][i]:
            require(best[i] == oracle[i], "Inconsistent outcomes on identical prompts")
    paired = evaluator.paired_bootstrap(oracle, best)
    diagnostics = d25.context_diagnostics(rows, {"E6": best, "Oracle": oracle}, profiles)
    subsets = {}
    for name, include in [
        ("requires_evidence", {"complete", "partial", "miss"}),
        ("complete", {"complete"}),
        ("incomplete", {"partial", "miss"}),
        ("no_evidence", {"not_required"}),
    ]:
        ids = [i for i, r in enumerate(rows) if profiles[r["sample_id"]] in include]
        subset = {k: [outcomes[k][i] for i in ids] for k in ARMS}
        subsets[name] = dict(
            n=len(ids),
            **{k: bucket(v) for k, v in subset.items()},
            paired=evaluator.paired_bootstrap(subset["oracle"], subset["best"]),
        )
    if recheck:
        metrics_before = read(OUT / "gate_c.json")
        require(metrics_before["lock"] == read(OUT / "lock.json"), "Provisional outputs changed")
        sensitivity = dict(
            prior_marks_rechecked=len(reused),
            changed_marks=sum(grades[k] != v for k, v in reused.items()),
            provisional={
                a: {
                    k: metrics_before["arms"][a][k]
                    for k in ("successes", "answered", "correct_answers")
                }
                for a in ARMS
            },
            provisional_delta=metrics_before["best_minus_oracle"]["overall_success"],
        )
    return dict(
        **({"sensitivity": sensitivity} if recheck else {}),
        day="D30",
        subsets=subsets,
        frozen_selection=read(PIN),
        protocol_sha256=fp(PROTOCOL),
        request_hashes=manifest["arm_inputs"],
        model_file_hashes=list(gen.HASHES),
        generator={k: v for k, v in PROTOCOL.items() if k != "system"},
        runtime=runtime,
        lock=read(OUT / "lock.json"),
        retrieval_replay=replay,
        review=dict(
            human_approved=0,
            fresh=len(grades) if recheck else len(fresh),
            exact_reuse=0 if recheck else len(reused),
            bound=bound,
        ),
        arms=metrics,
        reviewer_conflicts_in_prior=sum(
            old["best"][sid]["output_sha256"] == old["oracle"][sid]["output_sha256"]
            and old["best"][sid]["mark"] != old["oracle"][sid]["mark"]
            for sid in old["best"]
        ),
        gate_b="closed",
        best_minus_oracle=paired,
        by_context=diagnostics,
        context=d25.context_summary(profiles),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "step", choices=("replay", "generate", "queue", "mark", "report", "second", "final")
    )
    parser.add_argument("--key")
    parser.add_argument("--mark", choices=list(d25.GRADE_MARKS))
    args = parser.parse_args()
    if args.step == "generate":
        generate()
    elif args.step == "replay":
        replay_retrieval()
    elif args.step in ("queue", "mark", "second"):
        second = args.step == "second"
        items = queue(second=second)
        if args.step == "mark" or args.key or args.mark:
            require(
                args.step != "queue" and args.mark and args.key in items,
                "Missing mark, unknown or previously reviewed item",
            )
            review(args.key, args.mark, second=second)
        else:
            print(json.dumps(items, ensure_ascii=False, indent=2))
    else:
        report = evaluate()
        freeze(OUT / "gate_c.json", report)
        if args.step == "final":
            report = evaluate(recheck=True)
            freeze(OUT / "final.json", report)
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
