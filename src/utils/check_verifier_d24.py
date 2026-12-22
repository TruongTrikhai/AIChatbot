"""D24 semantic-verifier evaluation on the fictional, still-unreviewed D16 cases.

Usage (from the repository root, using the CUDA interpreter that has torch):
  outputs/day12/cuda/Scripts/python.exe -X utf8 -m src.utils.check_verifier_d24 --phase nli
  outputs/day12/cuda/Scripts/python.exe -X utf8 -m src.utils.check_verifier_d24 --phase rubric
  outputs/day12/cuda/Scripts/python.exe -X utf8 -m src.utils.check_verifier_d24 --phase summarize

The 56 case labels are *draft* (review_status=pending_human). Numbers are therefore
provisional, are split into threshold calibration (even claim ids: 17 reachable cases)
and reporting (odd claim ids: 17 reachable cases), and must not gate training data.
"""

from __future__ import annotations

# Imports intentionally follow the local sys.path setup below.
# ruff: noqa: E402

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# The local CUDA interpreter is intentionally minimal. CPU libraries remain in .venv.
_CPU_SITE = ROOT / ".venv" / "Lib" / "site-packages"
if _CPU_SITE.is_dir() and str(_CPU_SITE) not in sys.path:
    sys.path.append(str(_CPU_SITE))

from src.rag.semantic import (
    RUBRIC_SYSTEM,
    RUBRIC_VERSION,
    RubricJudge,
    Thresholds,
    aggregate_nli_scores,
    classify_scores,
    confusion_matrix,
    macro_f1,
    matrix_rates,
    softmax3,
)
from src.utils.compute_logger import ComputeRunRecord, append_run, load_runs
from src.utils.verifier_cases import CORPUS, cases, evaluate

OUT = ROOT / "outputs/day24/verifier_eval"
NLI_MODEL = ROOT / "outputs/day24/models/nli-mdeberta"
QWEN_ROOT = ROOT / "outputs/day11"
REACHABLE_LEVELS = ("L3", "L4")


def _now():
    return datetime.now(timezone.utc)


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _semantic_ids(samples):
    report, predictions = evaluate(samples)
    return [
        item["claim"]["claim_id"]
        for item, pred in zip(samples, predictions, strict=True)
        if pred["level"] in REACHABLE_LEVELS
    ]


def split_ids(ids):
    """Frozen deterministic split: even claim ids calibrate, odd ids report."""
    calibration, reporting = [], []
    for claim_id in ids:
        if int(claim_id.removeprefix("V")) % 2 == 0:
            calibration.append(claim_id)
        else:
            reporting.append(claim_id)
    return calibration, reporting


def _ledger(run_id, model_revision, hardware, started, ended, input_tokens, output_tokens,
            peak_mb, artifact, status, seconds):
    rows = load_runs()
    cu = float(rows[-1]["cu_after"]) if rows else 0.0
    record = ComputeRunRecord(
        run_id=run_id,
        day="D24",
        stage="local_gpu",
        model_revision=model_revision,
        hardware=hardware,
        started_at=started.isoformat(),
        ended_at=ended.isoformat(),
        gpu_hours=round(seconds / 3600, 6),
        input_tokens=int(input_tokens),
        output_tokens=int(output_tokens),
        tokens_per_second=round(input_tokens / seconds, 3) if seconds > 0 else 0.0,
        peak_vram_mb=int(peak_mb),
        cu_before=cu,
        cu_after=cu,
        cu_used=0.0,
        artifact_path=str(artifact.relative_to(ROOT)).replace("\\", "/"),
        status=status,
    )
    append_run(record)


