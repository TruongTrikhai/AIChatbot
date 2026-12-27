"""Send generation requests to one Colab GPU session and store them like local predictions.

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
# Official Q4_K_M files. The hashes are the LFS object IDs published by the repository.
LARGER = {
    "qwen2.5-14b": dict(
        model="Qwen/Qwen2.5-14B-Instruct-GGUF",
        revision="b466e1f8c07172155743e8e1307507d8a4f91fbd",
        weights={
            "qwen2.5-14b-instruct-q4_k_m-00001-of-00003.gguf": "a09ea5e7b1eafb1b30b241726c3cc3c905c96f14ad41e246ffa5f44e53904f68",
            "qwen2.5-14b-instruct-q4_k_m-00002-of-00003.gguf": "21b9457d079680d284e90ef69607c4b2d8ef64a09d4729cb7b5e1357bdba41ae",
            "qwen2.5-14b-instruct-q4_k_m-00003-of-00003.gguf": "c8d37006760a387a35216e070e6664d7da927f10be8eb870fef2e3d4833d9976",
        },
    ),
    "qwen3-14b": dict(
        model="Qwen/Qwen3-14B-GGUF",
        revision="530227a7d994db8eca5ab5ced2fb692b614357fd",
        weights={"Qwen3-14B-Q4_K_M.gguf": "500a8806e85ee9c83f3ae08420295592451379b4f8cf2d0f41c15dffeb6b81f0"},
    ),
}
WORKER = Path("src/training/colab_worker.py")
START = (
    "import subprocess\n"
    "with open('/content/worker.log','w') as log:\n"
    "    code=subprocess.run(['python3','-u','/content/colab_worker.py'],stdout=log,stderr=log).returncode\n"
    "    print('EXIT',code,file=log)\n"
)
# Weight files in GB (None is the 7B model), and the largest total each GPU is used for.
SIZE_GB = {None: 4.7, "qwen2.5-14b": 9.0, "qwen3-14b": 9.0}
GPUS = ((6, "T4"), (30, "A100"))
FALLBACK = {"A100": ("L4", "G4", "T4"), "L4": ("A100", "G4", "T4")}  # tried in order when Colab has no capacity


def pick_gpu(size):
    """The cheapest GPU for this model size. 14B fits a T4 but took 30 to 60 minutes there."""
    for limit, name in GPUS:
        if size <= limit:
            return name
    raise ValueError("No GPU is set for a model of this size")


def cli(*args, timeout=120, check=True):
    done = subprocess.run([CLI, *args], capture_output=True, text=True, encoding="utf8",
                          errors="replace", timeout=timeout)
    if check and done.returncode:
        raise RuntimeError((done.stdout + done.stderr)[-2000:])
    return done.stdout + done.stderr


def balance():
    return float(re.search(r"balance: ([\d.]+)", cli("usage"))[1])


def request(records, folder, *, render, system, max_new, grammar=None, retrieval,
            larger=None, context=4096, parallel=8, thinking=None, gpu=None):
    """One set of requests, with the metadata that `run_local` would have written.

    `larger` names a model in LARGER. `thinking` is only for models with that switch.
    `gpu` overrides the choice by model size.
    """
    config = gen.protocol(context=context, batch=parallel, retrieval=retrieval) | dict(
        system=system, max_new_tokens=max_new, gpu_layers=99, threads=None,
        runtime="llama.cpp b13548 CUDA 12.8 on Colab " + (gpu or pick_gpu(SIZE_GB[larger])),
    )
    if grammar:
        config["grammar"] = grammar
    if larger:
        config |= LARGER[larger]
    if thinking is not None:
        config["enable_thinking"] = thinking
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


def allocate(name, gpu):
    """Open a session and return the GPU it got."""
    choices = (gpu, *FALLBACK.get(gpu, ()))
    for choice in choices:
        try:
            cli("new", "-s", name, "--gpu", choice, timeout=300)
            print("GPU:", choice, flush=True)
            return choice
        except RuntimeError as problem:
            if "503" not in str(problem) or choice == choices[-1]:
                raise
            print(choice, "is not available", flush=True)
        except subprocess.TimeoutExpired:
            cli("stop", "-s", name, check=False)  # it may have been created after all
            if choice == choices[-1]:
                raise
            print(choice, "did not answer in time", flush=True)


def run(sets, work, minutes=40):
    """Generate every set in one session. Existing complete folders are left alone."""
    sets = [s for s in sets if not (s["folder"] / "run.json").exists()]
    if not sets:
        return
    gpu = sets[0]["config"]["runtime"].split()[-1]
    server = ("runtime", "model", "revision", "context", "parallel", "seed", "temperature")
    if len({tuple(s["config"][x] for x in server) for s in sets}) > 1:
        raise ValueError("One session runs one model with one server setting")
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    jobs = [
        dict(job=k, index=i, messages=s["render"](r), max_tokens=s["config"]["max_new_tokens"],
             grammar=s["config"].get("grammar"))
        | ({"thinking": s["config"]["enable_thinking"]} if "enable_thinking" in s["config"] else {})
        for k, s in enumerate(sets)
        for i, r in enumerate(s["records"])
    ]
    weights = sets[0]["config"].get("weights") or dict(zip(WEIGHTS, gen.HASHES, strict=True))
    spec = dict(config=sets[0]["config"], weights=weights, jobs=jobs)
    text = json.dumps(spec, ensure_ascii=False)
    if (work / "jobs.json").exists():
        sent = json.loads((work / "jobs.json").read_text("utf8"))
        used = sent["config"]["runtime"].split()[-1]
        if used in FALLBACK.get(gpu, ()):  # continue on the GPU that started these requests
            for s in sets:
                s["config"]["runtime"] = sent["config"]["runtime"]
            gpu, text = used, json.dumps(spec, ensure_ascii=False)
        if sent != json.loads(text):
            raise ValueError("Requests changed. Use a fresh directory")
    (work / "jobs.json").write_text(text, "utf8")
    # The worker runs inside a cell. Colab ends a session whose kernel looks idle, even when
    # the GPU is busy in a background process.
    (work / "start.py").write_text(START, "utf8")
    before, start = balance(), datetime.now(timezone.utc)
    name = "answers-" + start.strftime("%H%M%S")
    asked, gpu = gpu, allocate(name, gpu)
    cell = None
    try:
        if gpu != asked:  # record the GPU that really ran the requests
            for s in sets:
                s["config"]["runtime"] = s["config"]["runtime"].removesuffix(asked) + gpu
            (work / "jobs.json").write_text(json.dumps(spec, ensure_ascii=False), "utf8")
        cli("upload", "-s", name, str(work / "jobs.json"), "/content/jobs.json", timeout=300)
        cli("upload", "-s", name, WORKER.as_posix(), "/content/colab_worker.py")
        if (work / "results.jsonl").exists():  # continue an interrupted session
            cli("upload", "-s", name, str(work / "results.jsonl"), "/content/results.jsonl")
        with (work / "cell.log").open("ab") as log:
            cell = subprocess.Popen(
                [CLI, "exec", "-s", name, "-f", str(work / "start.py"), "--timeout", "0"],
                stdout=log, stderr=log,
            )
        # Files are read through the contents API. Asking the busy kernel would hang.
        limit, lost = time.monotonic() + minutes * 60, 0
        while time.monotonic() < limit:
            time.sleep(20)
            fetch(name, "results.jsonl", work)
            if fetch(name, "worker.log", work):
                lost = 0
                state = (work / "worker.log").read_text("utf8", "replace")
                print(state.strip().splitlines()[-1:], flush=True)
                if "EXIT" in state:
                    break
            else:
                lost += 1
                if lost == 6:
                    print("The session no longer answers", flush=True)
                    break
        fetch(name, "results.jsonl", work)
        fetch(name, "server.log", work)
    finally:
        if cell is not None:
            cell.kill()
        print(cli("stop", "-s", name, check=False), flush=True)
    end = datetime.now(timezone.utc)
    after = balance()
    session = dict(start=start.isoformat(), end=end.isoformat(), cu_before=before, cu_after=after, gpu=gpu)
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

    config = json.loads((Path(work) / "jobs.json").read_text("utf8"))["config"]
    run_id = "d34-colab-" + gen.fingerprint([str(start), str(end)])[:16]
    if run_id in {r["run_id"] for r in load_runs()}:
        return
    path = Path(work) / "results.jsonl"
    rows = [json.loads(x) for x in path.read_text("utf8").splitlines()] if path.exists() else []
    first, last = datetime.fromisoformat(start), datetime.fromisoformat(end)
    # A resumed set has one result file for several sessions.
    rows = [r for r in rows if first.timestamp() <= r["end"] <= last.timestamp()]
    seconds = (last - first).total_seconds()
    output = sum(r["output_tokens"] for r in rows)
    append_run(
        ComputeRunRecord(
            run_id, "D34-pre", "eval_export", config["model"] + "@" + config["revision"], hardware, start, end,
            round(seconds / 3600, 6), sum(r["prompt_tokens"] for r in rows), output,
            round(output / seconds, 3), 0, before, after, round(before - after, 2),
            Path(work).as_posix(), status,
        )
    )
