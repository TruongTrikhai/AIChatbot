"""Send generation requests to one Colab T4 session and store them like local predictions.

Only the rendered requests leave this computer: the question, its date and public law text.
Never send Blind or Release questions. The session is always stopped, and the observed
balance goes to the shared compute ledger.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import time

from src.training import dev_generate as gen

CLI = "outputs/day12/colab-cli/Scripts/colab.exe"
WEIGHTS = [f"qwen2.5-7b-instruct-q4_k_m-0000{i}-of-00002.gguf" for i in (1, 2)]
WORKER = Path("src/training/colab_worker.py")


def cli(*args, timeout=120, check=True):
    done = subprocess.run([CLI, *args], capture_output=True, text=True, encoding="utf8",
                          errors="replace", timeout=timeout)
    if check and done.returncode:
        raise RuntimeError((done.stdout + done.stderr)[-2000:])
    return done.stdout + done.stderr


def balance():
    return float(re.search(r"balance: ([\d.]+)", cli("usage"))[1])


def request(records, folder, *, render, system, max_new, grammar=None, retrieval):
    """One set of requests, with the metadata that `run_local` would have written."""
    config = gen.protocol(context=4096, batch=8, retrieval=retrieval) | dict(
        system=system, max_new_tokens=max_new, gpu_layers=99, threads=None,
        runtime="llama.cpp b13548 CUDA 12.8 on Colab T4",
    )
    if grammar:
        config["grammar"] = grammar
    return dict(folder=Path(folder), records=records, render=render, config=config)


def fetch(session, name, work):
    """Copy one remote file if it exists; a failed attempt keeps the previous copy."""
    part = work / (name + ".part")
    try:
        cli("download", "-s", session, "/content/" + name, str(part), timeout=60)
    except (RuntimeError, subprocess.TimeoutExpired):
        return False
    if not part.exists():
        return False
    part.replace(work / name)
    return True


def run(sets, work, minutes=40):
    """Generate every set in one session. Existing complete folders are left alone."""
    sets = [s for s in sets if not (s["folder"] / "run.json").exists()]
    if not sets:
        return
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    jobs = [
        dict(job=k, index=i, messages=s["render"](r), max_tokens=s["config"]["max_new_tokens"],
             grammar=s["config"].get("grammar"))
        for k, s in enumerate(sets)
        for i, r in enumerate(s["records"])
    ]
    spec = dict(config=sets[0]["config"], weights=dict(zip(WEIGHTS, gen.HASHES, strict=True)), jobs=jobs)
    text = json.dumps(spec, ensure_ascii=False)
    if (work / "jobs.json").exists() and (work / "jobs.json").read_text("utf8") != text:
        raise ValueError("Requests changed. Use a fresh directory")
    (work / "jobs.json").write_text(text, "utf8")
    (work / "start.py").write_text(
        "import subprocess\n"
        "subprocess.Popen('nohup sh -c \"python3 -u /content/colab_worker.py; echo EXIT\" > /content/worker.log 2>&1 &',shell=True)\n"
        "print(subprocess.run(['nvidia-smi','-L'],capture_output=True,text=True).stdout)\n",
        "utf8",
    )
    before, start = balance(), datetime.now(timezone.utc)
    name = "answers-" + start.strftime("%H%M%S")
    cli("new", "-s", name, "--gpu", "T4", timeout=300)
    try:
        cli("upload", "-s", name, str(work / "jobs.json"), "/content/jobs.json", timeout=300)
        cli("upload", "-s", name, WORKER.as_posix(), "/content/colab_worker.py")
        if (work / "results.jsonl").exists():  # continue an interrupted session
            cli("upload", "-s", name, str(work / "results.jsonl"), "/content/results.jsonl")
        print(cli("exec", "-s", name, "-f", str(work / "start.py")), flush=True)
        # Files are read through the contents API. Asking the kernel can hang.
        for _ in range(minutes * 3):
            time.sleep(20)
            fetch(name, "results.jsonl", work)
            if fetch(name, "worker.log", work):
                state = (work / "worker.log").read_text("utf8", "replace")
                print(state.strip().splitlines()[-1:], flush=True)
                if "EXIT" in state:
                    break
        fetch(name, "results.jsonl", work)
        fetch(name, "server.log", work)
    finally:
        print(cli("stop", "-s", name, check=False), flush=True)
    end = datetime.now(timezone.utc)
    after = balance()
    session = dict(start=start.isoformat(), end=end.isoformat(), cu_before=before, cu_after=after, gpu="T4")
    with (work / "colab_sessions.jsonl").open("a", encoding="utf8") as f:
        f.write(json.dumps(session) + "\n")
    print(session, flush=True)
    store(sets, [json.loads(x) for x in (work / "results.jsonl").read_text("utf8").splitlines()])


def store(sets, results):
    """Write predictions only when every request of a set came back."""
    for k, s in enumerate(sets):
        rows = {r["index"]: r for r in results if r["job"] == k}
        if set(rows) != set(range(len(s["records"]))):
            raise ValueError(f"Set {k} is incomplete: {len(rows)} of {len(s['records'])}")
        s["folder"].mkdir(parents=True, exist_ok=True)
        for i, r in rows.items():
            row = {x: r[x] for x in ("index", "text", "truncated", "prompt_tokens", "output_tokens")}
            row |= dict(input_sha256=gen.fingerprint(s["records"][i]), latency_s=r["end"] - r["start"])
            (s["folder"] / f"{i:03}.json").write_text(json.dumps(row, ensure_ascii=False), "utf8")
        meta = dict(protocol=s["config"], payload_sha256=gen.fingerprint(s["records"]))
        (s["folder"] / "run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf8")


def log_session(work, start, end, before, after, hardware="Tesla T4", status="answers"):
    """Add one Colab session to the shared ledger. The CU cost is the observed difference."""
    from src.utils.compute_logger import ComputeRunRecord, append_run, load_runs

    run_id = "d34-colab-" + gen.fingerprint([str(start), str(end)])[:16]
    if run_id in {r["run_id"] for r in load_runs()}:
        return
    path = Path(work) / "results.jsonl"
    rows = [json.loads(x) for x in path.read_text("utf8").splitlines()] if path.exists() else []
    seconds = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
    output = sum(r["output_tokens"] for r in rows)
    append_run(
        ComputeRunRecord(
            run_id, "D34-pre", "eval_export", gen.MODEL + "@" + gen.REVISION, hardware, start, end,
            round(seconds / 3600, 6), sum(r["prompt_tokens"] for r in rows), output,
            round(output / seconds, 3), 0, before, after, round(before - after, 2),
            Path(work).as_posix(), status,
        )
    )