def phase_nli():
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    started = _now()
    t0 = time.perf_counter()
    torch.cuda.reset_peak_memory_stats()
    tokenizer = AutoTokenizer.from_pretrained(str(NLI_MODEL))
    model = AutoModelForSequenceClassification.from_pretrained(str(NLI_MODEL)).to("cuda").eval()
    samples = cases()
    semantic_ids = _semantic_ids(samples)
    by_id = {s["claim"]["claim_id"]: s for s in samples}
    results = []
    token_count = 0
    pair_count = 0
    with torch.inference_mode():
        for claim_id in semantic_ids:
            claim = by_id[claim_id]["claim"]
            text = claim["claim_text"]
            passages = [CORPUS[c["chunk_id"]]["verbatim_text"] for c in claim["citations"]]
            pairs = [(p, text) for p in passages]
            enc = tokenizer(
                [p for p, _ in pairs], [h for _, h in pairs],
                return_tensors="pt", padding=True, truncation=True, max_length=512,
            )
            token_count += int(enc["attention_mask"].sum().item())
            logits = model(**{k: v.to("cuda") for k, v in enc.items()}).logits.float()
            per = [softmax3(row) for row in logits.cpu().tolist()]
            joined = " ".join(passages)
            enc2 = tokenizer(
                [joined], [text], return_tensors="pt", padding=True,
                truncation=True, max_length=512,
            )
            token_count += int(enc2["attention_mask"].sum().item())
            logits2 = model(**{k: v.to("cuda") for k, v in enc2.items()}).logits.float()
            concat = softmax3(logits2.cpu().tolist()[0])
            pair_count += len(pairs) + 1
            results.append({
                "claim_id": claim_id,
                "group": by_id[claim_id]["group"],
                "expected": by_id[claim_id]["expected"],
                "passages": passages,
                "per_passage": [list(row) for row in per],
                "concatenated": list(concat),
                "scores": aggregate_nli_scores(per, concat),
            })
    seconds = time.perf_counter() - t0
    ended = _now()
    peak = int(torch.cuda.max_memory_allocated() / (1024 * 1024))
    revision = (NLI_MODEL / "REVISION").read_text(encoding="utf-8").strip()
    OUT.mkdir(parents=True, exist_ok=True)
    _write_json(OUT / "nli_scores.json", {"revision": revision, "model": "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli", "items": results})
    meta = {
        "model": "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli",
        "revision": revision,
        "cases": len(results),
        "sequence_pairs": pair_count,
        "input_tokens": token_count,
        "seconds": round(seconds, 3),
        "peak_vram_mb": peak,
        "started_at": started.isoformat(),
        "ended_at": ended.isoformat(),
    }
    _write_json(OUT / "nli_meta.json", meta)
    stamp = started.strftime("%Y%m%dT%H%M%SZ")
    _ledger(
        f"{stamp}-verifier-nli", f"MoritzLaurer/mDeBERTa-v3-base-mnli-xnli@{revision[:12]}",
        "RTX3050-Laptop", started, ended, token_count, 0, peak,
        OUT / "nli_scores.json", "d24_nli_34_fictional_cases_provisional", seconds,
    )
    print(json.dumps(meta, ensure_ascii=False))


@contextmanager
def qwen_server(log_path):
    """Start the local Qwen GGUF server (same flags as check_baseline) for one phase."""
    socket_bind = socket.socket()
    socket_bind.bind(("127.0.0.1", 0))
    port = socket_bind.getsockname()[1]
    socket_bind.close()
    key = secrets.token_urlsafe(32)
    args = [
        str(QWEN_ROOT / "bin/llama-server.exe"),
        "-m", str(QWEN_ROOT / "qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf"),
        "-dev", "Vulkan1", "-ngl", "18", "-t", "8", "-c", "4096", "-np", "1",
        "--host", "127.0.0.1", "--port", str(port),
    ]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log = log_path.open("wb")
    env = {**os.environ, "LLAMA_API_KEY": key}
    process = subprocess.Popen(args, stdout=log, stderr=log, env=env,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    url = f"http://127.0.0.1:{port}"
    usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
    try:
        for _ in range(120):
            if process.poll() is not None:
                raise RuntimeError("llama-server exited; see " + str(log_path))
            try:
                with urlopen(url + "/health", timeout=2) as stream:
                    if json.load(stream).get("status") == "ok":
                        break
            except OSError:
                pass
            time.sleep(1)
        else:
            raise TimeoutError("llama-server did not become healthy")

        def generate(messages, schema):
            if process.poll() is not None:
                raise RuntimeError("llama-server exited")
            payload = {
                "messages": messages,
                "temperature": 0,
                "max_tokens": 120,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "verdict", "schema": schema},
                },
            }
            request = Request(
                url + "/v1/chat/completions",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
            )
            with urlopen(request, timeout=180) as stream:
                result = json.load(stream)
            usage["calls"] += 1
            usage["prompt_tokens"] += int(result["usage"]["prompt_tokens"])
            usage["completion_tokens"] += int(result["usage"]["completion_tokens"])
            return result["choices"][0]["message"]["content"]

        yield generate, usage
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
        log.close()


def _peak_from_nvidia():
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip().splitlines()
        return int(out[0].strip()) if out else 0
    except Exception:
        return 0


