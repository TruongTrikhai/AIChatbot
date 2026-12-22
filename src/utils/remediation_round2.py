"""Remediation round 2 (D24-D25): inference-isolated evaluation and ablation arms.

Phases:
  export  - read Dev once and write question/date-only inference inputs
  prepare - router/retrieval/rerank/expansion and selection generation (cache aware)
  run     - execute R4 full pipeline from locked prepared inputs
  arms    - derive R1 (router/direct), R2 (multi-evidence verifier), R3 (calculator/facts)
  review  - export a deduplicated, lock-bound Dev worksheet for AI review
  grade   - validate reviews against those exact outputs and compute metrics

RAG_DEV_RUN selects a fresh subdirectory under runs/. Use a new name for changed code.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace

from src.rag.baseline import SYSTEM as SELECTION_SYSTEM, Baseline, Response, selection_candidates
from src.rag.calculator import CalculatorRefusal
from src.ingestion.manifest import load_legal_manifest
from src.rag.evidence import verify_evidence
from src.rag.query_rewriter import rewrite
from src.rag.query_router import Facts, QueryRouter
from src.rag.vector_store import Hit, VectorStore
from src.rag.verifier import Claim, Citation
from src.training import dev_generate, evaluator
from src.utils import e2e_dev_d26 as e2e
from src.utils import full_generation_d25 as d25

HISTORY = Path("outputs/remediation_round2_d24_d25")
RUN_NAME = os.environ.get("RAG_DEV_RUN", "d24-d25-final")
if not RUN_NAME.isascii() or not RUN_NAME.replace("-", "").replace("_", "").isalnum():
    raise ValueError("Invalid RAG_DEV_RUN")
ROOT = HISTORY / "runs" / RUN_NAME
INFERENCE = ROOT / "inference.json"
INPUTS = ROOT / "inputs.json"
PREPARED = ROOT / "prepared.json"
SELECTION = ROOT / "selection"
OUTPUTS = ROOT / "outputs.json"
LOCK = ROOT / "lock.json"
ARMS = ROOT / "arms"
GRADING = ROOT / "grading"
OLD_E2E = Path("outputs/remediation_d24_d25/e2e")
OLD_SELECTION = OLD_E2E / "selection"
PHASES = ("export", "prepare", "run", "arms", "review", "grade", "report")


def now():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(Path(path).read_text("utf8"))


def write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + "\n",
        "utf8",
    )


def fingerprint(obj):
    return dev_generate.fingerprint(obj)


def _ensure_vendor():
    vendor = Path("outputs/day10/vendor")
    if vendor.is_dir() and str(vendor) not in os.sys.path:
        try:
            import tokenizers  # noqa: F401
        except ModuleNotFoundError:
            os.sys.path.insert(0, str(vendor))


def _log_gpu(run_id, model_revision, hardware, started, ended, input_tokens, output_tokens,
             peak_mb, artifact, status, seconds):
    from src.utils.compute_logger import ComputeRunRecord, append_run, load_runs

    rows = load_runs()
    cu = float(rows[-1]["cu_after"]) if rows else 0.0
    record = ComputeRunRecord(
        run_id=run_id,
        day="D26R",
        stage="local_gpu",
        model_revision=model_revision,
        hardware=hardware,
        started_at=started,
        ended_at=ended,
        gpu_hours=round(seconds / 3600, 6),
        input_tokens=int(input_tokens),
        output_tokens=int(output_tokens),
        tokens_per_second=round(input_tokens / seconds, 3) if seconds > 0 else 0.0,
        peak_vram_mb=int(peak_mb),
        cu_before=cu,
        cu_after=cu,
        cu_used=0.0,
        artifact_path=str(artifact).replace("\\", "/"),
        status=status,
    )
    append_run(record)


def export_inputs(rows=None):
    if LOCK.exists() or PREPARED.exists():
        raise ValueError("Run already prepared. Choose a new RAG_DEV_RUN.")
    _ensure_vendor()
    rows = d25.load_snapshot_dev() if rows is None else rows
    document = e2e.inference_document(rows)
    write(INFERENCE, document)
    write(INPUTS, dict(schema="round2-inputs-v1", requests_sha256=document["requests_sha256"], records=document["records"]))
    return document


def load_records():
    document = read(INPUTS)
    records = document["records"]
    if document.get("requests_sha256") != fingerprint(records):
        raise ValueError("Inference input hash mismatch")
    if any(set(record) != {"ngay_hoi", "cau_hoi"} for record in records):
        raise ValueError("Inference inputs must contain only question and date")
    return records


def _active(chunk, when):
    return e2e._active(chunk, when)


def _build_selection_requests(records, prepared, store, plans):
    requests = []
    for entry, plan in zip(prepared["contexts"], plans, strict=True):
        if not entry["candidates"] or plan.action != "answer" or not plan.needs_evidence:
            continue
        candidates = {cid: store.chunks[cid] for cid in entry["candidates"]}
        if any(row is None for row in candidates.values()):
            raise ValueError("Unknown prepared candidate")
        payload = e2e._selection_payload(plan, candidates)
        requests.append(
            dict(index=entry["index"], payload=payload, candidates=list(candidates))
        )
    return requests


def _legacy_generation_equivalent(legacy, current):
    keys = (
        "model",
        "revision",
        "seed",
        "context",
        "max_new_tokens",
        "parallel",
        "temperature",
        "precision",
        "kv",
        "gpu_layers",
        "runtime",
        "threads",
        "system",
        "task",
        "retrieval",
    )
    if any(legacy.get(key) != current.get(key) for key in keys):
        return False
    try:
        e2e.validate_protocol(current)
    except ValueError:
        return False
    return legacy == e2e.legacy_selection_protocol()


def prepare(records=None):
    _ensure_vendor()
    from src.rag.expansion import Expander
    from src.utils.check_e6a import encode
    from src.utils.check_reranker import validate as validate_rerank

    if LOCK.exists() or (ROOT / "prepare_manifest.json").exists():
        raise ValueError("Run already prepared. Choose a new RAG_DEV_RUN.")
    records = load_records() if records is None else records
    write(INPUTS, dict(schema="round2-inputs-v1", requests_sha256=fingerprint(records), records=records))
    with VectorStore() as store:
        plans = e2e.make_plans(records, QueryRouter(), store.change_dates)
        queries = sorted(
            {
                q
                for plan in plans
                if plan.action == "answer" and plan.needs_evidence and plan.applicable_date
                for q in (plan.query.original_query, plan.query.rewritten_query)
            }
        )
        started_dt = datetime.now(timezone.utc)
        started = started_dt.isoformat()
        t0 = time.perf_counter()
        vectors, encode_meta = encode(queries)
        encode_seconds = time.perf_counter() - t0
        ended = now()
        if queries:
            _log_gpu(
                started_dt.strftime("%Y%m%dT%H%M%SZ") + "-r2-bge",
                "@".join(["BAAI/bge-m3", "5617a9f61b028005a4858fdac845db406aefb181"]),
                "RTX3050-Laptop",
                started,
                ended,
                encode_meta.get("tokens", 0),
                0,
                encode_meta.get("peak_mib", 0),
                PREPARED,
                "round2_query_encode",
                encode_seconds,
            )
        store.encoder = vectors.__getitem__
        router = QueryRouter()
        plans_again = e2e.make_plans(records, router, store.change_dates)
        pools = {}
        exact_pools = {}
        pairs = []
        for index, plan in enumerate(plans_again):
            if plan.action != "answer" or not plan.needs_evidence or not plan.applicable_date:
                continue
            if plan.exact_lookup:
                exact_pools[index] = plan.retrieve(store, "E3", limit=25)
                continue
            hits = plan.retrieve(store, "E3", limit=25)
            pools[index] = hits
            for hit in hits:
                pairs.append((plan.query.original_query, hit.chunk["embedding_text"]))
        started_dt = datetime.now(timezone.utc)
        started = started_dt.isoformat()
        t0 = time.perf_counter()
        if pairs:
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
            logits = validate_rerank(report, pairs)
        else:
            report = dict(tokens=0, peak_mib=0)
            logits = []
        rerank_seconds = time.perf_counter() - t0
        ended = now()
        if pairs:
            _log_gpu(
                started_dt.strftime("%Y%m%dT%H%M%SZ") + "-r2-rerank",
                "BAAI/bge-reranker-v2-m3@953dc6f6f85a",
                "RTX3050-Laptop",
                started,
                ended,
                report.get("tokens", 0),
                0,
                report.get("peak_mib", 0),
                PREPARED,
                "round2_rerank",
                rerank_seconds,
            )
        cursor = 0
        expander = Expander.local(store)
        contexts = []
        for index, (record, plan) in enumerate(zip(records, plans_again, strict=True)):
            entry = dict(
                index=index,
                input_sha256=fingerprint(record),
                decision=e2e.plan_summary(plan),
                candidates=[],
                trace={},
            )
            if plan.action == "calculate" and plan.calculation:
                entry["trace"] = dict(branch="calculator")
            elif plan.exact_lookup and plan.needs_evidence:
                lookup = exact_pools.get(index)
                if lookup is not None and lookup.status == "found" and len(lookup.chunks) == 1:
                    row = lookup.chunks[0]
                    if store.chunks.get(row["chunk_id"]) != row or not _active(
                        row, plan.applicable_date
                    ):
                        raise ValueError("Invalid exact lookup candidate")
                    entry["candidates"] = [row["chunk_id"]]
                    entry["trace"] = dict(branch="exact_lookup", lookup_status="found")
                else:
                    entry["trace"] = dict(
                        branch="exact_lookup",
                        lookup_status=lookup.status if lookup else "missing",
                        lookup_reason=lookup.reason if lookup else "missing",
                        lookup_chunks=len(lookup.chunks) if lookup else 0,
                    )
            elif plan.action == "answer" and plan.needs_evidence and plan.applicable_date:
                hits = pools.get(index, [])
                scored = []
                if hits:
                    given = logits[cursor : cursor + len(hits)]
                    cursor += len(hits)
                    for pos, (hit, score) in enumerate(zip(hits, given, strict=True)):
                        scored.append(
                            replace(
                                hit,
                                score=float(score),
                                ranks={**hit.ranks, "E4": pos + 1},
                                scores={**hit.scores, "rerank": float(score)},
                            )
                        )
                scored = sorted(scored, key=lambda hit: -hit.score)
                seed = scored[:5]
                candidates, expansion_result, reason = selection_candidates(
                    plan, [h.chunk for h in seed], store, expander, router.manifest
                )
                if expansion_result is None:
                    entry["trace"] = dict(
                        branch="retrieve", lookup_reason=reason,
                        seed_ids=[hit.chunk["chunk_id"] for hit in seed],
                    )
                    contexts.append(entry)
                    continue
                entry["candidates"] = list(candidates)
                entry["trace"] = dict(
                    branch="retrieve",
                    lookup_reason=None if candidates else reason,
                    fused_candidates=len(hits),
                    reranked_seeds=len(seed),
                    seed_ids=[hit.chunk["chunk_id"] for hit in seed],
                    expanded_chunks=len(expansion_result.chunks),
                    expansion_tokens=expansion_result.tokens,
                    expansion_additions=len(expansion_result.additions),
                    candidate_count=len(candidates),
                )
            else:
                entry["trace"] = dict(branch="direct")
            contexts.append(entry)
        if cursor != len(logits):
            raise ValueError("Unused rerank scores")
        protocol = e2e.selection_protocol()
        prepared = dict(
            schema=e2e.PREPARED_SCHEMA,
            requests_sha256=fingerprint(records),
            protocol_sha256=e2e.protocol_digest(protocol),
            contexts=contexts,
        )
        write(PREPARED, prepared)

        requests = _build_selection_requests(records, prepared, store, plans_again)
        SELECTION.mkdir(parents=True, exist_ok=True)
        meta_spec = dict(
            protocol=protocol,
            protocol_sha256=e2e.protocol_digest(protocol),
            requests_sha256=fingerprint(records),
            prompt_sha256=hashlib.sha256(SELECTION_SYSTEM.encode()).hexdigest(),
            schema_version=e2e.SELECTION_SCHEMA_VERSION,
        )
        meta_path = SELECTION / "run.json"
        reused = {}
        old_files = {}
        old_records_same = False
        if OLD_SELECTION.exists() and (OLD_SELECTION / "run.json").exists():
            old_meta = read(OLD_SELECTION / "run.json")
            old_inference = read(OLD_E2E / "inference.json")
            old_records_same = old_inference.get("records") == records
            if old_records_same and _legacy_generation_equivalent(
                old_meta.get("protocol", {}), protocol
            ):
                for path in OLD_SELECTION.glob("[0-9][0-9][0-9].json"):
                    saved = read(path)
                    request_hash = saved.get("request_sha256")
                    if isinstance(request_hash, str):
                        old_files[request_hash] = saved
        for previous in [HISTORY / "selection", *sorted(ROOT.parent.glob("*/selection"))]:
            if previous == SELECTION or not (previous / "run.json").is_file():
                continue
            if read(previous / "run.json") != meta_spec:
                continue
            prior = [read(path) for path in sorted(previous.glob("[0-9][0-9][0-9].json"))]
            if previous.parent != HISTORY:
                if not (previous.parent / "prepare_manifest.json").is_file():
                    continue
                prior_manifest = read(previous.parent / "prepare_manifest.json")
                if prior_manifest.get("selection_sha256") != fingerprint(prior):
                    continue
            for saved in prior:
                old_files[saved["request_sha256"]] = saved
        cached = {}
        pending = []
        for request in requests:
            request_hash = fingerprint(request)
            path = SELECTION / f"{request['index']:03d}.json"
            if request_hash in old_files:
                saved = dict(old_files[request_hash])
                if saved.get("index") != request["index"]:
                    raise ValueError("Reused cache index mismatch")
                write(path, saved)
                cached[request["index"]] = saved
                reused[request["index"]] = "reused_legacy_effective_protocol_match"
                continue
            pending.append((request, request_hash, path))
        if pending:
            def run_one(call, request, request_hash, path):
                messages = e2e.selector_messages(request["payload"])
                schema = e2e.selector_schema(request["candidates"])
                result = call(messages, schema)
                saved = dict(
                    request_sha256=request_hash,
                    index=request["index"],
                    raw=result["raw"],
                    start=result["start"],
                    end=result["end"],
                    latency_s=result["latency_s"],
                    prompt_tokens=result["prompt_tokens"],
                    output_tokens=result["output_tokens"],
                    truncated=result["truncated"],
                )
                write(path, saved)
                return saved

            with e2e.selection_server(SELECTION) as call:
                with ThreadPoolExecutor(max_workers=e2e.BATCH) as pool:
                    futures = [
                        pool.submit(run_one, call, request, request_hash, path)
                        for request, request_hash, path in pending
                    ]
                    for future in as_completed(futures):
                        saved = future.result()
                        cached[saved["index"]] = saved
                prompts = sum(item["prompt_tokens"] for item in cached.values() if item["index"] not in reused)
                outputs = sum(item["output_tokens"] for item in cached.values() if item["index"] not in reused)
                starts = [item["start"] for item in cached.values() if item["index"] not in reused]
                ends = [item["end"] for item in cached.values() if item["index"] not in reused]
                seconds = sum(item["latency_s"] for item in cached.values() if item["index"] not in reused)
                _log_gpu(
                    datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-r2-select",
                    f"{dev_generate.MODEL}@{dev_generate.REVISION[:12]}",
                    "RTX3050-Laptop",
                    min(starts),
                    max(ends),
                    prompts,
                    outputs,
                    0,
                    OUTPUTS,
                    "round2_selection_generation",
                    seconds,
                )
        write(meta_path, meta_spec)
        manifest = dict(
            generated_at=now(),
            schema="round2-prepare-v1",
            requests_sha256=fingerprint(records),
            protocol_sha256=e2e.protocol_digest(protocol),
            prepared_sha256=fingerprint(prepared),
            selection_sha256=fingerprint([cached[i] for i in sorted(cached)]),
            selection_requests=len(requests),
            reused_count=len(reused),
            generated_count=len(pending),
            reused=reused,
            contexts=len(contexts),
            candidates_total=sum(len(entry["candidates"]) for entry in contexts),
        )
        write(ROOT / "prepare_manifest.json", manifest)
        return manifest


def _validate_cache(requests, cached):
    expected = {req["index"]: fingerprint(req) for req in requests}
    if len(expected) != len(requests) or set(expected) != set(cached):
        raise ValueError("Selection cache index mismatch")
    for index, saved in cached.items():
        if saved.get("index") != index or saved.get("request_sha256") != expected[index]:
            raise ValueError(f"Selection request changed at index {index}")
    return fingerprint([cached[i] for i in sorted(cached)])


def _cached_selection(records, prepared, store):
    meta = read(SELECTION / "run.json")
    protocol = e2e.selection_protocol()
    expected = dict(
        protocol=protocol,
        protocol_sha256=e2e.protocol_digest(protocol),
        requests_sha256=fingerprint(records),
        prompt_sha256=hashlib.sha256(SELECTION_SYSTEM.encode()).hexdigest(),
        schema_version=e2e.SELECTION_SCHEMA_VERSION,
    )
    if meta != expected:
        raise ValueError("Selection protocol or inputs changed")
    cached = {}
    for path in SELECTION.glob("[0-9][0-9][0-9].json"):
        saved = read(path)
        index = saved.get("index")
        if type(index) is not int or path.stem != f"{index:03d}" or index in cached:
            raise ValueError("Unexpected selection cache entry")
        cached[index] = saved
    e2e.validate_prepared_document(prepared, records)
    plans = e2e.make_plans(records, QueryRouter(), store.change_dates)
    for entry, plan in zip(prepared["contexts"], plans, strict=True):
        if entry["decision"] != e2e.plan_summary(plan):
            raise ValueError("Routing changed since preparation")
    requests = _build_selection_requests(records, prepared, store, plans)
    selection_hash = _validate_cache(requests, cached)
    manifest = read(ROOT / "prepare_manifest.json")
    if (
        manifest.get("prepared_sha256") != fingerprint(prepared)
        or manifest.get("selection_sha256") != selection_hash
        or manifest.get("requests_sha256") != fingerprint(records)
        or manifest.get("protocol_sha256") != e2e.protocol_digest(protocol)
    ):
        raise ValueError("Preparation or selection fingerprint mismatch")
    return cached


def _response_for_plan(plan, action, reason, **extra):
    return Response(
        action=action,
        reason_code=reason,
        applicable_date=plan.applicable_date,
        query_date=plan.timing.query_date,
        event_date=plan.timing.event_date,
        event_start=plan.timing.event_start,
        event_end=plan.timing.event_end,
        periods=tuple((p.start, p.end) for p in plan.timing.periods),
        excluded_topics=plan.excluded_topics,
        scope_note=extra.pop("scope_note", ""),
        missing_facts=extra.pop("missing_facts", plan.missing_facts),
        excluded_domains=plan.excluded_domains,
        **extra,
    )


def arm_run_id(arm, protocol, records):
    return f"{RUN_NAME}-{arm}-{e2e.protocol_digest(protocol)[:12]}-{fingerprint(records)[:12]}"


def _locked_full(records, prepared):
    """One immutable pair is used by run, arms, grade and report."""
    outputs, lock = read(OUTPUTS), read(LOCK)
    protocol = e2e.selection_protocol()
    e2e.validate_output_lock(records, outputs, lock, protocol=protocol, prepared=prepared)
    if (lock["run_id"] != arm_run_id("R4", protocol, records)
            or lock.get("manifest_sha256") != fingerprint(read(ROOT / "prepare_manifest.json"))):
        raise ValueError("R4 run or manifest changed")
    return outputs, lock


def run_full(records=None):
    """Execute the R4 pipeline from locked prepared contexts and selection cache."""
    from src.rag.baseline import Selection
    from src.rag.expansion import Expander

    _ensure_vendor()
    records = load_records() if records is None else records
    prepared = read(PREPARED)
    protocol = e2e.selection_protocol()
    with VectorStore() as store:
        cached = _cached_selection(records, prepared, store)
        if LOCK.exists() or OUTPUTS.exists():
            return _locked_full(records, prepared)
        expander = Expander.local(store)
        outputs, _ = e2e.run_prepared(
            None,
            prepared,
            store,
            expander,
            records=records,
            generate_cached=lambda entry: dict(cached[entry["index"]]),
            selection_parser=lambda raw: Selection.model_validate_json(raw).chunk_id,
            concurrency=1,
            protocol=protocol,
        )
        lock = e2e.lock_outputs(
            records, outputs, protocol, run_id=arm_run_id("R4", protocol, records)
        )
        lock["prepared_sha256"] = fingerprint(prepared)
        lock["manifest_sha256"] = fingerprint(read(ROOT / "prepare_manifest.json"))
        write(OUTPUTS, outputs)
        write(LOCK, lock)
    return outputs, lock


def _old_plan(record, decision):
    fact_values = {}
    for name, value in (decision.get("facts") or {}).items():
        if name in {"applicable_date", "event_date", "event_start", "event_end"}:
            fact_values[name] = date.fromisoformat(value)
        elif name in {"hourly_wage", "hours", "average_salary_6_months"}:
            fact_values[name] = Decimal(value)
        elif name in {"night", "prior_daytime_overtime", "eligible"}:
            fact_values[name] = value == "True"
        elif name in {
            "credited_months",
            "category",
            "seniority_days",
            "completed_years",
            "net_months",
            "work_region",
            "tenure_months",
            "salary_vnd",
            "contract_type",
            "worker_group",
            "termination_ground",
        }:
            if name in {"credited_months", "seniority_days", "completed_years", "net_months", "work_region", "tenure_months", "salary_vnd"}:
                fact_values[name] = int(value)
            else:
                fact_values[name] = value
    facts = Facts(**fact_values)
    when = date.fromisoformat(decision["applicable_date"]) if decision.get("applicable_date") else None
    timing = SimpleNamespace(
        query_date=date.fromisoformat(record["ngay_hoi"]),
        event_date=facts.event_date,
        event_start=facts.event_start,
        event_end=facts.event_end,
        periods=(),
    )
    plan = SimpleNamespace(
        applicable_date=when,
        timing=timing,
        query=rewrite(record["cau_hoi"]),
        facts=facts,
        topics=tuple(decision.get("topics", [])),
        excluded_topics=(),
        excluded_domains=tuple(decision.get("excluded_domains", [])),
        missing_facts=tuple(decision.get("missing_facts", [])),
        calculation=decision.get("calculation"),
        action=decision.get("action"),
        needs_evidence=bool(decision.get("needs_evidence")),
    )
    plan.filters = {}
    return plan


def _legacy_verify(store, expander, plan, row, candidates):
    verifier = Baseline(store, expander, None).verifier
    quote = row["verbatim_text"].strip()
    cite = Citation(chunk_id=row["chunk_id"], doc_number=row["doc_number"], quote=quote)
    claim = Claim(
        claim_id="c1",
        claim_text=quote,
        evidence_version_ids=(row["version_id"],),
        citations=(cite,),
    )
    when = plan.applicable_date
    result = verifier.check(
        claim,
        candidates,
        when,
        question=plan.query.original_query,
        facts=plan.facts,
    )
    if result.verdict != "supported":
        return False, result.reason_code, result
    extra = expander.expand(
        [Hit(row, 1.0, {}, {})], when, max_hops=1, budget=1200, **plan.filters
    )
    if (
        extra.skipped
        or extra.reading_links
        or extra.deferred
        or any(
            addition.relation in {"exception", "condition", "transitional", "parent"}
            for addition in extra.additions
        )
    ):
        result = verifier.check(
            claim,
            candidates,
            when,
            question=plan.query.original_query,
            facts=plan.facts,
            missing_exception=True,
        )
        return False, result.reason_code, result
    if quote.endswith((":", ";")):
        return False, "incomplete_provision", result
    return True, result.reason_code, result


def _direct_output(plan, response, branch="direct"):
    body = response.user_reply or response.clarification or plan.reason
    return dict(
        branch=branch,
        text=e2e._output_text(response.action, body),
        truncated=False,
        latency_s=0.0,
        prompt_tokens=0,
        output_tokens=0,
        meta=dict(reason_code=response.reason_code),
    )


def _new_plan_response(plan, action, reason, *, claims=(), calculation=None, **extra):
    scope = extra.pop("scope_note", "")
    response = Response(
        action=action,
        reason_code=reason,
        applicable_date=plan.applicable_date,
        query_date=plan.timing.query_date,
        event_date=plan.timing.event_date,
        event_start=plan.timing.event_start,
        event_end=plan.timing.event_end,
        periods=tuple((p.start, p.end) for p in plan.timing.periods),
        excluded_topics=plan.excluded_topics,
        scope_note=scope,
        missing_facts=extra.pop("missing_facts", plan.missing_facts),
        excluded_domains=plan.excluded_domains,
        claims=claims,
        calculation=calculation,
        **extra,
    )
    return response


def build_arms(records=None):
    from src.rag.baseline import Selection
    from src.rag.expansion import Expander

    _ensure_vendor()
    records = load_records() if records is None else records
    if any((ARMS / name / "marks_bound.json").exists() for name in ("R1", "R2", "R3", "R4")):
        raise ValueError("This run has already been reviewed")
    ARMS.mkdir(parents=True, exist_ok=True)
    prepared = read(PREPARED)
    old_prepared = read(OLD_E2E / "prepared.json")
    old_outputs = read(OLD_E2E / "outputs.json")
    old_inference = read(OLD_E2E / "inference.json")
    if old_inference["records"] != records:
        raise ValueError("Historical E2E inputs differ from round2 inputs")

    with VectorStore() as store:
        expander = Expander.local(store)
        cached = _cached_selection(records, prepared, store)
        r4, _ = _locked_full(records, prepared)
        baseline = Baseline(store, expander, None)
        plans = e2e.make_plans(records, QueryRouter(), store.change_dates)
        old_plans = [
            _old_plan(record, context["decision"])
            for record, context in zip(records, old_prepared["contexts"], strict=True)
        ]
        protocol = e2e.selection_protocol()

        # R1: new router + natural direct responses, legacy single-evidence verifier
        # and legacy calculator/fact extraction (calculate rows remain clarify).
        r1 = []
        for index, (record, plan, entry) in enumerate(zip(records, plans, prepared["contexts"], strict=True)):
            latency = 0.0
            prompt_tokens = output_tokens = 0
            truncated = False
            branch = "direct"
            meta = dict(index=index, input_sha256=fingerprint(record))
            if plan.action == "calculate" and plan.calculation:
                missing = ["credited_months", "category", "seniority_days"] if plan.calculation == "annual_leave" else ["eligible", "net_months", "average_salary_6_months"]
                response = _new_plan_response(
                    plan,
                    "clarify",
                    "missing_calculation_inputs",
                    missing_facts=tuple(missing),
                )
                body = response.user_reply
                text = e2e._output_text("clarify", body)
                meta["reason_code"] = "missing_calculation_inputs"
            elif plan.action == "answer" and plan.needs_evidence and entry["candidates"]:
                branch = "retrieval_generation_verifier"
                selection_data = cached[index]
                prompt_tokens = selection_data["prompt_tokens"]
                output_tokens = selection_data["output_tokens"]
                truncated = selection_data["truncated"]
                latency = selection_data["latency_s"]
                try:
                    cid = Selection.model_validate_json(selection_data["raw"]).chunk_id
                except Exception:
                    cid = None
                if cid is None or cid == "NONE" or cid not in entry["candidates"]:
                    reason = "invalid_output" if cid is None else "insufficient_evidence" if cid == "NONE" else "not_retrieved"
                    response = _new_plan_response(plan, "abstain", reason)
                    text = e2e._output_text("abstain", response.user_reply)
                    meta["reason_code"] = reason
                else:
                    row = store.chunks[cid]
                    candidates = {key: store.chunks[key] for key in entry["candidates"]}
                    ok, reason, checked = _legacy_verify(store, expander, plan, row, candidates)
                    meta["selected_chunk"] = cid
                    meta["reason_code"] = reason
                    if ok:
                        response = _new_plan_response(
                            plan,
                            "answer",
                            reason,
                            claims=(checked,),
                            source_url=row["source_url"],
                        )
                        text = e2e._output_text("answer", response.user_reply)
                    else:
                        response = _new_plan_response(plan, "abstain", reason)
                        text = e2e._output_text("abstain", response.user_reply)
            elif plan.action == "answer" and plan.needs_evidence and not entry["candidates"]:
                branch = "exact_lookup"
                trace = entry.get("trace", {})
                reason = trace.get("lookup_reason") or plan.reason
                action = "clarify" if trace.get("lookup_status") == "clarify" else "abstain"
                response = _new_plan_response(plan, action, reason)
                text = e2e._output_text(action, response.user_reply)
                meta["reason_code"] = reason
            else:
                response = _new_plan_response(
                    plan,
                    plan.action,
                    plan.reason,
                    scope_note=baseline.scope_note(plan),
                )
                text = e2e._output_text(plan.action, response.user_reply)
                meta["reason_code"] = plan.reason
            r1.append(
                dict(
                    index=index,
                    input_sha256=fingerprint(record),
                    text=text,
                    truncated=truncated,
                    latency_s=latency,
                    prompt_tokens=prompt_tokens,
                    output_tokens=output_tokens,
                    branch=branch,
                    meta=meta,
                )
            )
        r1_lock = e2e.lock_outputs(
            records, r1, protocol, run_id=arm_run_id("R1", protocol, records)
        )
        r1_lock["prepared_sha256"] = fingerprint(prepared)
        write(ARMS / "R1" / "outputs.json", r1)
        write(ARMS / "R1" / "lock.json", r1_lock)

        # R2: legacy router/direct/calculator + new multi-evidence verifier on old selected chunks.
        r2 = []
        for index, (record, old_output, old_context, old_plan) in enumerate(
            zip(records, old_outputs, old_prepared["contexts"], old_plans, strict=True)
        ):
            out = dict(old_output)
            if old_output["branch"] == "retrieval_generation_verifier":
                cid = old_output.get("meta", {}).get("selected_chunk")
                if cid and old_context["candidates"] and cid in old_context["candidates"]:
                    row = store.chunks[cid]
                    candidates = {key: store.chunks[key] for key in old_context["candidates"]}
                    verified = verify_evidence(
                        row,
                        candidates,
                        old_plan,
                        store,
                        baseline.verifier,
                        expander,
                        baseline.calculator.gate,
                        baseline.router.manifest,
                        question=record["cau_hoi"],
                        facts=old_plan.facts,
                    )
                    meta = dict(old_output.get("meta", {}))
                    meta["reason_code"] = verified.reason_code
                    meta["level"] = verified.level
                    if verified.ok:
                        claims_text = "\n".join(claim.claim_text for claim in verified.claims)
                        scope = baseline.scope_note(old_plan)
                        body = claims_text + ("\n" + scope if scope else "")
                        out.update(
                            text=e2e._output_text("answer", body),
                            truncated=bool(old_output.get("truncated")),
                            meta=meta,
                        )
                        meta["evidence_version_ids"] = [
                            vid for claim in verified.claims for vid in claim.evidence_version_ids
                        ]
                        meta["citation_chunks"] = list(dict.fromkeys(
                            cite.chunk_id for claim in verified.claims for cite in claim.citations
                        ))
                        meta["evidence_relations"] = sorted({node.relation for node in verified.nodes})
                    else:
                        out.update(
                            text=e2e._output_text("abstain", verified.reason_code),
                            meta=meta,
                        )
            r2.append(
                dict(
                    index=index,
                    input_sha256=fingerprint(record),
                    text=out["text"],
                    truncated=bool(out.get("truncated")),
                    latency_s=float(out.get("latency_s", 0.0)),
                    prompt_tokens=int(out.get("prompt_tokens", 0)),
                    output_tokens=int(out.get("output_tokens", 0)),
                    branch=out.get("branch", "direct"),
                    meta=out.get("meta", {}),
                )
            )
        r2_lock = e2e.lock_outputs(
            records, r2, protocol, run_id=arm_run_id("R2", protocol, records)
        )
        r2_lock["prepared_sha256"] = fingerprint(old_prepared)
        write(ARMS / "R2" / "outputs.json", r2)
        write(ARMS / "R2" / "lock.json", r2_lock)

        # R3: legacy pipeline plus repaired calculator/fact extraction only on the
        # calculation rows that require the new extraction; other outputs stay R0.
        r3 = []
        for index, (record, old_output, plan) in enumerate(
            zip(records, old_outputs, plans, strict=True)
        ):
            if plan.action == "calculate" and plan.calculation:
                try:
                    result = baseline.calculator.calculate(
                        plan.calculation,
                        plan.facts,
                        plan.applicable_date,
                        query_date=plan.timing.query_date,
                    )
                except (CalculatorRefusal, ValueError) as exc:
                    reason = getattr(exc, "reason_code", "invalid_calculation_inputs")
                    response = _new_plan_response(plan, "abstain", reason)
                    out = dict(
                        branch="calculator",
                        text=e2e._output_text("abstain", response.user_reply),
                        meta=dict(reason_code=reason),
                    )
                else:
                    response = _new_plan_response(
                        plan,
                        "calculate",
                        "calculated_" + result.rule_id,
                        calculation=result,
                    )
                    out = dict(
                        branch="calculator",
                        text=e2e._output_text("calculate", response.user_reply),
                        meta=dict(
                            reason_code="calculated_" + result.rule_id,
                            rule_id=result.rule_id,
                            result=result.result,
                            basis_ids=list(result.legal_basis_ids),
                            citation_chunks=[b.chunk_id for b in result.basis],
                        ),
                    )
                r3.append(
                    dict(
                        index=index,
                        input_sha256=fingerprint(record),
                        text=out["text"],
                        truncated=False,
                        latency_s=0.0,
                        prompt_tokens=0,
                        output_tokens=0,
                        branch=out["branch"],
                        meta=out["meta"],
                    )
                )
            else:
                r3.append(
                    dict(
                        index=index,
                        input_sha256=fingerprint(record),
                        text=old_output["text"],
                        truncated=bool(old_output.get("truncated")),
                        latency_s=float(old_output.get("latency_s", 0.0)),
                        prompt_tokens=int(old_output.get("prompt_tokens", 0)),
                        output_tokens=int(old_output.get("output_tokens", 0)),
                        branch=old_output.get("branch", "direct"),
                        meta=old_output.get("meta", {}),
                    )
                )
        r3_lock = e2e.lock_outputs(
            records, r3, protocol, run_id=arm_run_id("R3", protocol, records)
        )
        r3_lock["prepared_sha256"] = fingerprint(old_prepared)
        write(ARMS / "R3" / "outputs.json", r3)
        write(ARMS / "R3" / "lock.json", r3_lock)

    return dict(R1=len(r1), R2=len(r2), R3=len(r3), R4=len(r4))


def _citation_versions(output, chunks):
    meta = output.get("meta", {})
    versions = list(meta.get("evidence_version_ids") or [])
    if not versions and meta.get("selected_chunk"):
        chunk = chunks.get(meta["selected_chunk"])
        if chunk:
            versions = [chunk["version_id"]]
    if not versions and meta.get("basis_ids"):
        versions = list(meta["basis_ids"])
    return sorted(set(versions))


def _intact_sources(output, chunks, when, as_of, manifest):
    """Check referenced source identity and effective date, not semantic entailment."""
    meta = output["meta"]
    ids = meta.get("citation_chunks")
    if ids is None and meta.get("selected_chunk"):
        ids = [meta["selected_chunk"]]
    if not ids or not when:
        return False
    docs = {doc.doc_number: doc for doc in manifest.get_effective_documents(when)}
    versions = set()
    for cid in ids:
        chunk = chunks.get(cid)
        if not chunk or chunk["chunk_id"] != cid or not _active(chunk, when):
            return False
        doc = docs.get(chunk["doc_number"])
        if (
            not doc
            or doc.official_source_url != chunk["source_url"]
            or doc.is_stale(as_of, manifest.stale_after_days)
            or doc.last_verified_at.isoformat() != chunk["last_verified_at"]
            or hashlib.sha256(chunk["verbatim_text"].encode()).hexdigest() != chunk["content_hash"]
        ):
            return False
        versions.add(chunk["version_id"])
    return versions == set(_citation_versions(output, chunks))


def _arm_metrics(rows, outputs, outcomes, summary, plans, chunks):
    n = len(rows)
    answer_outputs = 0
    verified_answers = 0
    intact = 0
    manifest = load_legal_manifest()
    selector_times = [
        x["meta"]["selector_latency_s"]
        for x in outputs
        if x["meta"].get("selector_latency_s") is not None
    ]
    required_answer_outputs = 0
    complete_required_outputs = 0
    all_required_rows = 0
    all_required_covered = 0
    for row, output, plan in zip(rows, outputs, plans, strict=True):
        action, _ = evaluator.parse(output["text"])
        if action in evaluator.ANSWERS:
            answer_outputs += 1
            applied = plan["applicable_date"]
            intact += _intact_sources(
                output,
                chunks,
                date.fromisoformat(applied) if applied else None,
                date.fromisoformat(row["query_date"]),
                manifest,
            )
            reason = output.get("meta", {}).get("reason_code", "")
            if isinstance(reason, str) and reason.startswith("verified_"):
                verified_answers += 1
            sets = row.get("required_evidence_sets") or []
            if sets:
                required_answer_outputs += 1
                versions = set(_citation_versions(output, chunks))
                if any(set(group).issubset(versions) for group in sets):
                    complete_required_outputs += 1
        sets = row.get("required_evidence_sets") or []
        if sets:
            all_required_rows += 1
            versions = set(_citation_versions(output, chunks))
            if action in evaluator.ANSWERS and any(set(group).issubset(versions) for group in sets):
                all_required_covered += 1
    calc_rows = [i for i, row in enumerate(rows) if row["expected_action"] == "calculate"]
    calc_correct = 0
    for index in calc_rows:
        row = rows[index]
        output = outputs[index]
        action, _ = evaluator.parse(output["text"])
        expected_result = (row.get("expected_calculation") or {}).get("expected_result")
        actual = output.get("meta", {}).get("result")
        if (
            action == "calculate"
            and expected_result is not None
            and str(actual) == str(expected_result)
        ):
            calc_correct += 1
    clarify_indices = [i for i, row in enumerate(rows) if row["expected_action"] == "clarify"]
    clarify_correct = sum(
        1 for i in clarify_indices if outcomes[i].predicted == "clarify" and outcomes[i].correct
    )
    router_action = sum(
        1 for row, plan in zip(rows, plans, strict=True) if plan["action"] == row["expected_action"]
    )
    router_date = sum(
        1
        for row, plan in zip(rows, plans, strict=True)
        if plan["applicable_date"] == row["applicable_date"]
    )
    router_evidence = sum(
        1
        for row, plan in zip(rows, plans, strict=True)
        if plan["needs_evidence"] == (row["expected_action"] in evaluator.ANSWERS)
    )
    return dict(
        n=n,
        overall_success=summary["successes"] / n,
        successes=summary["successes"],
        action_accuracy=summary["action_accuracy"],
        answer_coverage=summary["answer_coverage"],
        answer_correctness=summary["answer_correctness"],
        answer_risk=summary["answer_risk"],
        false_refusal_rate=summary["false_refusal_rate"],
        abstention_rate=sum(o.predicted == "abstain" for o in outcomes) / n,
        clarification_quality=(clarify_correct / len(clarify_indices) if clarify_indices else None),
        clarification_matches=clarify_correct,
        clarification_total=len(clarify_indices),
        calculator_accuracy=(calc_correct / len(calc_rows) if calc_rows else None),
        calculator_correct=calc_correct,
        calculator_total=len(calc_rows),
        router_action_accuracy=router_action / n,
        router_temporal_accuracy=router_date / n,
        router_evidence_accuracy=router_evidence / n,
        answer_outputs=answer_outputs,
        verified_answer_outputs=verified_answers,
        source_integrity_count=intact,
        source_integrity_rate=intact / answer_outputs if answer_outputs else None,
        complete_required_outputs=complete_required_outputs,
        required_answer_outputs=required_answer_outputs,
        evidence_completeness_on_answers=(
            complete_required_outputs / required_answer_outputs if required_answer_outputs else None
        ),
        evidence_completeness_all_required=(
            all_required_covered / all_required_rows if all_required_rows else None
        ),
        prompt_tokens=summary.get("prompt_tokens"),
        output_tokens=summary.get("output_tokens"),
        selector_latency=evaluator.latency(selector_times) if selector_times else None,
        end_to_end_latency=None,
        truncated=summary.get("truncated"),
        invalid=summary.get("invalid"),
    )


def _transitions(left, right):
    table = Counter()
    for a, b in zip(left, right, strict=True):
        key = (
            "both_correct"
            if a.success and b.success
            else "before_correct_after_wrong"
            if a.success
            else "before_wrong_after_correct"
            if b.success
            else "both_wrong"
        )
        table[key] += 1
    return dict(table)


def _review_key(row, output):
    return "|".join((row["sample_id"], output["input_sha256"], d25.output_hash(output)))


def review_sheet():
    """Deduplicate only identical input/output pairs across validated, locked arms."""
    records = load_records()
    prepared = read(PREPARED)
    protocol = e2e.selection_protocol()
    old = read(OLD_E2E / "prepared.json")
    verified = {}
    locks = {}
    for arm in ("R1", "R2", "R3", "R4"):
        if arm == "R4":
            outputs, lock = _locked_full(records, prepared)
        else:
            outputs = read(ARMS / arm / "outputs.json")
            lock = read(ARMS / arm / "lock.json")
        if lock["run_id"] != arm_run_id(arm, protocol, records):
            raise ValueError("Review run mismatch")
        e2e.validate_output_lock(
            records,
            outputs,
            lock,
            protocol=protocol,
            prepared=prepared if arm in {"R1", "R4"} else old,
        )
        locks[arm] = fingerprint(lock)
        verified[arm] = outputs
    rows = d25.load_dev_rows()
    if e2e.inference_records(rows) != records:
        raise ValueError("Dev questions changed")
    items = {}
    for arm, outputs in verified.items():
        for row, prediction in zip(rows, outputs, strict=True):
            key = _review_key(row, prediction)
            item = items.setdefault(
                key,
                dict(
                    sample_id=row["sample_id"],
                    question=row["query_text"],
                    reference=row["reference_answer"],
                    expected=row["expected_action"],
                    output=prediction["text"],
                    truncated=prediction["truncated"],
                    arms=[],
                ),
            )
            item["arms"].append(arm)
    return dict(run=RUN_NAME, locks=locks, items=items)


def _validated_reviews(sheet, reviews):
    if reviews.get("sheet_sha256") != fingerprint(sheet):
        raise ValueError("Review sheet or run changed")
    if set(reviews.get("marks", {})) != set(sheet["items"]):
        raise ValueError("Missing or obsolete reviews")
    if not reviews.get("reviewer"):
        raise ValueError("Missing AI reviewer")
    for mark in reviews["marks"].values():
        d25.flags(mark)
    return reviews["marks"]


def _write_review_and_score(arm, rows, outputs, lock, prepared_doc, protocol, ai_marks, reviewer):
    records = e2e.inference_records(rows)
    inference_doc = e2e.inference_document(rows)
    plain = {}
    provenance = {}
    for row, prediction in zip(rows, outputs, strict=True):
        sid = row["sample_id"]
        key = _review_key(row, prediction)
        plain[sid] = ai_marks[key]
        provenance[sid] = reviewer
        # Evaluator requires correct non-answer marks to have delivered=False.
        if plain[sid] in {"A", "C"}:
            expected = row["expected_action"]
            action, body = evaluator.parse(prediction["text"])
            if action != expected or not body:
                raise ValueError(f"Review mark inconsistent with action for {arm} {sid}")
    approval = e2e.create_e2e_review_record(
        rows,
        inference_doc,
        outputs,
        plain,
        reviewer=reviewer,
        reviewer_type="ai",
        human_approved=0,
        protocol=protocol,
        run_id=lock["run_id"],
        lock=lock,
        prepared=prepared_doc,
    )
    bound = e2e.bind_e2e_marks(
        rows,
        inference_doc,
        outputs,
        approval,
        lock=lock,
        prepared=prepared_doc,
    )
    target = ARMS / arm / "marks_bound.json"
    if target.exists() and read(target) != bound:
        raise ValueError("Refusing to overwrite existing review. Choose another RAG_DEV_RUN.")
    write(target, bound)
    write(ARMS / arm / "marks_provenance.json", provenance)
    outcomes = e2e.score_locked(
        rows,
        inference_doc,
        outputs,
        lock,
        bound,
        records=records,
        prepared=prepared_doc,
    )
    summary = evaluator.summarize(outcomes)
    summary.update(
        prompt_tokens=sum(output.get("prompt_tokens", 0) for output in outputs),
        output_tokens=sum(output.get("output_tokens", 0) for output in outputs),
        max_prompt_tokens=max(output.get("prompt_tokens", 0) for output in outputs),
        truncated=sum(bool(output.get("truncated")) for output in outputs),
        marks=dict(Counter(plain[row["sample_id"]] for row in rows)),
    )
    return outcomes, summary, bound, provenance


def grade():
    rows = d25.load_snapshot_dev()
    records = e2e.inference_records(rows)
    inference = read(INFERENCE)
    if inference.get("records") != records:
        raise ValueError("Inference document does not match Dev inputs")
    with VectorStore() as store:
        chunks = store.chunks
        protocol = e2e.selection_protocol()
        old_prepared = read(OLD_E2E / "prepared.json")
        old_outputs = read(OLD_E2E / "outputs.json")
        old_lock = read(OLD_E2E / "lock.json")
        old_marks = read(OLD_E2E / "marks_bound.json")
        old_inference = read(OLD_E2E / "inference.json")
        # R0 historical baseline, verified with its original hashes.
        old_outcomes = e2e.score_locked(
            rows,
            old_inference,
            old_outputs,
            old_lock,
            old_marks,
            records=records,
            prepared=old_prepared,
        )
        old_summary = evaluator.summarize(old_outcomes)
        old_summary.update(
            prompt_tokens=sum(o.get("prompt_tokens", 0) for o in old_outputs),
            output_tokens=sum(o.get("output_tokens", 0) for o in old_outputs),
            max_prompt_tokens=max(o.get("prompt_tokens", 0) for o in old_outputs),
            truncated=sum(bool(o.get("truncated")) for o in old_outputs),
            marks=dict(Counter(old_marks["marks"][row["sample_id"]]["mark"] for row in rows)),
        )
        old_plans = [
            dict(
                action=context["decision"].get("action"),
                applicable_date=context["decision"].get("applicable_date"),
                needs_evidence=context["decision"].get("needs_evidence"),
            )
            for context in old_prepared["contexts"]
        ]
        new_prepared = read(PREPARED)
        _cached_selection(records, new_prepared, store)
        new_plans_objects = e2e.make_plans(records, QueryRouter(), store.change_dates)
        new_plans = [
            dict(
                action=plan.action,
                applicable_date=plan.applicable_date.isoformat() if plan.applicable_date else None,
                needs_evidence=plan.needs_evidence,
            )
            for plan in new_plans_objects
        ]
        reviews = read(GRADING / "ai_marks.json")
        ai_marks = _validated_reviews(review_sheet(), reviews)
        arm_data = {}
        R0 = dict(
            outputs=old_outputs,
            lock=old_lock,
            prepared=old_prepared,
            plans=old_plans,
            outcomes=old_outcomes,
            summary=old_summary,
            marks=old_marks,
            provenance={row["sample_id"]: "old_verified_legacy_v1" for row in rows},
        )
        arm_data["R0"] = R0
        for arm in ("R1", "R2", "R3", "R4"):
            if arm == "R4":
                outputs, lock = _locked_full(records, new_prepared)
            else:
                outputs = read(ARMS / arm / "outputs.json")
                lock = read(ARMS / arm / "lock.json")
            if lock["run_id"] != arm_run_id(arm, protocol, records):
                raise ValueError("Unexpected arm or run ID")
            prepared_doc = new_prepared if arm in {"R1", "R4"} else old_prepared
            plans = new_plans if arm in {"R1", "R4"} else old_plans
            e2e.validate_output_lock(
                records,
                outputs,
                lock,
                protocol=protocol,
                prepared=prepared_doc,
            )
            outcomes, summary, bound, provenance = _write_review_and_score(
                arm,
                rows,
                outputs,
                lock,
                prepared_doc,
                protocol,
                ai_marks,
                reviews["reviewer"],
            )
            arm_data[arm] = dict(
                outputs=outputs,
                lock=lock,
                prepared=prepared_doc,
                plans=plans,
                outcomes=outcomes,
                summary=summary,
                marks=bound,
                provenance=provenance,
            )
        metrics = {
            arm: _arm_metrics(
                rows,
                data["outputs"],
                data["outcomes"],
                data["summary"],
                data["plans"],
                chunks,
            )
            for arm, data in arm_data.items()
        }
        pairs = {}
        names = ["R0", "R1", "R2", "R3", "R4"]
        for left, right in (
            ("R0", "R1"),
            ("R0", "R2"),
            ("R0", "R3"),
            ("R0", "R4"),
            ("R1", "R2"),
            ("R1", "R3"),
            ("R1", "R4"),
            ("R2", "R3"),
            ("R2", "R4"),
            ("R3", "R4"),
        ):
            pairs[f"{right}_minus_{left}"] = dict(
                delta=metrics[right]["overall_success"] - metrics[left]["overall_success"],
                paired_bootstrap=evaluator.paired_bootstrap(
                    arm_data[left]["outcomes"], arm_data[right]["outcomes"]
                ),
                transitions=_transitions(
                    arm_data[left]["outcomes"], arm_data[right]["outcomes"]
                ),
            )
        # paired bootstrap over all metrics is reported for key contrasts.
        paired_metrics = {}
        for left, right in (
            ("R0", "R1"),
            ("R0", "R2"),
            ("R0", "R3"),
            ("R0", "R4"),
            ("R3", "R4"),
            ("R2", "R4"),
        ):
            paired_metrics[f"{right}_minus_{left}"] = evaluator.paired_bootstrap(
                arm_data[left]["outcomes"], arm_data[right]["outcomes"]
            )
        report = dict(
            schema="round2-ablation-v2",
            reviews_sha256=fingerprint(reviews),
            generated_at=now(),
            n=len(rows),
            arms={
                arm: dict(
                    metrics=metrics[arm],
                    lock=dict(
                        schema=arm_data[arm]["lock"].get("schema"),
                        run_id=arm_data[arm]["lock"].get("run_id"),
                        outputs_sha256=arm_data[arm]["lock"].get("outputs_sha256"),
                        protocol_sha256=arm_data[arm]["lock"].get("protocol_sha256"),
                    ),
                    reviewer=dict(
                        name=arm_data[arm]["marks"].get("reviewer", "unknown"),
                        human_approved=arm_data[arm]["marks"].get("human_approved", 0),
                        reviewer_type=arm_data[arm]["marks"].get("reviewer_type", "legacy"),
                    ),
                    marks=arm_data[arm]["summary"].get("marks"),
                    provenance=dict(Counter(arm_data[arm]["provenance"].values())),
                )
                for arm in names
            },
            contrasts=pairs,
            paired_metrics=paired_metrics,
            protocol_validation=dict(
                expected_new_protocol_sha256=e2e.protocol_digest(protocol),
                expected_legacy_protocol_matches=True,
                shared_parameters={
                    arm: e2e.shared_protocol(
                        arm_data[arm]["lock"]["protocol"]
                    )
                    for arm in names
                },
                note=(
                    "R0 historical lock v1 validated with full legacy selection protocol. "
                    "R1-R4 branch locks v2 validated against the full extended selection "
                    "protocol (system/task/retrieval/model/tokenizer/seed/context/batch/"
                    "generation/prompt/schema) and compared separately on shared fields."
                ),
            ),
            resources=dict(
                note="Local runs in logs/compute_budget.csv for this output directory.",
                new_gpu_hours=sum(
                    float(
                        line.split(",")[7]
                    )
                    for line in Path("logs/compute_budget.csv").read_text("utf8").splitlines()[1:]
                    if len(line.split(",")) > 15 and line.split(",")[15].startswith(ROOT.as_posix() + "/")
                ),
            ),
        )
        write(ROOT / "ablation_summary.json", report)
        write(GRADING / "outcomes_by_arm.json", {
            arm: [
                dict(
                    sample_id=outcome.sample_id,
                    expected=outcome.expected,
                    predicted=outcome.predicted,
                    correct=outcome.correct,
                    delivered=outcome.delivered,
                    success=outcome.success,
                    group=outcome.group,
                )
                for outcome in arm_data[arm]["outcomes"]
            ]
            for arm in names
        })
        return report


def build_gate_report():
    ablation = read(ROOT / "ablation_summary.json")
    _, lock = _locked_full(load_records(), read(PREPARED))
    reviews = read(GRADING / "ai_marks.json")
    _validated_reviews(review_sheet(), reviews)
    if (
        ablation.get("reviews_sha256") != fingerprint(reviews)
        or ablation["arms"]["R4"]["lock"]["run_id"] != lock["run_id"]
        or ablation["arms"]["R4"]["lock"]["outputs_sha256"] != lock["outputs_sha256"]
    ):
        raise ValueError("Stale ablation summary")
    verifier = read(HISTORY / "verifier_eval/summary_round2.json")
    arms = {}
    for arm, data in ablation["arms"].items():
        m = data["metrics"]
        arms[arm] = dict(
            successes=m["successes"],
            overall_success=m["overall_success"],
            action_accuracy=m["action_accuracy"],
            answer_coverage=m["answer_coverage"],
            answer_correctness=m["answer_correctness"],
            answer_risk=m["answer_risk"],
            false_refusal_rate=m["false_refusal_rate"],
            abstention_rate=m["abstention_rate"],
            clarification_quality=m["clarification_quality"],
            calculator_accuracy=m["calculator_accuracy"],
            router_action_accuracy=m["router_action_accuracy"],
            router_temporal_accuracy=m["router_temporal_accuracy"],
            router_evidence_accuracy=m["router_evidence_accuracy"],
            source_integrity_rate=m["source_integrity_rate"],
            source_integrity_count=m["source_integrity_count"],
            answer_outputs=m["answer_outputs"],
            verified_answer_outputs=m["verified_answer_outputs"],
            complete_required_outputs=m["complete_required_outputs"],
            required_answer_outputs=m["required_answer_outputs"],
            evidence_completeness_on_answers=m["evidence_completeness_on_answers"],
            evidence_completeness_all_required=m["evidence_completeness_all_required"],
            prompt_tokens=m["prompt_tokens"],
            output_tokens=m["output_tokens"],
            selector_latency=m["selector_latency"],
            end_to_end_latency=m["end_to_end_latency"],
            marks=data["marks"],
            lock=data["lock"],
            reviewer=data["reviewer"],
            provenance=data["provenance"],
        )
    contrasts = {
        name: dict(
            delta=entry["delta"],
            ci95=entry["paired_bootstrap"]["overall_success"]["ci95"],
            transitions=entry["transitions"],
        )
        for name, entry in ablation["contrasts"].items()
    }
    report = dict(
        schema="gate-decisions-round2-v2",
        day="D24-25",
        run=RUN_NAME,
        date=now()[:10],
        n=ablation["n"],
        gate_a=dict(
            gate_b_open=False,
            d26_started=False,
            fine_tuned=False,
            blind_or_release_accessed=False,
            decision=(
                f"R4 đạt {arms['R4']['successes']}/{ablation['n']} theo điểm AI "
                f"(R0 đạt {arms['R0']['successes']}/{ablation['n']}). "
                "Chờ duyệt độc lập. Giữ Gate B đóng."
            ),
        ),
        arms=arms,
        contrasts=contrasts,
        protocol_validation=ablation["protocol_validation"],
        verifier=dict(
            source="historical_round2",
            status=verifier["status"],
            dataset=verifier["dataset"],
            thresholds=verifier["thresholds"],
            modes=verifier["modes"],
            source_overlap=verifier["source_overlap"],
            source_group_cv=verifier["source_group_cv"],
            graph_relevance_change=verifier["graph_relevance_change"],
        ),
        resources=dict(
            new_gpu_hours=ablation["resources"]["new_gpu_hours"],
            cu_used=0.0,
            colab_balance_cu=None,
            kaggle_jobs=0,
            note="Giờ GPU mới chỉ tính theo các dòng nhật ký của thư mục chạy này.",
        ),
        human_review=dict(
            performed=False,
            human_approved=0,
            verifier_pending_human=verifier["dataset"]["cases"] - verifier["dataset"]["human_approved"],
            note="Điểm AI tạm thời. R0 giữ điểm cũ đã xác minh hash.",
        ),
    )
    write(ROOT / "gate_decisions.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=PHASES, required=True)
    args = parser.parse_args()
    if args.phase == "export":
        print(json.dumps({"rows": len(export_inputs()["records"])}))
    elif args.phase == "prepare":
        print(json.dumps(prepare(), ensure_ascii=False, indent=2))
    elif args.phase == "run":
        outputs, lock = run_full()
        print(json.dumps({"outputs": len(outputs), "lock": lock.get("run_id")}, ensure_ascii=False))
    elif args.phase == "arms":
        print(json.dumps(build_arms(), ensure_ascii=False))
    elif args.phase == "review":
        sheet = review_sheet()
        write(GRADING / "worksheet.json", sheet)
        print(json.dumps({"unique": len(sheet["items"]), "sheet_sha256": fingerprint(sheet)}))
    elif args.phase == "grade":
        report = grade()
        print(
            json.dumps(
                {
                    arm: {
                        "successes": data["metrics"]["successes"],
                        "overall_success": data["metrics"]["overall_success"],
                        "action_accuracy": data["metrics"]["action_accuracy"],
                        "answer_risk": data["metrics"]["answer_risk"],
                    }
                    for arm, data in report["arms"].items()
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        report = build_gate_report()
        print(json.dumps({"gate": report["gate_a"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
