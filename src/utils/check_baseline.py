"""Run two independent, local D16 integration probes. Requires D10–14 artifacts."""

import argparse
from collections import Counter
from contextlib import contextmanager, ExitStack
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
from urllib.request import Request, urlopen

from src.ingestion.amendments import corrected_interval
from src.rag.baseline import Baseline
from src.rag.bm25 import interval
from src.rag.expansion import Expander
from src.rag.vector_store import VectorStore
from src.rag.verifier import Citation, Claim, Verifier

DAY = date(2026, 12, 21)
QUESTIONS = (
    "Tiền lương thử việc ít nhất bằng bao nhiêu phần trăm lương?",
    "Điều 23 Bộ luật Lao động 2019",
)


def now():
    return datetime.now(timezone.utc).isoformat()


def worker(python, name, payload, key, metrics):
    start = now()
    response = subprocess.run(
        [str(python), "-m", "src.rag." + name],
        input=json.dumps(payload).encode(),
        stdout=subprocess.PIPE,
        env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"},
        check=True,
        timeout=300,
    )
    result = json.loads(response.stdout)
    items = result.pop(key)
    result.update(start=start, end=now())
    metrics[name] = result
    return items


@contextmanager
def qwen(root, metrics, log):
    # One local slot. Start only after the CUDA workers have released their models.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    key = secrets.token_urlsafe(32)
    args = [
        str(root / "bin/llama-server.exe"),
        "-m",
        str(root / "qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf"),
        "-dev",
        "Vulkan1",
        "-ngl",
        "18",
        "-t",
        "8",
        "-c",
        "4096",
        "-np",
        "1",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    usage = metrics["qwen"] = dict(start=now(), prompts=0, generated=0, calls=0)
    process = subprocess.Popen(
        args,
        stdout=log,
        stderr=log,
        env={**os.environ, "LLAMA_API_KEY": key},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    def generate(messages, schema):
        if process.poll() is not None:
            raise RuntimeError("llama-server exited")
        payload = dict(
            messages=messages,
            temperature=0,
            max_tokens=100,
            response_format=dict(
                type="json_schema", json_schema=dict(name="selection", schema=schema)
            ),
        )
        request = Request(
            url + "/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        )
        with urlopen(request, timeout=180) as stream:
            result = json.load(stream)
        usage["calls"] += 1
        usage["prompts"] += result["usage"]["prompt_tokens"]
        usage["generated"] += result["usage"]["completion_tokens"]
        return result["choices"][0]["message"]["content"]

    try:
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError("See local server log")
            try:
                with urlopen(url + "/health", timeout=2) as stream:
                    if json.load(stream)["status"] == "ok":
                        break
            except OSError:
                pass
            time.sleep(1)
        else:
            raise TimeoutError("Qwen startup")
        yield generate
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=15)
        usage["end"] = now()


def audit_corpus(store):
    """Check every real ID and fragment at the bounds of its registered interval."""
    verifier = Verifier(store.chunks)
    counts = Counter()
    for cid, row in store.chunks.items():
        text = row["verbatim_text"].strip()
        claim = Claim(
            claim_id="audit",
            claim_text=text,
            evidence_version_ids=(row["version_id"],),
            citations=(Citation(chunk_id=cid, doc_number=row["doc_number"], quote=text),),
        )
        retrieved = {cid: row}
        first, last = corrected_interval(row, interval(row))
        start = date.fromordinal(first)
        before = verifier.check(claim, retrieved, start - timedelta(days=1))
        if before.reason_code != "inactive_version":
            raise ValueError("Accepted before valid_from")
        counts["before_start"] += 1
        dates = [start]
        if last <= date.max.toordinal():
            stop = date.fromordinal(last)
            dates.append(stop - timedelta(days=1))
            if verifier.check(claim, retrieved, stop).reason_code != "inactive_version":
                raise ValueError("Accepted at valid_to")
            counts["at_end"] += 1
        for day in dates:
            result = verifier.check(claim, retrieved, day)
            if row["transitional_rules"]:
                if result.reason_code != "transition_requires_review":
                    raise ValueError("Unhandled transition")
                counts["transition_checks"] += 1
            elif result.level in {"L1", "L2"}:
                raise ValueError(result.reason_code)
            else:
                counts["passed_l1_l2"] += 1
    return counts


def run(python, root, output):
    output.mkdir(parents=True, exist_ok=True)
    metrics, results = {}, []

    def encode(query):
        return worker(python, "encode_queries", [query], "vectors", metrics)[0]

    def rerank(pairs):
        return worker(python, "reranker", pairs, "logits", metrics)

    with ExitStack() as stack:
        store = stack.enter_context(VectorStore(encoder=encode, reranker=rerank))
        log = stack.enter_context((output / "server.log").open("wb"))
        model = None

        def generate(messages, schema):
            nonlocal model
            if model is None:
                model = stack.enter_context(qwen(root, metrics, log))
            return model(messages, schema)

        baseline = Baseline(store, Expander.local(store), generate)
        for question in QUESTIONS:
            result = baseline.run(question, DAY)
            results.append(result.model_dump(mode="json"))
            print(result.action, result.reason_code, result.attempts, flush=True)
    (output / "smoke.json").write_text(
        json.dumps(dict(metrics=metrics, results=results), indent=2, ensure_ascii=False), "utf8"
    )
    for result, article in zip(results, ("D26", "D23"), strict=True):
        if result["action"] != "answer" or result["claims"][0]["evidence_version_ids"] != [
            f"45-2019-QH14_{article}_v1"
        ]:
            raise ValueError("Unexpected citation, inspect smoke.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python", type=Path, default=Path("outputs/day12/cuda/Scripts/python.exe")
    )
    parser.add_argument("--root", type=Path, default=Path("outputs/day11"))
    parser.add_argument("--output", type=Path, default=Path("outputs/day16"))
    parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args()
    if args.audit_only:
        with VectorStore() as store:
            counts = audit_corpus(store)
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "bounds.json").write_text(json.dumps(counts, indent=2), "utf8")
        print(counts)
    else:
        run(args.python, args.root, args.output)