def phase_rubric():
    started = _now()
    t0 = time.perf_counter()
    samples = cases()
    semantic_ids = set(_semantic_ids(samples))
    semantic_rows = [s for s in samples if s["claim"]["claim_id"] in semantic_ids]
    peak = [0]
    with qwen_server(OUT / "qwen_server.log") as (generate, usage):
        class PeakSampler:
            pass

        def tracked(messages, schema):
            peak[0] = max(peak[0], _peak_from_nvidia())
            return generate(messages, schema)

        judge = RubricJudge(tracked)
        report, predictions = evaluate(semantic_rows, judge=judge)
        peak[0] = max(peak[0], _peak_from_nvidia())
    seconds = time.perf_counter() - t0
    ended = _now()
    by_id = {s["claim"]["claim_id"]: s for s in semantic_rows}
    rows_out = []
    for (claim_id, pred) in zip(
        [s["claim"]["claim_id"] for s in semantic_rows], predictions, strict=True
    ):
        rows_out.append({
            "claim_id": claim_id,
            "group": by_id[claim_id]["group"],
            "expected": by_id[claim_id]["expected"],
            "verdict": pred["verdict"],
            "reason_code": pred["reason_code"],
            "level": pred["level"],
        })
    history = list(getattr(judge, "history", []))
    meta = {
        "model": "Qwen2.5-7B-Instruct GGUF Q4_K_M (local llama-server, Vulkan1, 18 layers)",
        "prompt_version": RUBRIC_VERSION,
        "prompt_sha256": hashlib.sha256(RUBRIC_SYSTEM.encode()).hexdigest(),
        "cases": len(rows_out),
        "calls": usage["calls"],
        "prompt_tokens": usage["prompt_tokens"],
        "completion_tokens": usage["completion_tokens"],
        "repairs": getattr(judge, "repairs", 0),
        "seconds": round(seconds, 3),
        "peak_vram_mb_sampled": peak[0],
        "started_at": started.isoformat(),
        "ended_at": ended.isoformat(),
    }
    _write_json(OUT / "rubric_predictions.json", {"meta": meta, "items": rows_out, "history": history})
    _write_json(OUT / "rubric_meta.json", meta)
    stamp = started.strftime("%Y%m%dT%H%M%SZ")
    _ledger(
        f"{stamp}-verifier-rubric", "Qwen2.5-7B-Instruct-GGUF@bb5d59e-Q4_K_M",
        "RTX3050-Laptop+i5-12500H", started, ended, usage["prompt_tokens"],
        usage["completion_tokens"], peak[0], OUT / "rubric_predictions.json",
        "d24_rubric_34_fictional_cases_provisional", seconds,
    )
    print(json.dumps(meta, ensure_ascii=False))


def _matrix_block(expected, predicted):
    matrix = confusion_matrix(expected, predicted)
    return {"matrix": matrix, "rates": matrix_rates(matrix), "macro_f1": macro_f1(matrix)}


def _judge_factory(scores_by_id, thresholds):
    def judge(claim, question, facts, passages):
        return classify_scores(scores_by_id[claim.claim_id], thresholds)
    return judge


