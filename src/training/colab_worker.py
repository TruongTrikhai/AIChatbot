"""Runs on a Colab GPU: the pinned GGUF on llama.cpp for a list of chat requests.

Standard library only. Reads /content/jobs.json and writes /content/results.jsonl, one line
per finished request, so an interrupted run can be resumed. With `serve` in the settings it
instead answers /content/ask-*.json files one by one, and stops after that many idle seconds.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import tarfile
import threading
import time
from urllib.request import Request, urlopen

WORK = Path("/content")
RELEASE = "https://github.com/ggml-org/llama.cpp/releases/download/b13548/"
ARCHIVES = ("llama-b13548-bin-ubuntu-cuda-12.8-x64.tar.gz", "cudart-llama-b13548-bin-ubuntu-cuda-12.8-x64.tar.gz")


def fetch(url, path, sha=None):
    if not path.exists():
        subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", str(path) + ".part", url], check=True)
        Path(str(path) + ".part").rename(path)
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            digest.update(block)
    if sha and digest.hexdigest() != sha:
        raise ValueError("Unexpected file: " + path.name)
    return digest.hexdigest()


def serve(answer, idle, work=WORK, parallel=1):
    """Answer request files until none arrives for `idle` seconds."""
    last, taken = [time.monotonic()], set()

    def one(ask, job):
        try:
            row = answer(job)
        except (OSError, ValueError, LookupError) as problem:
            row = dict(error=type(problem).__name__)
        reply = work / ask.name.replace("ask-", "reply-")
        part = reply.with_suffix(".part")
        part.write_text(json.dumps(row, ensure_ascii=False), "utf8")
        part.rename(reply)
        last[0] = time.monotonic()

    with ThreadPoolExecutor(parallel) as pool:
        open_tasks = []
        while open_tasks or time.monotonic() - last[0] < idle:
            for ask in sorted(work.glob("ask-*.json")):
                if ask.name in taken:
                    continue
                try:
                    job = json.loads(ask.read_bytes())
                except ValueError:
                    continue  # the upload has not finished
                taken.add(ask.name)
                open_tasks.append(pool.submit(one, ask, job))
            for task in [t for t in open_tasks if t.done()]:
                task.result()
                open_tasks.remove(task)
            time.sleep(0.5)


def main():
    spec = json.loads((WORK / "jobs.json").read_bytes())
    config, out = spec["config"], WORK / "results.jsonl"
    hashes = {}
    with ThreadPoolExecutor(4) as pool:
        tasks = {n: pool.submit(fetch, RELEASE + n, WORK / n) for n in ARCHIVES}
        for name, sha in spec["weights"].items():
            url = f"https://huggingface.co/{config['model']}/resolve/{config['revision']}/{name}"
            tasks[name] = pool.submit(fetch, url, WORK / name, sha)
        for name, task in tasks.items():
            hashes[name] = task.result()
    print("downloaded", flush=True)
    folder = WORK / "llama"
    if not folder.exists():
        for name in ARCHIVES:
            with tarfile.open(WORK / name) as archive:
                archive.extractall(folder, filter="data")
    server = next(folder.rglob("llama-server"))
    libraries = ":".join(sorted({str(p.parent) for p in folder.rglob("*.so*")}))
    key = secrets.token_urlsafe(32)
    args = [str(server), "-m", str(WORK / next(iter(spec["weights"]))), "-ngl", str(config["gpu_layers"])]
    args += ["-c", str(config["context"] * config["parallel"]), "-np", str(config["parallel"])]
    args += ["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "--host", "127.0.0.1", "--port", "8088"]
    log = (WORK / "server.log").open("ab")
    process = subprocess.Popen(
        args, stdout=log, stderr=log,
        # This build has no T4 machine code, so CUDA compiles it on first use (a minute or two
        # with the GPU idle). The cache needs HOME and more than the default space.
        env={
            "LD_LIBRARY_PATH": libraries + ":/usr/lib64-nvidia",
            "LLAMA_API_KEY": key,
            "PATH": "/usr/bin:/bin",
            "HOME": "/root",
            "CUDA_CACHE_MAXSIZE": "4294967296",
        },
    )
    host, lock = "http://127.0.0.1:8088", threading.Lock()
    finished = set()
    if out.exists():
        finished = {(r["job"], r["index"]) for r in map(json.loads, out.read_text("utf8").splitlines())}

    def one(job):
        body = dict(
            messages=job["messages"], temperature=config["temperature"], seed=config["seed"],
            max_tokens=job["max_tokens"],
        )
        if job.get("grammar"):
            body["grammar"] = job["grammar"]
        if "thinking" in job:
            body["chat_template_kwargs"] = {"enable_thinking": job["thinking"]}
        request = Request(
            host + "/v1/chat/completions", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        )
        start = time.time()
        with urlopen(request, timeout=1800) as stream:
            result = json.load(stream)
        choice, usage = result["choices"][0], result["usage"]
        if usage["prompt_tokens"] + job["max_tokens"] > config["context"]:
            raise ValueError("Request does not fit the context")
        row = dict(
            job=job["job"], index=job["index"], text=choice["message"]["content"].strip(),
            truncated=choice["finish_reason"] == "length", prompt_tokens=usage["prompt_tokens"],
            output_tokens=usage["completion_tokens"], start=start, end=time.time(),
        )
        if "serve" in spec:
            return row
        with lock, out.open("a", encoding="utf8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    try:
        for _ in range(180):
            if process.poll() is not None:
                raise RuntimeError((WORK / "server.log").read_text("utf8", "replace")[-3000:])
            try:
                with urlopen(host + "/health", timeout=2) as stream:
                    if json.load(stream)["status"] == "ok":
                        break
            except OSError:
                pass
            time.sleep(1)
        else:
            raise TimeoutError("Server did not start")
        print("ready", flush=True)
        if "serve" in spec:
            serve(one, spec["serve"], parallel=config["parallel"])
        todo = [j for j in spec["jobs"] if (j["job"], j["index"]) not in finished]
        with ThreadPoolExecutor(config["parallel"]) as pool:
            for n, task in enumerate(as_completed([pool.submit(one, j) for j in todo]), 1):
                task.result()
                if n % 20 == 0:
                    print(n, "of", len(todo), flush=True)
    finally:
        process.terminate()
        process.wait(timeout=20)
    print("DONE", json.dumps(hashes), flush=True)


if __name__ == "__main__":
    main()
