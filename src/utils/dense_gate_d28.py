"""D28 decision record. Reproduce the frozen Dev arms on CPU, without training."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from configs.settings import settings
from src.rag import bm25, dense
from src.rag.expansion import Expander
from src.rag.vector_store import VectorStore
from src.training import evaluator
from src.training import retriever_mining as mining
from src.training.retrieval_controls import paired, span
from src.training.teacher_pilot import digest, read
from src.utils import ablation_dev as dev
from src.utils.compute_logger import summarize_cu_by_stage
from src.utils.freeze_splits import verify_inputs

OUT = Path("outputs/day28")
BASELINE = Path("docs/ablation_d23.json")
QUERIES = "c7d7e0b11f692a33b2158cccb5777ba8042df6f8221ede42f23c6114021e81f0"
LOGITS = "288c5bdddb4c2ce7f9282b877fc2240fe84a486efd3b918a78f7c0616eaf2f96"
RANKINGS = "a30bb7b4d68318c8774b34d574681fbd28ccc3264224d1e857746efc34b481f9"
TRIPLETS = "6af13b40a8d0922a826019a084d23ee5705e329543723d975a1277bbf82dc70b"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit_draft():
    """Check the fixed D27 snapshot independently of the decision on dense retrieval."""
    folder = mining.WORK / "draft"
    pilot = read(Path("docs/teacher_pilot.json"))
    require(
        pilot["full_generation"] is False and not pilot["gate_b_open"],
        "D26 decision changed, reassess the gate",
    )
    require(
        not (mining.WORK / "review_d27.json").exists()
        and not any((mining.WORK / "human").glob("*/decisions.json")),
        "New D27 review available, reassess the gate before reusing this draft decision",
    )
    report = read(Path("docs/false_negative_audit.json"))
    require(report == read(folder / "audit.json"), "D27 report changed")
    sheet = read(folder / "sheet.json")
    require(digest(sheet) == report["sheet_sha256"], "D27 sheet changed")
    raw = (folder / "retriever_triplets.jsonl").read_bytes()
    require(sha256(raw).hexdigest() == TRIPLETS, "D27 triplets changed")
    rows = [json.loads(line) for line in raw.splitlines()]
    require(not (folder / "confirmed_only.jsonl").read_bytes(), "Unexpected confirmed rows")
    require(
        not any(r["training_enabled"] or r["confirmed_negative_version_ids"] for r in rows),
        "Draft must not permit training",
    )
    clean = mining.cohort({"items": rows})
    require(
        mining.summarize(rows) == report["all"] and mining.summarize(clean) == report["screened"],
        "D27 counts changed",
    )
    mask = read(folder / "batch_mask.json")
    require(mask == mining.batch_mask(clean, references()), "D27 mask changed")
    require(not any(any(row) for row in mask["negative_mask"].values()), "Unconfirmed negatives")
    return dict(
        sheet_sha256=report["sheet_sha256"],
        draft_sha256=TRIPLETS,
        full_generation=pilot["full_generation"],
        pending=len(clean),
        quarantined=len(rows) - len(clean),
        confirmed=0,
        audit_passed=False,
        scope="D27 draft",
    )


def references():
    path = mining.CORPUS.parent / "backlog/reference_graph.json"
    mining.checked(path, mining.GRAPH_HASH)
    return mining.article_references(mining.DatedGraph.load(path))


def replay(rows, store, baseline):
    cfg = settings.retrieval
    depth, k, pool = (baseline[t] for t in ("depth", "rrf_k", "pool"))
    variant = baseline["tokenizer_config"]["variant"]
    require(
        (
            cfg.top_k_bm25,
            cfg.top_k_dense,
            cfg.rrf_k,
            cfg.top_k_fused,
            cfg.bm25_tokenizer,
            cfg.embedding_model,
        )
        == (depth, depth, k, pool, variant, baseline["parameters"]["bge"][0])
        and baseline["parameters"]["bge"] == list(dev.TOKENIZERS["bge"][:2]),
        "D23 retrieval settings changed",
    )
    require(
        sha256(bm25.index_path(variant).read_bytes()).hexdigest() == baseline["index_sha256"],
        "BM25 index changed",
    )
    require(
        sha256((dev.ROOT / "queries.npz").read_bytes()).hexdigest() == QUERIES,
        "Dev vectors changed",
    )
    saved = read(dev.ROOT / "rankings.json")
    require(
        dev.digest(saved) == RANKINGS
        and dev.digest(read(dev.ROOT / "rerank.json")["logits"]) == LOGITS,
        "D23 rankings or reranker logits changed",
    )
    vectors = dev.vectors(rows)
    chunks = list(store.chunks.values())
    meta, matrix, _ = dense.load(chunks, dense.WORK / "local")
    spans = np.array([span(c) for c in chunks])
    ranks = {
        arm: {}
        for arm in (
            "E1",
            "E2",
            "E3",
            "lex_pool",
            "dense_pool",
            "lex_all",
            "dense_all",
            "dense_80",
            "dense_160",
        )
    }
    for limit in (80, 160):
        ranks[f"fusion_{limit}"] = {}
    forms = 0
    for row in rows:
        sid = row["sample_id"]
        when = dev.day(row)
        day = when.toordinal()
        eligible = (spans[:, 0] <= day) & (day < spans[:, 1])
        lexical, semantic = [], []
        for q in dev.forms(row):
            forms += 1
            lexical.append(bm25.search(q, when, variant, depth))
            scores = matrix @ vectors[q]
            order = np.argsort(-np.where(eligible, scores, -np.inf), kind="stable")[:160]
            require(eligible[order].all(), "Insufficient eligible versions")
            semantic.append(
                [(chunks[i]["chunk_id"], chunks[i]["version_id"], float(scores[i])) for i in order]
            )
        for label, branch, lists in [("E1", "lex", lexical), ("E2", "dense", semantic)]:
            ranks[label][sid] = dev.combine(lists, 10)[:10]
            ranks[branch + "_all"][sid] = dev.combine(lists, depth)
            ranks[branch + "_pool"][sid] = ranks[branch + "_all"][sid][:pool]
        ranks["E3"][sid] = dev.combine(lexical + semantic, depth, k)[:pool]
        for limit in (80, 160):
            ranks[f"dense_{limit}"][sid] = dev.combine(semantic, limit)
            # BM25 lists remain truncated at 40. Only dense depth changes.
            ranks[f"fusion_{limit}"][sid] = dev.combine(lexical + semantic, limit, k)[:pool]
    for arm in ("E1", "E2", "E3"):
        require(ranks[arm] == saved[arm], f"{arm} differs from D23")
    size, ranks["E4"], _, _ = dev.rerank(rows, ranks["E3"], store.chunks)
    require(size == pool and ranks["E4"] == saved["E4"], "Rerank drift")
    for arm in ("E1", "E2", "E3", "E4"):
        require(
            dev.evaluate(rows, ranks[arm], store.chunks) == baseline["main"][arm], "D23 score drift"
        )
    expanded = dev.expansion_control(rows, store, ranks["E4"], Expander.local(store), {})
    require(all(v == saved[key] for key, v in expanded.items()), "Expansion drift")
    ranks["expanded"] = expanded["both"]
    return ranks, dict(
        queries=forms,
        dev_sha256=baseline["dev_sha256"],
        corpus_sha256=dev.DIGEST,
        query_cache_sha256=QUERIES,
        dense_index_sha256=meta["output_sha256"],
        bm25_sha256=baseline["index_sha256"],
        rankings_digest=RANKINGS,
        logits_digest=LOGITS,
        variant=variant,
        depth=depth,
        rrf_k=k,
        pool=pool,
        model=baseline["parameters"]["bge"],
    )


def coverage(row, arms):
    """Keep each sufficient alternative intact. Pool membership ignores order."""

    def hit(ids):
        return int(any(g.issubset(ids) for g in evaluator._sets(row)))

    result = {name: hit(ids) for name, ids in arms.items()}
    result["union"] = hit(set(arms["lex_all"]) | set(arms["dense_all"]))
    for limit in (80, 160):
        result[f"union_{limit}"] = hit(set(arms["lex_all"]) | set(arms[f"dense_{limit}"]))
    for arm in ("E3", "E4", "expanded", "fusion_80", "fusion_160"):
        result[arm + "_10"] = hit(arms[arm][:10])
    require(Counter(arms["E3"]) == Counter(arms["E4"]), "Reranking changed candidate pool")
    require(
        result["E3"] <= result["union"] <= result["union_80"] <= result["union_160"]
        and result["fusion_80"] <= result["union_80"]
        and result["fusion_160"] <= result["union_160"],
        "Inconsistent pool coverage",
    )
    return result


def diagnose(rows, ranks, chunks):
    observations = []
    for row in rows:
        sid = row["sample_id"]
        arms = {
            name: [chunks[cid]["version_id"] for cid in results[sid]]
            for name, results in ranks.items()
        }
        observations.append(coverage(row, arms))

    def column(name):
        return [obs[name] for obs in observations]

    def compare(left, right):
        return paired(rows, column(left), column(right))

    def counts(obs):
        return {key: sum(r[key] for r in obs) for key in observations[0]}

    split = {
        name: counts(
            [obs for row, obs in zip(rows, observations, strict=True) if dev.multi(row) == multi]
        )
        for name, multi in [("single", False), ("multi", True)]
    }
    # Attribute the 25-candidate shortfall without assigning causality to a model.
    misses = Counter()
    residual = Counter()
    recovery = Counter()
    sources = Counter()
    for r in observations:
        source = (
            ("both" if r["lex_all"] else "dense_only")
            if r["dense_all"]
            else ("lex_only" if r["lex_all"] else "complementary" if r["union"] else "neither")
        )
        sources[source] += 1
        stage = "lost_at_fusion_cutoff" if r["union"] else "absent_from_union"
        if not r["E3"]:
            misses[stage] += 1
        if not r["union"]:
            recovery[
                "by_80" if r["union_80"] else "by_160" if r["union_160"] else "missing_at_160"
            ] += 1
        if not r["expanded_10"]:
            residual[stage if not r["E3"] else "present_in_pool"] += 1
    return dict(
        n=len(rows),
        full_sets=counts(observations),
        by_cardinality=split,
        source_coverage=dict(sources),
        pool_misses=dict(misses),
        missing_after_expansion_10=dict(residual),
        union_miss_recovery=dict(recovery),
        paired=dict(
            dense_vs_lexical_10=compare("E1", "E2"),
            hybrid_vs_dense_10=compare("E2", "E3_10"),
            hybrid_vs_dense_pool=compare("dense_pool", "E3"),
            hybrid_vs_lexical_pool=compare("lex_pool", "E3"),
            depth_80_vs_40_pool=compare("E3", "fusion_80"),
            depth_160_vs_40_pool=compare("E3", "fusion_160"),
            rerank_vs_hybrid_10=compare("E3_10", "E4_10"),
            expanded_vs_rerank_10=compare("E4_10", "expanded_10"),
        ),
    )


def run():
    snapshot = verify_inputs()
    baseline = read(BASELINE)
    require(
        baseline["dev_sha256"] == snapshot["splits"]["dev"]["sha256"]
        and baseline["corpus_sha256"] == dev.DIGEST,
        "Unexpected D23 inputs",
    )
    audit = audit_draft()
    rows = dev.cases()
    with VectorStore() as store:
        ranks, inputs = replay(rows, store, baseline)
        results = diagnose(rows, ranks, store.chunks)
    require(
        results["paired"]["hybrid_vs_dense_10"] == baseline["deltas"]["E3_minus_E2"],
        "Paired results differ from D23",
    )
    used = summarize_cu_by_stage()
    return dict(
        day="D28",
        audit=audit,
        inputs=inputs,
        dev=results,
        decision=dict(
            embedding_gate="closed",
            dense_bottleneck="not_established",
            pilot="not_run",
            fine_tune="skipped",
            E7="not_run",
            reindexed=False,
            uploaded_model=False,
            reranker="deferred_to_D29",
        ),
        budget=dict(
            d28_cu=0,
            pilot_cap=settings.compute.pilot_pool,
            pilot_used=used["pilot"],
            embedding_cap=settings.compute.embedding_training,
            embedding_used=used["embedding"],
        ),
    )


if __name__ == "__main__":
    report = run()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "dense_gate.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    print(json.dumps(report, indent=2))