def phase_summarize():
    samples = cases()
    semantic_ids = _semantic_ids(samples)
    calibration_ids, reporting_ids = split_ids(semantic_ids)
    semantic_rows = [s for s in samples if s["claim"]["claim_id"] in set(semantic_ids)]
    by_id = {s["claim"]["claim_id"]: s for s in semantic_rows}
    nli = json.loads((OUT / "nli_scores.json").read_text(encoding="utf-8"))
    nli_meta = json.loads((OUT / "nli_meta.json").read_text(encoding="utf-8"))
    scores = {item["claim_id"]: item["scores"] for item in nli["items"]}

    def eval_nli(rows, thresholds):
        return evaluate(rows, judge=_judge_factory(scores, thresholds))

    candidates = sorted({0.0, 0.5, 1.0} | {
        round(v, 6) for cid in calibration_ids
        for v in (scores[cid]["supported"], scores[cid]["contradicted"])
    })
    cal_rows = [by_id[cid] for cid in calibration_ids]
    best = None
    for ts in candidates:
        for tc in candidates:
            thresholds = Thresholds(supported=ts, contradicted=tc)
            report, _ = eval_nli(cal_rows, thresholds)
            matrix = report["matrix"]
            f1 = macro_f1(matrix)
            fs = report["false_support_rate"]
            fr = report["false_rejection_rate"]
            key = (round(f1, 9), -fs, -fr, ts, tc)
            if best is None or key > best[0]:
                best = (key, thresholds, f1)
    thresholds = best[1]

    cal_report, cal_pred = eval_nli(cal_rows, thresholds)
    report_rows = [by_id[cid] for cid in reporting_ids]
    report_report, report_pred = eval_nli(report_rows, thresholds)
    all_report, all_pred = eval_nli(semantic_rows, thresholds)

    # Rubric predictions (saved in the rubric phase).
    rubric = json.loads((OUT / "rubric_predictions.json").read_text(encoding="utf-8"))
    rubric_by_id = {item["claim_id"]: item for item in rubric["items"]}
    rubric_meta = rubric["meta"]
    rubric_expected = [s["expected"] for s in semantic_rows]
    rubric_pred = [rubric_by_id[s["claim"]["claim_id"]]["verdict"] for s in semantic_rows]
    rubric_all = _matrix_block(rubric_expected, rubric_pred)
    rubric_cal = _matrix_block(
        [s["expected"] for s in cal_rows],
        [rubric_by_id[cid]["verdict"] for cid in calibration_ids],
    )
    rubric_report = _matrix_block(
        [s["expected"] for s in report_rows],
        [rubric_by_id[cid]["verdict"] for cid in reporting_ids],
    )

    # Direct L3 judge-only comparison on the 30 non-L4 cases.
    pure_ids = [s["claim"]["claim_id"] for s in semantic_rows if s["group"] != "missing_condition"]
    nli_pure = [classify_scores(scores[cid], thresholds) for cid in pure_ids]
    rubric_history = {h["claim_id"]: h["verdict"] for h in rubric.get("history", [])}
    rubric_pure = [rubric_history.get(cid, rubric_by_id[cid]["verdict"]) for cid in pure_ids]
    pure_expected = [by_id[cid]["expected"] for cid in pure_ids]

    extractive_report, extractive_pred = evaluate(semantic_rows)
    atomic = {
        "status": "provisional_pending_human_review",
        "generated_at": _now().isoformat(),
        "dataset": {
            "cases": len(samples),
            "judge_reachable_after_L1_L2": len(semantic_ids),
            "calibration": {"ids": calibration_ids, "n": len(calibration_ids)},
            "reporting": {"ids": reporting_ids, "n": len(reporting_ids)},
            "split_rule": "claim id so chan = calibration; so le = reporting (co dinh truoc khi xem ket qua)",
            "review_status": "pending_human (human_approved=0)",
            "warning": "Nhan la nhan du thao; khong duoc dung de tuyen bo kiem dinh hay loc du lieu huan luyen.",
        },
        "nli": {
            "model": nli_meta["model"], "revision": nli_meta["revision"],
            "aggregation": "max cua moi lop tren tung doan va tren van ban ghep",
            "thresholds": thresholds.model_dump(),
            "threshold_search": {"candidates_tried": len(candidates) ** 2,
                                 "objective": "macro_f1 tren calibration, tie-break giam false_support roi false_rejection"},
            "usage": nli_meta,
        },
        "rubric": {
            "model": rubric_meta["model"], "prompt_version": rubric_meta["prompt_version"],
            "prompt_sha256": rubric_meta["prompt_sha256"], "usage": rubric_meta,
        },
    }
    # Fill matrices with the real objects (avoid clever comprehensions in the summary).
    nli_cal = _matrix_block(
        [s["expected"] for s in cal_rows],
        [n["verdict"] for n in cal_pred],
    )
    nli_report = _matrix_block(
        [s["expected"] for s in report_rows],
        [n["verdict"] for n in report_pred],
    )
    nli_all = _matrix_block(
        [s["expected"] for s in semantic_rows],
        [n["verdict"] for n in all_pred],
    )
    atomic["nli"].update({"calibration": nli_cal, "reporting": nli_report, "all_34": nli_all})
    atomic["rubric"].update({"calibration": rubric_cal, "reporting": rubric_report, "all_34": rubric_all})
    atomic["nli_vs_rubric_l3_direct_30"] = {
        "note": "Chi 30 ca khong phai missing_condition; truoc cong L4 (required)",
        "nli": _matrix_block(pure_expected, nli_pure),
        "rubric": _matrix_block(pure_expected, rubric_pure),
    }
    atomic["extractive_control_34"] = _matrix_block(
        [s["expected"] for s in semantic_rows],
        [p["verdict"] for p in extractive_pred],
    )
    _write_json(OUT / "summary.json", atomic)
    print(json.dumps({
        "thresholds": thresholds.model_dump(),
        "nli_reporting": nli_report,
        "rubric_reporting": rubric_report,
        "nli_all_34": nli_all,
        "rubric_all_34": rubric_all,
    }, ensure_ascii=False, indent=2))


