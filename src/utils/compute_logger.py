"""Quản lý sổ theo dõi ngân sách Compute (200 CU Colab + Kaggle GPU hours — V21-07)."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List

from configs.settings import ComputeBudgetCaps, settings


COMPUTE_CSV_COLUMNS = [
    "run_id",
    "day",
    "stage",
    "model_revision",
    "hardware",
    "started_at",
    "ended_at",
    "gpu_hours",
    "input_tokens",
    "output_tokens",
    "tokens_per_second",
    "peak_vram_mb",
    "cu_before",
    "cu_after",
    "cu_used",
    "artifact_path",
    "status",
]

VALID_STAGES = {
    "pilot",
    "embedding",
    "reranker",
    "qlora_v1",
    "qlora_v2",
    "eval_export",
    "buffer",
    "kaggle_free",
    "local_cpu",
}


@dataclass(frozen=True)
class ComputeRunRecord:
    run_id: str
    day: str
    stage: str
    model_revision: str
    hardware: str
    started_at: str
    ended_at: str
    gpu_hours: float
    input_tokens: int
    output_tokens: int
    tokens_per_second: float
    peak_vram_mb: int
    cu_before: float
    cu_after: float
    cu_used: float
    artifact_path: str
    status: str

    def validate(self) -> None:
        if self.stage not in VALID_STAGES:
            raise ValueError(f"Invalid stage {self.stage!r}. Valid: {sorted(VALID_STAGES)}")
        if self.cu_used < 0:
            raise ValueError("cu_used không được âm.")
        if self.gpu_hours < 0:
            raise ValueError("gpu_hours không được âm.")
        if self.stage in {"kaggle_free", "local_cpu"} and self.cu_used != 0:
            raise ValueError(f"Stage {self.stage!r} phải có cu_used == 0.")


def ensure_ledger_exists(csv_path: Path | None = None) -> Path:
    path = csv_path or settings.paths.compute_budget_csv
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=COMPUTE_CSV_COLUMNS)
            writer.writeheader()
    return path


def load_runs(csv_path: Path | None = None) -> List[Dict[str, str]]:
    path = ensure_ledger_exists(csv_path)
    with path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COMPUTE_CSV_COLUMNS:
            raise ValueError(
                f"Schema mismatch in {path}: expected {COMPUTE_CSV_COLUMNS}, got {reader.fieldnames}"
            )
        return list(reader)


def summarize_cu_by_stage(csv_path: Path | None = None) -> Dict[str, float]:
    totals: Dict[str, float] = {stage: 0.0 for stage in VALID_STAGES}
    for row in load_runs(csv_path):
        stage = row["stage"]
        if stage in totals:
            totals[stage] += float(row["cu_used"])
    return totals


def append_run(
    record: ComputeRunRecord,
    csv_path: Path | None = None,
    caps: ComputeBudgetCaps | None = None,
    enforce_cap: bool = True,
) -> None:
    """Ghi một run mới vào sổ compute_budget.csv và kiểm tra trần CU theo stage & tổng."""
    record.validate()
    path = ensure_ledger_exists(csv_path)
    budget = caps or settings.compute

    if enforce_cap and record.stage not in {"kaggle_free", "local_cpu"}:
        totals = summarize_cu_by_stage(path)
        stage_after = totals[record.stage] + record.cu_used
        stage_limit = budget.stage_cap(record.stage)
        if stage_after > stage_limit + 1e-9:
            raise ValueError(
                f"Vượt trần ngân sách stage '{record.stage}': "
                f"{stage_after:.2f} CU > {stage_limit:.2f} CU. "
                "Cần ghi quyết định rút quỹ buffer rõ ràng nếu muốn tiếp tục."
            )
        colab_total = (
            sum(
                v
                for k, v in totals.items()
                if k not in {"kaggle_free", "local_cpu"}
            )
            + record.cu_used
        )
        if colab_total > budget.total_cap + 1e-9:
            raise ValueError(
                f"Vượt tổng ngân sách Colab 200 CU: {colab_total:.2f} CU > {budget.total_cap:.2f} CU."
            )

    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COMPUTE_CSV_COLUMNS)
        writer.writerow(asdict(record))
