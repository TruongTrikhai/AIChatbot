"""Remediation E2E Dev arm: router through real retrieval, rerank, expansion, generation,
calculator and verifier. Inference inputs are restricted to question and query date.

Private artifacts stay under outputs/remediation_d24_d25/e2e and are never committed.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import date, datetime, timezone
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
from urllib.request import ProxyHandler, Request, build_opener

from src.rag import bm25
from src.rag.baseline import Baseline
from src.rag.conversation import clarification
from src.rag.query_router import QueryRouter
from src.training import dev_generate, evaluator
from src.utils import full_generation_d25 as d25

ROOT = Path("outputs/remediation_d24_d25")
E2E = ROOT / "e2e"
INFERENCE_SCHEMA = "d26-e2e-inference-v1"
PREPARED_SCHEMA = "d26-e2e-prepared-v1"
LOCK_SCHEMA = "d26-e2e-output-lock-v1"
SELECTION_SCHEMA = "d26-e2e-selection-v1"
CONTEXT = 4096
BATCH = 6
MAX_NEW = 192
RETRIEVAL = "E4-router"

SHARED_PROTOCOL_FIELDS = (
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
)


def now():
    return datetime.now(timezone.utc).isoformat()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + "\n",
        "utf8",
    )


def read(path):
    return json.loads(path.read_text("utf8"))


def fingerprint(obj):
    return dev_generate.fingerprint(obj)


def inference_records(rows):
    """Only question and query date leave the evaluation labels boundary."""
    records = []
    for row in rows:
        question = row.get("query_text")
        query_date = row.get("query_date")
        if not isinstance(question, str) or not question.strip():
            raise ValueError("Missing question")
        if not isinstance(query_date, str):
            raise ValueError("Missing query date")
        date.fromisoformat(query_date)
        records.append(dict(ngay_hoi=query_date, cau_hoi=question))
    return records


def inference_document(rows):
    records = inference_records(rows)
    return dict(
        schema=INFERENCE_SCHEMA,
        requests_sha256=fingerprint(records),
        records=records,
    )


def validate_inference_document(rows, document):
    if not isinstance(document, dict) or document.get("schema") != INFERENCE_SCHEMA:
        raise ValueError("Unknown inference document")
    records = document.get("records")
    if records != inference_records(rows):
        raise ValueError("Inference document does not match question/date")
    if document.get("requests_sha256") != fingerprint(records):
        raise ValueError("Inference document hash mismatch")
    return records


def protocol_metadata(*, task, system):
    protocol = dev_generate.protocol(context=CONTEXT, batch=BATCH, retrieval=RETRIEVAL)
    protocol.update(dict(task=task, system=system))
    return protocol


def shared_protocol(protocol):
    return {key: protocol[key] for key in SHARED_PROTOCOL_FIELDS}


def selection_protocol():
    from src.rag.baseline import SYSTEM

    return protocol_metadata(task="extractive_selection", system=SYSTEM)


def lock_outputs(records, outputs, protocol):
    if len(records) != len(outputs):
        raise ValueError("Wrong number of outputs")
    for index, (record, output) in enumerate(zip(records, outputs, strict=True)):
        if output.get("index") != index:
            raise ValueError("Output index mismatch")
        if output.get("input_sha256") != fingerprint(record):
            raise ValueError("Output input hash mismatch")
        if not isinstance(output.get("text"), str) or not output["text"].strip():
            raise ValueError("Empty output")
        if type(output.get("truncated")) is not bool:
            raise ValueError("Invalid truncation flag")
    return dict(
        schema=LOCK_SCHEMA,
        requests_sha256=fingerprint(records),
        outputs_sha256=fingerprint(outputs),
        n=len(records),
        protocol=protocol,
        locked_at=now(),
    )


def validate_prepared_document(prepared, records):
    if not isinstance(prepared, dict) or prepared.get("schema") != PREPARED_SCHEMA:
        raise ValueError("Unknown prepared document")
    if prepared.get("requests_sha256") != fingerprint(records):
        raise ValueError("Prepared requests hash mismatch")
    contexts = prepared.get("contexts")
    if not isinstance(contexts, list) or len(contexts) != len(records):
        raise ValueError("Prepared context count mismatch")
    for index, (context, record) in enumerate(zip(contexts, records, strict=True)):
        if context.get("index") != index:
            raise ValueError("Prepared index mismatch")
        if context.get("input_sha256") != fingerprint(record):
            raise ValueError("Prepared input hash mismatch")
        if not isinstance(context.get("candidates"), list):
            raise ValueError("Prepared candidates malformed")
    return True


def validate_output_lock(
    records, outputs, lock, *, protocol=None, prepared=None
):
    if not isinstance(lock, dict) or lock.get("schema") != LOCK_SCHEMA:
        raise ValueError("Unknown output lock")
    if lock.get("requests_sha256") != fingerprint(records):
        raise ValueError("Locked request hash mismatch")
    if lock.get("n") != len(records) or len(outputs) != len(records):
        raise ValueError("Locked output count mismatch")
    if lock.get("outputs_sha256") != fingerprint(outputs):
        raise ValueError("Locked output hash mismatch")
    if protocol is not None and shared_protocol(lock.get("protocol", {})) != shared_protocol(
        protocol
    ):
        raise ValueError("Locked protocol mismatch")
    if prepared is not None and lock.get("prepared_sha256") != fingerprint(prepared):
        raise ValueError("Locked prepared context hash mismatch")
    return True


def score_locked(
    rows, inference_doc, outputs, lock, marks_doc, *, records=None, prepared=None
):
    """Scoring reads gold labels only after validating inference and output locks."""
    expected = validate_inference_document(rows, inference_doc)
    if records is None:
        records = expected
    elif records != expected:
        raise ValueError("Supplied records do not match question/date rows")
    if fingerprint(records) != inference_doc.get("requests_sha256"):
        raise ValueError("Inference hash mismatch")
    validate_output_lock(
        records,
        outputs,
        lock,
        protocol=selection_protocol(),
        prepared=prepared,
    )
    return d25.e6_outcomes(rows, outputs, marks_doc, records=records)


def bind_e2e_marks(rows, inference_doc, outputs, plain_marks, *, reviewer, human_approved=0):
    records = inference_records(rows)
    if inference_doc.get("requests_sha256") != fingerprint(records):
        raise ValueError("Inference document changed")
    return d25.bind_marks(
        rows,
        outputs,
        plain_marks,
        reviewer=reviewer,
        human_approved=human_approved,
        records=records,
    )


def _jsonable_facts(facts):
    payload = {}
    for name, value in vars(facts).items():
        if value is None:
            continue
        if isinstance(value, date):
            payload[name] = value.isoformat()
        else:
            payload[name] = str(value)
    return payload


def plan_summary(plan):
    return dict(
        action=plan.action,
        reason=plan.reason,
        needs_evidence=plan.needs_evidence,
        applicable_date=plan.applicable_date.isoformat() if plan.applicable_date else None,
        topics=list(plan.topics),
        excluded_domains=list(plan.excluded_domains),
        missing_facts=list(plan.missing_facts),
        calculation=plan.calculation,
        facts=_jsonable_facts(plan.facts),
    )


def make_plans(records, router, change_dates=()):
    plans = []
    for record in records:
        when = date.fromisoformat(record["ngay_hoi"])
        plans.append(
            router.route(record["cau_hoi"], when, change_dates=change_dates)
        )
    return plans


def _active(chunk, when):
    from src.ingestion.amendments import corrected_interval

    start, stop = corrected_interval(chunk, bm25.interval(chunk))
    return start <= when.toordinal() < stop


def _selection_payload(plan, candidates):
    payload = dict(
        question=plan.query.original_query,
        applicable_date=plan.applicable_date.isoformat(),
        passages={cid: row["verbatim_text"] for cid, row in candidates.items()},
        previous_error=None,
    )
    return payload


def _fit_candidates(plan, candidates, count, budget=3500):
    """Keep the reranked seeds first; trim only the tail if the selector prompt is too long."""
    from src.rag.baseline import SYSTEM
    import json as _json

    ordered = dict(candidates)
    while ordered:
        payload = _selection_payload(plan, ordered)
        user = _json.dumps(payload, ensure_ascii=False)
        if count(SYSTEM + user) <= budget:
            break
        last = next(reversed(ordered))
        if len(ordered) == 1:
            break
        del ordered[last]
    return ordered


def build_contexts(rows, store, expander, encoder, rerank_scorer, router=None):
    """Small deterministic helper used by tests; real phases use prepare_phase."""
    router = router or QueryRouter()
    records = inference_records(rows)
    plans = make_plans(records, router, store.change_dates)
    store.encoder = encoder
    retrieval = []
    for index, (record, plan) in enumerate(zip(records, plans, strict=True)):
        if plan.action == "calculate" and plan.calculation:
            retrieval.append(dict(kind="calculator", plan=plan))
        elif plan.action == "answer" and plan.needs_evidence:
            retrieval.append(dict(kind="retrieve", plan=plan))
        else:
            retrieval.append(dict(kind="direct", plan=plan))
    pairs = []
    pools = {}
    for index, item in enumerate(retrieval):
        if item["kind"] != "retrieve" or item["plan"].applicable_date is None:
            continue
        plan = item["plan"]
        hits = plan.retrieve(store, "E3", limit=25)
        pools[index] = hits
        for hit in hits:
            pairs.append((plan.query.original_query, hit.chunk["embedding_text"]))
    scores = rerank_scorer(pairs) if pairs else []
    cursor = 0
    contexts = []
    for index, (record, item) in enumerate(zip(records, retrieval, strict=True)):
        plan = item["plan"]
        entry = dict(
            index=index,
            input_sha256=fingerprint(record),
            decision=plan_summary(plan),
            candidates=[],
            trace=dict(branch=item["kind"]),
        )
        if item["kind"] == "retrieve" and pools.get(index):
            hits = pools[index]
            given = scores[cursor : cursor + len(hits)]
            cursor += len(hits)
            from dataclasses import replace

            scored = sorted(
                [
                    replace(
                        hit,
                        score=float(score),
                        ranks={**hit.ranks, "E4": pos + 1},
                        scores={**hit.scores, "rerank": float(score)},
                    )
                    for pos, (hit, score) in enumerate(zip(hits, given, strict=True))
                ],
                key=lambda hit: -hit.score,
            )
            seed = scored[:5]
            expansion = expander.expand(
                seed, plan.applicable_date, max_hops=1, budget=1200, **plan.filters
            )
            candidates = {hit.chunk["chunk_id"]: hit.chunk for hit in seed}
            for row in expansion.chunks:
                if plan.excluded_topics and set(plan.topics).isdisjoint(row["topic_tags"]):
                    continue
                candidates.setdefault(row["chunk_id"], row)
            candidates = _fit_candidates(plan, candidates, expander.count)
            entry["candidates"] = list(candidates)
        contexts.append(entry)
    return records, plans, contexts


def _output_text(action, body):
    body = " ".join(str(body).split()).strip()
    if not body:
        body = action
    return f"{action}\n{body}"


def _direct_body(plan):
    if plan.action == "clarify":
        text = clarification(plan.missing_facts)
        return text or plan.reason
    return plan.reason


def build_selection_requests(rows, prepared, store):
    """Build the selector prompts for rows that reached retrieval+generation."""
    plans = make_plans(inference_records(rows), QueryRouter(), store.change_dates)
    requests = []
    for entry, plan in zip(prepared["contexts"], plans, strict=True):
        if not entry["candidates"] or plan.action != "answer" or not plan.needs_evidence:
            continue
        candidates = {cid: store.chunks[cid] for cid in entry["candidates"]}
        if any(row is None for row in candidates.values()):
            raise ValueError("Unknown prepared candidate")
        payload = _selection_payload(plan, candidates)
        requests.append(
            dict(index=entry["index"], payload=payload, candidates=list(candidates))
        )
    return requests


def selector_messages(payload):
    from src.rag.baseline import SYSTEM

    return [
        dict(role="system", content=SYSTEM),
        dict(role="user", content=json.dumps(payload, ensure_ascii=False)),
    ]


def selector_schema(candidates):
    from src.rag.baseline import Selection

    schema = Selection.model_json_schema()
    schema["properties"]["chunk_id"] = {
        "type": "string",
        "enum": [*candidates, "NONE"],
    }
    return schema


@contextmanager
def selection_server(folder, *, model_dir=Path("outputs/day11"), log_path=None):
    """Local llama-server with the same normalized context/batch as the free-generation arms."""
    folder.mkdir(parents=True, exist_ok=True)
    files = [
        model_dir / f"qwen2.5-7b-instruct-q4_k_m-0000{i}-of-00002.gguf" for i in (1, 2)
    ]
    for path, expected in zip(files, dev_generate.HASHES, strict=True):
        sha = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(8 * 1024**2), b""):
                sha.update(block)
        if sha.hexdigest() != expected:
            raise ValueError("Unexpected model weights")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    host = f"http://127.0.0.1:{port}"
    key = secrets.token_urlsafe(32)
    log_path = log_path or (folder / "server.log")
    args = [
        str(model_dir / "bin/llama-server.exe"),
        "-m",
        str(files[0]),
        "-dev",
        "Vulkan1",
        "-ngl",
        "18",
        "-t",
        "8",
        "-c",
        str(CONTEXT * BATCH),
        "-np",
        str(BATCH),
        "-fa",
        "on",
        "-ctk",
        "q8_0",
        "-ctv",
        "q8_0",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    process = subprocess.Popen(
        args,
        stdout=log_path.open("ab"),
        stderr=subprocess.STDOUT,
        env={**os.environ, "LLAMA_API_KEY": key},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    local = build_opener(ProxyHandler({}))

    def call(messages, schema, *, seed=dev_generate.SEED):
        if process.poll() is not None:
            raise RuntimeError("Local server exited")
        request_body = dict(
            messages=messages,
            temperature=0,
            seed=seed,
            max_tokens=MAX_NEW,
            response_format=dict(
                type="json_schema", json_schema=dict(name="selection", schema=schema)
            ),
        )
        begin = now()
        t0 = time.perf_counter()
        request = Request(
            host + "/v1/chat/completions",
            data=json.dumps(request_body).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + key,
            },
        )
        with local.open(request, timeout=600) as stream:
            result = json.load(stream)
        seconds = time.perf_counter() - t0
        usage = result["usage"]
        choice = result["choices"][0]
        if usage["prompt_tokens"] + MAX_NEW > CONTEXT:
            raise ValueError("Generation prompt exceeds normalized context window")
        if choice["finish_reason"] not in ("stop", "length"):
            raise ValueError("Unexpected generation finish reason")
        return dict(
            raw=choice["message"]["content"].strip(),
            start=begin,
            end=now(),
            latency_s=seconds,
            prompt_tokens=int(usage["prompt_tokens"]),
            output_tokens=int(usage["completion_tokens"]),
            truncated=choice["finish_reason"] == "length",
        )

    try:
        for _ in range(120):
            if process.poll() is not None:
                raise RuntimeError("Inspect local server log")
            try:
                with local.open(host + "/health", timeout=2) as stream:
                    if json.load(stream).get("status") == "ok":
                        break
            except OSError:
                pass
            time.sleep(1)
        else:
            raise TimeoutError("Local server startup")
        yield call
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()


def _execute_row(entry, plan, store, expander, baseline, generate_cached, selection):
    """Run one prepared row through calculator, generation, verifier or direct response."""
    started = time.perf_counter()
    index = entry["index"]
    action = plan.action
    text = ""
    branch = "direct"
    meta = dict(index=index, input_sha256=entry["input_sha256"])
    prompt_tokens = output_tokens = 0
    truncated = False
    latency_s = 0.0
    if action == "calculate" and plan.calculation:
        branch = "calculator"
        from src.rag.calculator import CalculatorRefusal

        try:
            result = baseline.calculator.calculate(
                plan.calculation,
                plan.facts,
                plan.applicable_date,
                query_date=plan.timing.query_date,
            )
        except (CalculatorRefusal, ValueError) as exc:
            reason = getattr(exc, "reason_code", "invalid_calculation_inputs")
            text = _output_text("abstain", reason)
            meta["reason_code"] = reason
        else:
            body = "\n".join([result.explanation, *result.notes])
            text = _output_text("calculate", body)
            meta["rule_id"] = result.rule_id
            meta["result"] = result.result
            meta["basis_ids"] = list(result.legal_basis_ids)
    elif plan.action == "answer" and plan.needs_evidence and entry["candidates"]:
        branch = "retrieval_generation_verifier"
        selection_data = generate_cached(entry)
        prompt_tokens = selection_data["prompt_tokens"]
        output_tokens = selection_data["output_tokens"]
        truncated = selection_data["truncated"]
        latency_s = selection_data["latency_s"]
        try:
            cid = selection(selection_data["raw"])
        except Exception:
            cid = None
        if cid is None:
            text = _output_text("abstain", "invalid_output")
            meta["reason_code"] = "invalid_output"
        elif cid == "NONE":
            text = _output_text("abstain", "insufficient_evidence")
            meta["reason_code"] = "insufficient_evidence"
        elif cid not in entry["candidates"]:
            text = _output_text("abstain", "not_retrieved")
            meta["reason_code"] = "not_retrieved"
        else:
            row = store.chunks[cid]
            candidates = {key: store.chunks[key] for key in entry["candidates"]}
            checked = baseline._verify(row, candidates, plan, [])
            if checked.verdict != "supported":
                text = _output_text("abstain", checked.reason_code)
                meta["reason_code"] = checked.reason_code
                meta["level"] = checked.level
            else:
                gate_obj = baseline.calculator.gate
                gate = (
                    gate_obj.review_versions(
                        (row["version_id"],),
                        {row["version_id"]: row["verbatim_text"]},
                        plan.applicable_date,
                    )
                    if gate_obj is not None
                    else None
                )
                if gate is not None and not gate.ok:
                    text = _output_text("abstain", gate.reason_code)
                    meta["reason_code"] = gate.reason_code
                else:
                    quote = row["verbatim_text"].strip()
                    text = _output_text("answer", quote)
                    meta["reason_code"] = checked.reason_code
                    meta["evidence_version_ids"] = [row["version_id"]]
            meta["selected_chunk"] = cid
    elif plan.action == "answer" and plan.needs_evidence and not entry["candidates"]:
        trace = entry.get("trace", {})
        status = trace.get("lookup_status")
        reason = trace.get("lookup_reason") or plan.reason
        branch = "exact_lookup"
        if status == "clarify":
            text = _output_text("clarify", reason)
        else:
            text = _output_text("abstain", reason or "insufficient_evidence")
        meta["reason_code"] = reason or "insufficient_evidence"
    else:
        text = _output_text(action, _direct_body(plan))
        meta["reason_code"] = plan.reason
    if branch == "direct":
        latency_s = time.perf_counter() - started
    output = dict(
        index=index,
        input_sha256=entry["input_sha256"],
        text=text,
        truncated=truncated,
        latency_s=latency_s,
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
        branch=branch,
        meta=meta,
    )
    return output


def run_prepared(
    rows,
    prepared,
    store,
    expander,
    *,
    generate_cached,
    selection_parser=None,
    concurrency=1,
    protocol=None,
):
    """Execute prepared contexts. Generation callback and parser are injectable for tests."""
    from src.rag.baseline import Selection

    if selection_parser is None:
        def selection_parser(raw):
            return Selection.model_validate_json(raw).chunk_id

    records = inference_records(rows)
    validate_prepared_document(prepared, records)
    contexts = prepared["contexts"]
    baseline = Baseline(store, expander, None)
    plans = make_plans(records, baseline.router, store.change_dates)
    outputs = [None] * len(records)
    if concurrency == 1:
        for entry, plan in zip(contexts, plans, strict=True):
            outputs[entry["index"]] = _execute_row(
                entry, plan, store, expander, baseline, generate_cached, selection_parser
            )
    else:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {
                pool.submit(
                    _execute_row,
                    entry,
                    plan,
                    store,
                    expander,
                    baseline,
                    generate_cached,
                    selection_parser,
                ): entry["index"]
                for entry, plan in zip(contexts, plans, strict=True)
            }
            for future in as_completed(futures):
                output = future.result()
                outputs[output["index"]] = output
    if any(output is None for output in outputs):
        raise ValueError("Incomplete outputs")
    protocol = protocol or selection_protocol()
    lock = lock_outputs(records, outputs, protocol)
    return outputs, lock


def _ensure_vendor():
    vendor = Path("outputs/day10/vendor")
    if vendor.is_dir() and str(vendor) not in os.sys.path:
        try:
            import tokenizers  # noqa: F401
        except ModuleNotFoundError:
            os.sys.path.insert(0, str(vendor))


def _log_gpu(run_id, model_revision, hardware, started, ended, input_tokens, output_tokens, peak_mb, artifact, status, seconds):
    from src.utils.compute_logger import ComputeRunRecord, append_run, load_runs

    rows = load_runs()
    cu = float(rows[-1]["cu_after"]) if rows else 0.0
    record = ComputeRunRecord(
        run_id=run_id,
        day="D25R",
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


def prepare_phase(rows=None):
    """Prepare router/retrieval/rerank/expansion contexts using Dev question/date only."""
    _ensure_vendor()
    from src.rag.expansion import Expander
    from src.rag.vector_store import VectorStore
    from src.utils.check_e6a import encode

    rows = d25.load_snapshot_dev() if rows is None else rows
    document = inference_document(rows)
    E2E.mkdir(parents=True, exist_ok=True)
    write(E2E / "inference.json", document)
    records = document["records"]
    router = QueryRouter()
    with VectorStore() as store:
        plans = make_plans(records, router, store.change_dates)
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
        _log_gpu(
            started_dt.strftime("%Y%m%dT%H%M%SZ") + "-e2e-bge",
            "@".join(["BAAI/bge-m3", "5617a9f61b028005a4858fdac845db406aefb181"]),
            "RTX3050-Laptop",
            started,
            ended,
            encode_meta.get("tokens", 0),
            0,
            encode_meta.get("peak_mib", 0),
            E2E / "prepared.json",
            "d25_remediation_e2e_query_encode",
            encode_seconds,
        )
        pairs = []
        store.encoder = vectors.__getitem__
        plans_again = make_plans(records, router, store.change_dates)
        pools = {}
        exact_pools = {}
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
        _ensure_vendor()
        from src.utils.check_reranker import validate as validate_rerank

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
        _log_gpu(
            started_dt.strftime("%Y%m%dT%H%M%SZ") + "-e2e-rerank",
            "BAAI/bge-reranker-v2-m3@953dc6f6f85a",
            "RTX3050-Laptop",
            started,
            ended,
            report.get("tokens", 0),
            0,
            report.get("peak_mib", 0),
            E2E / "prepared.json",
            "d25_remediation_e2e_rerank",
            rerank_seconds,
        )
        from dataclasses import replace

        cursor = 0
        expander = Expander.local(store)
        contexts = []
        for index, (record, plan) in enumerate(zip(records, plans_again, strict=True)):
            entry = dict(
                index=index,
                input_sha256=fingerprint(record),
                decision=plan_summary(plan),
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
                expansion = expander.expand(
                    seed,
                    plan.applicable_date,
                    max_hops=1,
                    budget=1200,
                    **plan.filters,
                )
                candidates = {}
                for hit in seed:
                    row = store.chunks[hit.chunk["chunk_id"]]
                    if not _active(row, plan.applicable_date):
                        raise ValueError("Inactive reranked candidate")
                    candidates[row["chunk_id"]] = row
                for row in expansion.chunks:
                    if not _active(row, plan.applicable_date):
                        raise ValueError("Inactive expansion candidate")
                    if store.chunks.get(row["chunk_id"]) != row:
                        raise ValueError("Expansion candidate differs from store")
                    if plan.excluded_topics and set(plan.topics).isdisjoint(row["topic_tags"]):
                        continue
                    candidates.setdefault(row["chunk_id"], row)
                candidates = _fit_candidates(plan, candidates, expander.count)
                entry["candidates"] = list(candidates)
                entry["trace"] = dict(
                    branch="retrieve",
                    fused_candidates=len(hits),
                    reranked_seeds=len(seed),
                    seed_ids=[hit.chunk["chunk_id"] for hit in seed],
                    expanded_chunks=len(expansion.chunks),
                    expansion_tokens=expansion.tokens,
                    expansion_additions=len(expansion.additions),
                    candidate_count=len(candidates),
                )
            else:
                entry["trace"] = dict(branch="direct")
            contexts.append(entry)
        if cursor != len(logits):
            raise ValueError("Unused rerank scores")
        prepared = dict(
            schema=PREPARED_SCHEMA,
            requests_sha256=fingerprint(records),
            contexts=contexts,
        )
        write(E2E / "prepared.json", prepared)
        return prepared


def run_phase(rows=None):
    """Run calculator/generation/verifier over locked inference and prepared contexts."""
    _ensure_vendor()
    from src.rag.expansion import Expander
    from src.rag.vector_store import VectorStore

    rows = d25.load_snapshot_dev() if rows is None else rows
    inference_doc = read(E2E / "inference.json")
    records = validate_inference_document(rows, inference_doc)
    prepared = read(E2E / "prepared.json")
    validate_prepared_document(prepared, records)
    with VectorStore() as store:
        expander = Expander.local(store)
        selection_requests = build_selection_requests(rows, prepared, store)
        protocol = selection_protocol()
        cache_dir = E2E / "selection"
        cache_meta = cache_dir / "run.json"
        meta_spec = dict(protocol=protocol, requests_sha256=fingerprint(records))
        if cache_meta.exists() and read(cache_meta) != meta_spec:
            raise ValueError("Selection protocol or inputs changed")
        if not cache_meta.exists():
            write(cache_meta, meta_spec)
        cached = {}
        pending = []
        for req in selection_requests:
            req_hash = fingerprint(req)
            path = cache_dir / f"{req['index']:03}.json"
            if path.exists():
                saved = read(path)
                if saved.get("request_sha256") != req_hash:
                    raise ValueError("Cached selection request changed")
                cached[req["index"]] = saved
            else:
                pending.append((req, req_hash, path))
        if pending:
            def run_one(call, req, req_hash, path):
                messages = selector_messages(req["payload"])
                schema = selector_schema(req["candidates"])
                result = call(messages, schema)
                saved = dict(
                    request_sha256=req_hash,
                    index=req["index"],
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

            with selection_server(E2E / "selection") as call:
                with ThreadPoolExecutor(max_workers=BATCH) as pool:
                    futures = [
                        pool.submit(run_one, call, req, req_hash, path)
                        for req, req_hash, path in pending
                    ]
                    for future in as_completed(futures):
                        saved = future.result()
                        cached[saved["index"]] = saved
                # Log one aggregate local_gpu row for the selection generation call.
                prompts = sum(item["prompt_tokens"] for item in cached.values())
                outputs = sum(item["output_tokens"] for item in cached.values())
                starts = [item["start"] for item in cached.values()]
                ends = [item["end"] for item in cached.values()]
                seconds = sum(item["latency_s"] for item in cached.values())
                _log_gpu(
                    datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-e2e-select",
                    f"{dev_generate.MODEL}@{dev_generate.REVISION[:12]}",
                    "RTX3050-Laptop",
                    min(starts),
                    max(ends),
                    prompts,
                    outputs,
                    0,
                    E2E / "outputs.json",
                    "d25_remediation_e2e_selection_generation",
                    seconds,
                )

        from src.rag.baseline import Selection

        def generate_cached(entry):
            data = cached[entry["index"]]
            return dict(data)

        def selection_parser(raw):
            return Selection.model_validate_json(raw).chunk_id

        outputs, lock = run_prepared(
            rows,
            prepared,
            store,
            expander,
            generate_cached=generate_cached,
            selection_parser=selection_parser,
            concurrency=1,
            protocol=protocol,
        )
        lock["prepared_sha256"] = fingerprint(prepared)
        write(E2E / "outputs.json", outputs)
        write(E2E / "lock.json", lock)
        return outputs, lock


def review_sheet(rows):
    """Private post-lock review sheet; labels are read only after outputs are locked."""
    lock = read(E2E / "lock.json")
    inference_doc = read(E2E / "inference.json")
    outputs = read(E2E / "outputs.json")
    records = validate_inference_document(rows, inference_doc)
    validate_output_lock(records, outputs, lock)
    sheet = []
    for row, output in zip(rows, outputs, strict=True):
        action, body = evaluator.parse(output["text"])
        sheet.append(
            dict(
                sample_id=row["sample_id"],
                expected_action=row["expected_action"],
                predicted_action=action,
                question=row["query_text"],
                reference_answer=row["reference_answer"],
                output=output["text"],
                branch=output["branch"],
                missing_facts=row.get("required_evidence_sets") and "required"
                or "not_required",
                truncated=output["truncated"],
            )
        )
    return sheet


def baseline_records():
    from src.utils import full_generation_d25 as d25_mod

    inputs = d25_mod.read(d25_mod.DAY19 / "grading_inputs.json")[1]
    if len(inputs) != 240:
        raise ValueError("Unexpected D19 grading inputs")
    return inputs[:120], inputs[120:240]


def run_baseline_arms(arms=("E0", "Oracle")):
    """Re-run D19 E0/Oracle at the normalized remediation context/batch."""
    e0, oracle = baseline_records()
    mapping = {"E0": e0, "Oracle": oracle}
    results = {}
    for arm in arms:
        records = mapping[arm]
        folder = ROOT / "generation" / f"{arm}_normalized"
        folder.mkdir(parents=True, exist_ok=True)
        marker = folder / "logged.json"
        existed = all((folder / f"{index:03}.json").exists() for index in range(120))
        if not existed:
            dev_generate.generate(
                records, folder, context=CONTEXT, batch=BATCH, retrieval="none"
            )
        run = read(folder / "run.json")
        expected_run = dict(
            protocol=dev_generate.protocol(context=CONTEXT, batch=BATCH, retrieval="none"),
            payload_sha256=fingerprint(records),
        )
        if run != expected_run:
            raise ValueError(f"Normalized {arm} protocol or inputs changed")
        predictions = [read(folder / f"{index:03}.json") for index in range(120)]
        for index, (record, prediction) in enumerate(zip(records, predictions, strict=True)):
            if prediction["index"] != index or prediction["input_sha256"] != fingerprint(record):
                raise ValueError("Normalized baseline prediction mismatch")
        if not marker.exists():
            sessions = [
                json.loads(line)
                for line in (folder / "sessions.jsonl").read_text("utf8").splitlines()
                if line.strip()
            ]
            started = min(session["start"] for session in sessions)
            ended = max(session["end"] for session in sessions)
            wall = sum(session.get("requested", 0) for session in sessions)
            del wall
            prompts = sum(prediction["prompt_tokens"] for prediction in predictions)
            outputs = sum(prediction["output_tokens"] for prediction in predictions)
            seconds = sum(prediction["latency_s"] for prediction in predictions)
            _log_gpu(
                datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + f"-e2e-{arm.lower()}",
                f"{dev_generate.MODEL}@{dev_generate.REVISION[:12]}",
                "RTX3050-Laptop",
                started,
                ended,
                prompts,
                outputs,
                0,
                folder,
                f"d25_remediation_{arm.lower()}_normalized_generation",
                seconds,
            )
            write(marker, dict(arm=arm, context=CONTEXT, batch=BATCH, logged=True))
        results[arm] = dict(
            predictions=len(predictions),
            prompt_tokens=sum(prediction["prompt_tokens"] for prediction in predictions),
            output_tokens=sum(prediction["output_tokens"] for prediction in predictions),
            max_prompt_tokens=max(prediction["prompt_tokens"] for prediction in predictions),
            truncated=sum(bool(prediction["truncated"]) for prediction in predictions),
        )
    return results


def bind_marks_phase(rows=None, *, reviewer="deepseek_ai", human_approved=0):
    rows = d25.load_snapshot_dev() if rows is None else rows
    inference_doc = read(E2E / "inference.json")
    outputs = read(E2E / "outputs.json")
    lock = read(E2E / "lock.json")
    records = validate_inference_document(rows, inference_doc)
    validate_output_lock(records, outputs, lock)
    plain = read(E2E / "marks_plain.json")
    if set(plain) != {row["sample_id"] for row in rows}:
        raise ValueError("Incomplete or unexpected E2E marks")
    document = bind_e2e_marks(
        rows,
        inference_doc,
        outputs,
        plain,
        reviewer=reviewer,
        human_approved=human_approved,
    )
    write(E2E / "marks_bound.json", document)
    return document


def score_phase(rows=None):
    rows = d25.load_snapshot_dev() if rows is None else rows
    inference_doc = read(E2E / "inference.json")
    outputs = read(E2E / "outputs.json")
    lock = read(E2E / "lock.json")
    prepared = read(E2E / "prepared.json")
    marks = read(E2E / "marks_bound.json")
    records = validate_inference_document(rows, inference_doc)
    validate_prepared_document(prepared, records)
    outcomes = score_locked(
        rows,
        inference_doc,
        outputs,
        lock,
        marks,
        records=records,
        prepared=prepared,
    )
    summary = evaluator.summarize(outcomes)
    summary.update(
        prompt_tokens=sum(output["prompt_tokens"] for output in outputs),
        output_tokens=sum(output["output_tokens"] for output in outputs),
        max_prompt_tokens=max(output["prompt_tokens"] for output in outputs),
        truncated=sum(bool(output["truncated"]) for output in outputs),
        marks=dict(Counter(marks["marks"][row["sample_id"]]["mark"] for row in rows)),
    )
    return summary, outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--phase",
        choices=[
            "prepare",
            "run",
            "review-sheet",
            "bind-marks",
            "score",
            "baseline-arms",
        ],
        required=False,
    )
    args = parser.parse_args()
    if args.phase == "prepare":
        prepared = prepare_phase()
        print(json.dumps({"contexts": len(prepared["contexts"])}, ensure_ascii=False))
    elif args.phase == "run":
        outputs, lock = run_phase()
        print(json.dumps({"outputs": len(outputs), "lock": lock["outputs_sha256"]}, ensure_ascii=False))
    elif args.phase == "review-sheet":
        rows = d25.load_snapshot_dev()
        sheet = review_sheet(rows)
        write(E2E / "review_sheet.json", sheet)
        print(json.dumps({"rows": len(sheet)}, ensure_ascii=False))
    elif args.phase == "bind-marks":
        document = bind_marks_phase()
        print(json.dumps({"marks": len(document["marks"])}, ensure_ascii=False))
    elif args.phase == "score":
        summary, _ = score_phase()
        print(json.dumps(summary, ensure_ascii=False, indent=2)[:1500])
    elif args.phase == "baseline-arms":
        print(json.dumps(run_baseline_arms(), ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
