"""Validate two Colab segments and charge the pilot once. No legal data or training gate."""

import argparse
from datetime import datetime
import math
from pathlib import Path
import re

from src.training import dry_run_d33 as dry
from src.training.teacher_pilot import digest, freeze, read
from src.utils.compute_logger import ComputeRunRecord, append_run, load_runs

ROOT = Path("outputs/day33")
DATA_SHA = "2c7ce73ddab075236a0a42b89255e29dc121c81296347b87349735d366b7d8aa"


def validate(first, second, proof):
    for field in (
        "base",
        "revision",
        "hardware",
        "precision",
        "trainable",
        "seed",
        "rank",
        "cuda",
        "packages",
        "max_tokens",
        "data_sha256",
        "checkpoint_bytes",
        "checkpoint_sha256",
    ):
        dry.require(first[field] == second[field], f"Changed {field}")
    dry.require(
        first["base"] == dry.BASE
        and re.fullmatch("[0-9a-f]{40}", first["revision"])
        and first["data_sha256"] == DATA_SHA
        and first["rank"] == dry.RANK
        and first["seed"] == dry.SEED
        and first["trainable"] > 0,
        "Wrong model or synthetic examples",
    )
    dry.require(
        first["checkpoint_bytes"] == proof["checkpoint_bytes"] > 0
        and first["checkpoint_sha256"] == proof["checkpoint_sha256"]
        and re.fullmatch("[0-9a-f]{64}", proof["checkpoint_sha256"])
        and re.fullmatch(r"AIChatbot-D33-synthetic-[0-9a-f]{12}", proof["folder"]),
        "Invalid Drive receipt",
    )
    for row, mode, start, end in [
        (first, "start", 1, dry.CUT),
        (second, "resume", dry.CUT + 1, dry.STEPS),
    ]:
        dry.require(
            row["mode"] == mode
            and row["first_step"] == start
            and row["last_step"] == end
            and len(row["losses"]) == end - start + 1
            and all(math.isfinite(v) and v >= 0 for v in row["losses"]),
            "Unexpected steps or loss",
        )
        dry.require(
            row["input_tokens"] > 0
            and row["output_tokens"] == 7 * (end - start + 1)
            and row["mask_checks"] == dry.STEPS
            and 0 < row["max_tokens"] <= dry.LIMIT
            and row["reserved_mb"] >= row["peak_vram_mb"] > 0
            and 0
            < row["seconds"]
            <= (
                datetime.fromisoformat(row["ended_at"]) - datetime.fromisoformat(row["started_at"])
            ).total_seconds(),
            "Missing checks or invalid resource record",
        )
    dry.require(
        datetime.fromisoformat(first["ended_at"]) <= datetime.fromisoformat(second["started_at"]),
        "Overlapping runs",
    )


def summarize(first, second, proof, before, after, hourly):
    validate(first, second, proof)
    dry.require(
        all(map(math.isfinite, (before, after, hourly))) and before >= after >= 0 and hourly > 0,
        "Invalid CU observations",
    )
    inputs = first["input_tokens"] + second["input_tokens"]
    outputs = first["output_tokens"] + second["output_tokens"]
    elapsed = first["seconds"] + second["seconds"]
    return dict(
        segments=[first, second],
        receipt_sha256=digest(proof),
        restore_verified=True,
        l4_verified="L4" in first["hardware"],
        steps=dry.STEPS,
        synthetic_only=True,
        legal_training_allowed=False,
        teacher_selected=False,
        input_tokens=inputs,
        output_tokens=outputs,
        seconds=elapsed,
        peak_vram_mb=max(first["peak_vram_mb"], second["peak_vram_mb"]),
        all_tokens_per_second=(inputs + outputs) / elapsed,
        steps_per_second=dry.STEPS / elapsed,
        cu_before=before,
        cu_after=after,
        cu_used=round(before - after, 4),
        observed_hourly=hourly,
    )


def account(report, ledger=None):
    first, last = report["segments"]
    entry = ComputeRunRecord(
        run_id="d33-pilot-" + digest([first, last])[:16],
        day="D33",
        stage="pilot",
        model_revision=first["base"] + "@" + first["revision"],
        hardware=first["hardware"],
        started_at=first["started_at"],
        ended_at=last["ended_at"],
        gpu_hours=(
            datetime.fromisoformat(last["ended_at"]) - datetime.fromisoformat(first["started_at"])
        ).total_seconds()
        / 3600,
        input_tokens=report["input_tokens"],
        output_tokens=report["output_tokens"],
        tokens_per_second=report["all_tokens_per_second"],
        peak_vram_mb=report["peak_vram_mb"],
        cu_before=report["cu_before"],
        cu_after=report["cu_after"],
        cu_used=report["cu_used"],
        artifact_path="docs/dry_run_d33.json",
        status="synthetic_restore_only",
    )
    previous = next((x for x in load_runs(ledger) if x["run_id"] == entry.run_id), None)
    if previous is None:
        append_run(entry, csv_path=ledger)
    else:
        dry.require(ComputeRunRecord.from_row(previous) == entry, "Inconsistent prior charge")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--balances", nargs=2, type=float, required=True, metavar=("BEFORE", "AFTER")
    )
    parser.add_argument("--hourly", type=float, required=True)
    args = parser.parse_args()
    report = summarize(
        *(read(ROOT / f"{name}.json") for name in ("start", "resume", "receipt")),
        *args.balances,
        args.hourly,
    )
    freeze(ROOT / "report.json", report)
    account(report)
    print("Verified synthetic steps", report["steps"], "L4", report["l4_verified"])


if __name__ == "__main__":
    main()
