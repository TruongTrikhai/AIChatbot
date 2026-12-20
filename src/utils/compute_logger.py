"""Quản lý sổ theo dõi ngân sách Compute (200 CU Colab + Kaggle GPU hours — V21-07)."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from math import isclose, isfinite
from pathlib import Path

from filelock import FileLock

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
    "local_gpu",
}


FREE_STAGES = {"kaggle_free", "local_cpu", "local_gpu"}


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
        if not self.run_id.strip() or self.run_id != self.run_id.strip():
            raise ValueError("run_id trống hoặc thừa khoảng trắng.")
        for name in ("cu_used", "cu_before", "cu_after", "gpu_hours", "tokens_per_second"):
            value = getattr(self, name)
            if not isfinite(value) or value < 0:
                raise ValueError(f"{name} phải hữu hạn và không âm.")
        for name in ("input_tokens", "output_tokens", "peak_vram_mb"):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} phải là số nguyên không âm.")
        if self.stage in FREE_STAGES and self.cu_used != 0:
            raise ValueError(f"Stage {self.stage!r} phải có cu_used == 0.")
        if not isclose(self.cu_before - self.cu_after, self.cu_used, abs_tol=1e-8):
            raise ValueError("cu_before - cu_after phải khớp cu_used.")
        # Giữ đúng 17 cột. Lý do dùng dự phòng đi cùng trạng thái của lần chạy.
        if self.stage == "buffer" and not self.status.partition("| reason=")[2].strip():
            raise ValueError("Dùng buffer cần ghi lý do trong status: '<status> | reason=<lý do>'.")

    @classmethod
    def from_row(cls, row: dict[str, str]) -> ComputeRunRecord:
        if None in row or None in row.values():
            raise ValueError("Sai số cột trong sổ compute.")
        fields: dict[str, object] = dict(row)
        for name in ("cu_used", "cu_before", "cu_after", "gpu_hours", "tokens_per_second"):
            fields[name] = float(row[name])
        for name in ("input_tokens", "output_tokens", "peak_vram_mb"):
            fields[name] = int(row[name])
        record = cls(**fields)
        record.validate()
        return record


def ensure_ledger_exists(csv_path: Path | None = None) -> Path:
    path = csv_path or settings.paths.compute_budget_csv
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=COMPUTE_CSV_COLUMNS)
            writer.writeheader()
    return path


def load_runs(csv_path: Path | None = None) -> list[dict[str, str]]:
    path = ensure_ledger_exists(csv_path)
    with path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COMPUTE_CSV_COLUMNS:
            raise ValueError(
                f"Schema mismatch in {path}: expected {COMPUTE_CSV_COLUMNS}, got {reader.fieldnames}"
            )
        rows = list(reader)
    seen = set()
    for line, row in enumerate(rows, start=2):
        try:
            record = ComputeRunRecord.from_row(row)
            if record.run_id in seen:
                raise ValueError(f"Trùng run_id: {record.run_id}")
            seen.add(record.run_id)
        except ValueError as exc:
            raise ValueError(f"{path} dòng {line}: {exc}") from exc
    return rows


def _totals(rows: list[dict[str, str]]) -> dict[str, float]:
    totals = {stage: 0.0 for stage in VALID_STAGES}
    for row in rows:
        totals[row["stage"]] += float(row["cu_used"])
    return totals


def summarize_cu_by_stage(csv_path: Path | None = None) -> dict[str, float]:
    return _totals(load_runs(csv_path))


def _check_cap(stage: str, cu: float, totals: dict[str, float], caps: ComputeBudgetCaps) -> None:
    if stage in FREE_STAGES:
        return
    stage_after = totals[stage] + cu
    limit = caps.stage_cap(stage)
    if stage_after > limit + 1e-9:
        raise ValueError(
            f"Vượt trần ngân sách stage '{stage}': {stage_after:.2f} CU > {limit:.2f} CU."
        )
    if sum(totals.values()) + cu > caps.total_cap + 1e-9:
        raise ValueError(f"Vượt tổng ngân sách Colab {caps.total_cap:g} CU.")


def check_planned_run(stage: str, estimated_cu: float, csv_path: Path | None = None) -> None:
    """Kiểm tra dự toán trước khi mở runtime. Không ghi run hay đặt chỗ CU."""
    if stage not in VALID_STAGES or not isfinite(estimated_cu) or estimated_cu < 0:
        raise ValueError("Stage hoặc dự toán CU không hợp lệ.")
    if stage in FREE_STAGES and estimated_cu != 0:
        raise ValueError("Local và Kaggle phải dự toán 0 CU.")
    _check_cap(stage, estimated_cu, summarize_cu_by_stage(csv_path), settings.compute)


def append_run(
    record: ComputeRunRecord,
    csv_path: Path | None = None,
    caps: ComputeBudgetCaps | None = None,
    enforce_cap: bool = True,
) -> None:
    """Ghi một lần vào sổ. Chỉ tắt enforce_cap khi đối soát chi phí thực đã phát sinh."""
    record.validate()
    path = csv_path or settings.paths.compute_budget_csv
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(str(path) + ".lock", timeout=10):
        rows = load_runs(path)
        if any(row["run_id"] == record.run_id for row in rows):
            raise ValueError(f"Trùng run_id: {record.run_id}")
        if enforce_cap:
            _check_cap(record.stage, record.cu_used, _totals(rows), caps or settings.compute)
        with path.open("a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=COMPUTE_CSV_COLUMNS).writerow(asdict(record))