def _passages_for(samples):
    return {
        row["claim"]["claim_id"]: {
            CORPUS[cite["chunk_id"]]["verbatim_text"] for cite in row["claim"]["citations"]
        }
        for row in samples
    }


def _thresholds_from(rows, scores):
    candidates = sorted(
        {0.0, 0.5, 1.0}
        | {
            round(value, 6)
            for row in rows
            for value in (
                scores[row["claim"]["claim_id"]]["supported"],
                scores[row["claim"]["claim_id"]]["contradicted"],
            )
        }
    )
    best = None
    for supported in candidates:
        for contradicted in candidates:
            thresholds = Thresholds(supported=supported, contradicted=contradicted)
            report, _ = evaluate(rows, judge=_judge_factory(scores, thresholds))
            f1 = macro_f1(report["matrix"])
            key = (
                round(f1, 9),
                -report["false_support_rate"],
                -report["false_rejection_rate"],
                supported,
                contradicted,
            )
            if best is None or key > best[0]:
                best = (key, thresholds)
    return best[1]


def _mode_block(rows, judge):
    output = {}
    for mode in ("none", "supplied", "graph"):
        report, predictions = evaluate(rows, judge=judge, requirements=mode)
        errors = [
            {
                "claim_id": row["claim"]["claim_id"],
                "expected": row["expected"],
                "predicted": prediction["verdict"],
            }
            for row, prediction in zip(rows, predictions, strict=True)
            if row["expected"] != prediction["verdict"]
        ]
        block = _matrix_block(
            [row["expected"] for row in rows],
            [prediction["verdict"] for prediction in predictions],
        )
        block["errors"] = errors
        output[mode] = block
    return output


