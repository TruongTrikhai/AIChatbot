"""D31 offline scoring. Only synthetic questions and pairs from the training pool."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

NLI = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli@8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c"
ROOT = Path("outputs/day24/models/nli-mdeberta")


def infer(pairs):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    from src.rag.encode_queries import digest

    for name, expected in {
        "model.safetensors": "65af59b1ff4450b09ecbf13ca35c840dbf038b26ff8e10e5ea89ca724828ed1e",
        "tokenizer.json": "3aca3ce69a0a35aeb144a52c4f1d41c4246b8785f8f398315cc8fb6b24057810",
    }.items():
        if digest(ROOT / name) != expected:
            raise ValueError("NLI files changed")
    if (ROOT / "REVISION").read_text().strip() != NLI.split("@")[1]:
        raise ValueError("NLI revision changed")
    tok = AutoTokenizer.from_pretrained(ROOT, local_files_only=True)
    model = (
        AutoModelForSequenceClassification.from_pretrained(ROOT, local_files_only=True)
        .to("cuda")
        .eval()
    )
    values = []
    tokens = 0
    with torch.inference_mode():
        for passage, hypothesis in pairs:
            inputs = tok(passage, hypothesis, return_tensors="pt", truncation=False)
            size = inputs.input_ids.shape[1]
            if size > 512:
                raise ValueError("NLI input too long")
            tokens += size
            scores = model(**inputs.to("cuda")).logits.float().cpu().tolist()[0]
            values.append(scores)
    return dict(
        vectors=values, tokens=tokens, peak_mib=torch.cuda.max_memory_allocated() // 1048576
    )


def cached(folder, lane, payload, *, day="D31"):
    if day not in {"D31", "D32"}:
        raise ValueError("Unexpected SFT validation day")
    from src.training.teacher_pilot import digest, read, freeze
    from src.utils.compute_logger import ComputeRunRecord, append_run, check_planned_run, load_runs
    from src.utils.split_audit import MODEL

    model, worker = {
        "nli": (NLI, "src.training.sft_validation_d31"),
        "bge": (MODEL, "src.rag.encode_queries"),
    }[lane]
    token = digest([model, payload])
    path = folder / (lane + "-" + token[:16] + ".json")
    if not path.exists():
        check_planned_run("local_gpu", 0)
        env = dict(os.environ, HF_HUB_OFFLINE="1")
        env.pop("PYTHONPATH", None)
        start = datetime.now(timezone.utc)
        proc = subprocess.run(
            ["outputs/day12/cuda/Scripts/python.exe", "-m", worker],
            input=json.dumps(payload).encode(),
            stdout=subprocess.PIPE,
            env=env,
            check=True,
            timeout=300,
        )
        end = datetime.now(timezone.utc)
        result = json.loads(proc.stdout)
        meta = dict(
            model=model,
            start=start.isoformat(),
            end=end.isoformat(),
            seconds=(end - start).total_seconds(),
            tokens=result["tokens"],
            peak_mib=result["peak_mib"],
            count=len(payload),
        )
        data = dict(token=token, meta=meta, values=result["vectors"])
        freeze(path, dict(data=data, sha256=digest(data)))
    saved = read(path)
    data = saved["data"]
    meta = data["meta"]
    if (
        saved["sha256"] != digest(data)
        or data["token"] != token
        or len(data["values"]) != len(payload)
        or meta["model"] != model
    ):
        raise ValueError("Stale validation cache")
    run_id = f"{day.lower()}-{lane}-" + saved["sha256"][:16]
    runs = load_runs()
    existing = next((row for row in runs if row["run_id"] == run_id), None)
    cu = float(existing["cu_before"] if existing else runs[-1]["cu_after"])
    record = ComputeRunRecord(
        run_id,
        day,
        "local_gpu",
        model,
        "RTX 3050 Laptop GPU",
        meta["start"],
        meta["end"],
        meta["seconds"] / 3600,
        meta["tokens"],
        0,
        meta["tokens"] / meta["seconds"],
        meta["peak_mib"],
        cu,
        cu,
        0,
        path.as_posix(),
        "sft_pilot_validation",
    )
    if existing is None:
        append_run(record)
    elif ComputeRunRecord.from_row(existing) != record:
        raise ValueError("Validation cost ledger mismatch")
    return data["values"], dict(meta, run_id=run_id, sha256=saved["sha256"])


if __name__ == "__main__":
    print(json.dumps(infer(json.load(sys.stdin.buffer))))
