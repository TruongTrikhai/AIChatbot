"""Recover checksummed D26 records from the ephemeral Colab run's stdout."""

import argparse
from datetime import datetime
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re

from src.training.teacher_pilot import ROOT, digest, freeze, prepare, read
from src.training.teacher_review import load, resources, validate
from src.utils.compute_logger import ComputeRunRecord, append_run, load_runs


def decode(text, index):
    pairs = re.findall(rf"D26\|{index}\|(\d+|SHA)\|([A-Za-z0-9+/=]+)\|END", text)
    if not pairs or pairs[-1][0] != "SHA":
        raise ValueError(f"Missing result checksum for teacher {index}")
    parts = pairs[:-1]
    if [key for key, _ in parts] != [str(i * 600) for i in range(len(parts))]:
        raise ValueError("Missing or repeated result block")
    raw = gzip.decompress(base64.b64decode("".join(v for _, v in parts), validate=True))
    if hashlib.sha256(raw).hexdigest() != pairs[-1][1]:
        raise ValueError("Damaged Colab result")
    return json.loads(raw)


def recover(path):
    text = path.read_text(encoding="utf-8-sig")
    pilot = read(ROOT / "locked.json")
    if pilot != prepare():
        raise ValueError("Pilot changed")
    for i, name in enumerate(pilot["spec"]["teachers"]):
        obj = decode(text, i)
        if obj["platform"] != "colab":
            raise ValueError("Wrong backend")
        validate(pilot, obj, name)
        freeze(ROOT / "results" / f"teacher_{i}.json", obj)
        print(name, len(obj["outputs"]))


def account(records, before, after, ledger=None):
    """Charge observed CU once per session. Per-arm times stay in the quality report."""
    if len(records) != 2 or any(record["platform"] != "colab" for record in records):
        raise ValueError("Expected two Colab outputs")
    values = [resources(record) for record in records]
    start = values[0]["started_at"]
    end = values[1]["ended_at"]
    if before < after or values[0]["ended_at"] > values[1]["started_at"]:
        raise ValueError("Inconsistent balance or overlapping teacher runs")
    seconds = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
    tokens = sum(v["output_tokens"] for v in values)
    run_id = "d26-colab-" + digest(records)[:16]
    existing = next((x for x in load_runs(ledger) if x["run_id"] == run_id), None)
    if existing:
        if (float(existing["cu_before"]), float(existing["cu_after"])) != (before, after):
            raise ValueError("Different balances already recorded")
        return
    append_run(
        ComputeRunRecord(
            run_id=run_id,
            day="D26",
            stage="pilot",
            model_revision=" + ".join(v["model_revision"] for v in values),
            hardware=values[0]["hardware"],
            started_at=start,
            ended_at=end,
            gpu_hours=round(seconds / 3600, 6),
            input_tokens=sum(v["input_tokens"] for v in values),
            output_tokens=tokens,
            tokens_per_second=round(tokens / sum(r["seconds"] for r in records), 3),
            peak_vram_mb=max(v["peak_vram_mb"] for v in values),
            cu_before=before,
            cu_after=after,
            cu_used=round(before - after, 4),
            artifact_path=(ROOT / "results").as_posix(),
            status="paired_teacher_pilot",
        ),
        csv_path=ledger,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--balances", nargs=2, type=float, metavar=("BEFORE", "AFTER"))
    args = parser.parse_args()
    recover(args.log)
    if args.balances:
        _, records = load(ROOT / "results")
        account(records, *args.balances)