def remediation_report():
    """Recompute D24 judge-only, supplied-condition and graph-discovery results."""
    from src.utils.verifier_cases import fixture_graph

    samples = cases()
    semantic_ids = _semantic_ids(samples)
    calibration_ids, reporting_ids = split_ids(semantic_ids)
    semantic_rows = [s for s in samples if s["claim"]["claim_id"] in set(semantic_ids)]
    by_id = {s["claim"]["claim_id"]: s for s in semantic_rows}
    cal_rows = [by_id[cid] for cid in calibration_ids]
    report_rows = [by_id[cid] for cid in reporting_ids]
    nli = json.loads((OUT / "nli_scores.json").read_text(encoding="utf-8"))
    scores = {item["claim_id"]: item["scores"] for item in nli["items"]}
    rubric = json.loads((OUT / "rubric_predictions.json").read_text(encoding="utf-8"))
    rubric_history = {item["claim_id"]: item["verdict"] for item in rubric["history"]}
    old_summary = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
    thresholds = Thresholds(**old_summary["nli"]["thresholds"])
    nli_judge = _judge_factory(scores, thresholds)

    def rubric_judge(claim, question, facts, passages):
        return rubric_history[claim.claim_id]

    # Source overlap between calibration and reporting splits.
    passages = _passages_for(semantic_rows)
    calibration_sources = set().union(*(passages[cid] for cid in calibration_ids))
    reporting_sources = set().union(*(passages[cid] for cid in reporting_ids))
    shared_sources = calibration_sources & reporting_sources

    # Leave-one-primary-source-out CV for NLI threshold selection.
    primary = {
        row["claim"]["claim_id"]: row["claim"]["evidence_version_ids"][0]
        for row in semantic_rows
    }
    groups = sorted(set(primary.values()))
    cv_expected, cv_pred = [], []
    fold_details = []
    for group in groups:
        held = [row for row in semantic_rows if primary[row["claim"]["claim_id"]] == group]
        train = [row for row in semantic_rows if primary[row["claim"]["claim_id"]] != group]
        fold_thresholds = _thresholds_from(train, scores)
        _, fold_predictions = evaluate(
            held, judge=_judge_factory(scores, fold_thresholds)
        )
        cv_expected.extend(row["expected"] for row in held)
        cv_pred.extend(prediction["verdict"] for prediction in fold_predictions)
        fold_details.append(
            {
                "held_out_primary_source": group,
                "n": len(held),
                "thresholds": fold_thresholds.model_dump(),
            }
        )
    _, rubric_graph_predictions = evaluate(
        semantic_rows, judge=rubric_judge, requirements="graph"
    )
    graph_rows = []
    for row in semantic_rows:
        if row["group"] != "missing_condition":
            continue
        _, graph_prediction = evaluate(
            [row],
            judge=_judge_factory(scores, thresholds),
            requirements="graph",
        )
        standalone_report, standalone_prediction = evaluate(
            [row],
            judge=_judge_factory(scores, thresholds),
            requirements="none",
        )
        graph_rows.append(
            {
                "claim_id": row["claim"]["claim_id"],
                "graph_required": sorted(row["required"]),
                "standalone": standalone_prediction[0]["verdict"],
                "standalone_reason": standalone_prediction[0]["reason_code"],
                "graph": graph_prediction[0]["verdict"],
                "graph_reason": graph_prediction[0]["reason_code"],
                "graph_blocked_condition": (
                    graph_prediction[0]["reason_code"] == "missing_exception_basis"
                ),
                "standalone_false_support": standalone_report["false_support_rate"],
            }
        )

    report = {
        "status": "provisional_pending_human_review",
        "generated_at": _now().isoformat(),
        "dataset": {
            "cases": len(samples),
            "judge_reachable_after_L1_L2": len(semantic_ids),
            "calibration": {"ids": calibration_ids, "n": len(calibration_ids)},
            "reporting": {"ids": reporting_ids, "n": len(reporting_ids)},
            "review_status": "pending_human",
            "human_approved": 0,
            "human_review_performed": False,
        },
        "thresholds": thresholds.model_dump(),
        "threshold_status": {
            "settled_on_dev": False,
            "reason": (
                "Dev khong co nhan cap nhan dinh va 56 nhan gia lap van pending_human; "
                "nguong chi la tam thoi tren calibration gia lap, khong dung loc du lieu huan luyen."
            ),
        },
        "modes": {
            "nli": {
                "all_34": _mode_block(semantic_rows, nli_judge),
                "calibration": _mode_block(cal_rows, nli_judge),
                "reporting": _mode_block(report_rows, nli_judge),
            },
            "rubric": {
                "all_34": _mode_block(semantic_rows, rubric_judge),
                "calibration": _mode_block(cal_rows, rubric_judge),
                "reporting": _mode_block(report_rows, rubric_judge),
            },
        },
        "source_overlap": {
            "calibration_distinct_passages": len(calibration_sources),
            "reporting_distinct_passages": len(reporting_sources),
            "shared_passages": len(shared_sources),
            "reporting_overlap_rate": (
                len(shared_sources) / len(reporting_sources)
                if reporting_sources
                else 0.0
            ),
            "note": (
                "Cac doan nguon cua nhom bao cao deu xuat hien trong nhom chon nguong; "
                "chia theo claim id khong doc lap theo nguon."
            ),
        },
        "source_group_cv": {
            "method": "leave-one-primary-source-out",
            "groups": len(groups),
            "nli": _matrix_block(cv_expected, cv_pred),
            "note": "Rubric không học ngưỡng nên chỉ báo ma trận standalone toàn 34 ca, không phải CV theo nhóm nguồn.",
            "folds": fold_details,
        },
        "rubric_standalone_all_34": _matrix_block(
            [row["expected"] for row in semantic_rows],
            [rubric_history[row["claim"]["claim_id"]] for row in semantic_rows],
        ),
        "graph_discovery": {
            "fixture_graph_edges": len(fixture_graph().outgoing),
            "missing_condition_cases": graph_rows,
        },
        "rubric_graph_all_34": _matrix_block(
            [row["expected"] for row in semantic_rows],
            [prediction["verdict"] for prediction in rubric_graph_predictions],
        ),
    }
    out_dir = ROOT / "outputs/remediation_d24_d25/verifier_eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_json(out_dir / "summary_remediation.json", report)
    _write_json(ROOT / "docs/verifier_d24_remediation.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--phase", choices=["nli", "rubric", "summarize", "remediation"], default="nli"
    )
    args = parser.parse_args()
    {
        "nli": phase_nli,
        "rubric": phase_rubric,
        "summarize": phase_summarize,
        "remediation": remediation_report,
    }[args.phase]()


if __name__ == "__main__":
    main()
