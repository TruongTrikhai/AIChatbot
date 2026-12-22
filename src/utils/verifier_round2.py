"""Round-2 re-evaluation of the D24 semantic verifier with relevance-aware graph L4."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from src.rag.semantic import Thresholds, confusion_matrix, macro_f1, matrix_rates
from src.utils import check_verifier_d24 as cv
from src.utils.verifier_cases import cases, evaluate

ROOT = Path("outputs/remediation_round2_d24_d25/verifier_eval")
DOC = Path("docs/verifier_d24_round2.json")


def _block(expected, predicted):
    matrix = confusion_matrix(expected, predicted)
    total = sum(sum(row.values()) for row in matrix.values())
    accuracy = sum(matrix[label][label] for label in matrix) / total if total else None
    rates = matrix_rates(matrix)
    rates["accuracy"] = accuracy
    return dict(
        matrix=matrix,
        macro_f1=macro_f1(matrix),
        **rates,
    )


def _mode_eval(rows, judge, mode):
    report, predictions = evaluate(rows, judge=judge, requirements=mode)
    errors = [
        dict(
            claim_id=row["claim"]["claim_id"],
            expected=row["expected"],
            predicted=prediction["verdict"],
            reason_code=prediction["reason_code"],
        )
        for row, prediction in zip(rows, predictions, strict=True)
        if row["expected"] != prediction["verdict"]
    ]
    block = _block(
        [row["expected"] for row in rows],
        [prediction["verdict"] for prediction in predictions],
    )
    block.update(
        n=len(rows),
        false_support_rate=report["false_support_rate"],
        false_rejection_rate=report["false_rejection_rate"],
        errors=errors,
    )
    return block, predictions


def build_report():
    samples = cases()
    semantic_ids = cv._semantic_ids(samples)
    calibration_ids, reporting_ids = cv.split_ids(semantic_ids)
    semantic_rows = [s for s in samples if s["claim"]["claim_id"] in set(semantic_ids)]
    by_id = {s["claim"]["claim_id"]: s for s in semantic_rows}
    cal_rows = [by_id[cid] for cid in calibration_ids]
    report_rows = [by_id[cid] for cid in reporting_ids]
    nli_data = json.loads((cv.OUT / "nli_scores.json").read_text(encoding="utf-8"))
    scores = {item["claim_id"]: item["scores"] for item in nli_data["items"]}
    rubric_data = json.loads(
        (cv.OUT / "rubric_predictions.json").read_text(encoding="utf-8")
    )
    rubric_history = {item["claim_id"]: item["verdict"] for item in rubric_data["history"]}
    old_summary = json.loads((cv.OUT / "summary.json").read_text(encoding="utf-8"))
    thresholds = Thresholds(**old_summary["nli"]["thresholds"])
    nli_judge = cv._judge_factory(scores, thresholds)

    def rubric_judge(claim, question, facts, passages):
        return rubric_history[claim.claim_id]

    modes = {}
    for name, judge in (("nli", nli_judge), ("rubric", rubric_judge)):
        modes[name] = {}
        for split_name, rows in (
            ("all_34", semantic_rows),
            ("calibration", cal_rows),
            ("reporting", report_rows),
        ):
            modes[name][split_name] = {
                mode: _mode_eval(rows, judge, mode)[0]
                for mode in ("none", "supplied", "graph")
            }

    # Source overlap and leave-one-primary-source-out CV (same frozen method).
    passages = cv._passages_for(semantic_rows)
    calibration_sources = set().union(*(passages[cid] for cid in calibration_ids))
    reporting_sources = set().union(*(passages[cid] for cid in reporting_ids))
    shared_sources = calibration_sources & reporting_sources
    primary = {
        row["claim"]["claim_id"]: row["claim"]["evidence_version_ids"][0]
        for row in semantic_rows
    }
    groups = sorted(set(primary.values()))
    cv_expected, cv_pred = [], []
    folds = []
    for group in groups:
        held = [row for row in semantic_rows if primary[row["claim"]["claim_id"]] == group]
        train = [row for row in semantic_rows if primary[row["claim"]["claim_id"]] != group]
        fold_thresholds = cv._thresholds_from(train, scores)
        _, fold_predictions = evaluate(
            held, judge=cv._judge_factory(scores, fold_thresholds)
        )
        cv_expected.extend(row["expected"] for row in held)
        cv_pred.extend(prediction["verdict"] for prediction in fold_predictions)
        folds.append(
            dict(
                held_out_primary_source=group,
                n=len(held),
                thresholds=fold_thresholds.model_dump(),
            )
        )

    graph_details = []
    for row in semantic_rows:
        cid = row["claim"]["claim_id"]
        if row["group"] != "missing_condition" and cid not in {"V49", "V55"}:
            continue
        standalone = _mode_eval([row], nli_judge, "none")[0]
        graph = _mode_eval([row], nli_judge, "graph")[0]
        graph_details.append(
            dict(
                claim_id=cid,
                group=row["group"],
                expected=row["expected"],
                standalone=standalone,
                graph=graph,
            )
        )

    report = dict(
        status="provisional_pending_human_review",
        generated_at=datetime.now(timezone.utc).isoformat(),
        dataset=dict(
            cases=len(samples),
            judge_reachable_after_L1_L2=len(semantic_ids),
            calibration=dict(ids=calibration_ids, n=len(calibration_ids)),
            reporting=dict(ids=reporting_ids, n=len(reporting_ids)),
            review_status=Counter(row["review_status"] for row in samples),
            human_approved=0,
            human_review_performed=False,
            note=(
                "Toàn bộ nhãn 56 ca vẫn là pending_human; không có người duyệt độc lập. "
                "Đánh giá đồ thị dùng câu hỏi và nội dung đích, không dùng claim_id hay nhãn."
            ),
        ),
        thresholds=thresholds.model_dump(),
        thresholds_status="provisional_calibration_only_not_settled_on_dev",
        modes=modes,
        graph_relevance_change=dict(
            description=(
                "L4 graph condition/exception relevance now checks source text cues and "
                "question/target overlap. Pure transcription controls V49/V55 are no longer "
                "false-rejected; application questions V45/V47 remain blocked."
            ),
            fixture_cases=graph_details,
        ),
        source_overlap=dict(
            calibration_distinct_passages=len(calibration_sources),
            reporting_distinct_passages=len(reporting_sources),
            shared_passages=len(shared_sources),
            reporting_overlap_rate=(
                len(shared_sources) / len(reporting_sources) if reporting_sources else 0.0
            ),
        ),
        source_group_cv=dict(
            method="leave-one-primary-source-out",
            groups=len(groups),
            nli=_block(cv_expected, cv_pred),
            folds=folds,
        ),
        nli_thresholds_used=thresholds.model_dump(),
    )
    ROOT.mkdir(parents=True, exist_ok=True)
    DOC.parent.mkdir(parents=True, exist_ok=True)
    for path in (ROOT / "summary_round2.json", DOC):
        path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            "utf8",
        )
    return report


if __name__ == "__main__":
    result = build_report()
    print(
        json.dumps(
            {
                "nli_reporting": {
                    mode: (result["modes"]["nli"]["reporting"][mode]["accuracy"], result["modes"]["nli"]["reporting"][mode]["false_support_rate"])
                    for mode in ("none", "supplied", "graph")
                },
                "rubric_reporting": {
                    mode: (result["modes"]["rubric"]["reporting"][mode]["accuracy"], result["modes"]["rubric"]["reporting"][mode]["false_support_rate"])
                    for mode in ("none", "supplied", "graph")
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )
