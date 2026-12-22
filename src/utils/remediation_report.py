"""Aggregate remediation D24-25 metrics without overwriting original artifacts."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from src.training import dev_generate, evaluator
from src.utils import e2e_dev_d26 as e2e
from src.utils import full_generation_d25 as d25

ROOT = Path("outputs/remediation_d24_d25")
DOC_JSON = Path("docs/gate_decisions_remediation.json")


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + "\n",
        "utf8",
    )


def read(path):
    return json.loads(path.read_text("utf8"))


def _normalized_parts(rows, arm):
    e0, oracle = e2e.baseline_records()
    records = e0 if arm == "E0" else oracle
    folder = ROOT / "generation" / f"{arm}_normalized"
    run = read(folder / "run.json")
    expected_run = dict(
        protocol=dev_generate.protocol(context=e2e.CONTEXT, batch=e2e.BATCH, retrieval="none"),
        payload_sha256=e2e.fingerprint(records),
    )
    if run != expected_run:
        raise ValueError(f"{arm} normalized protocol or inputs changed")
    predictions = [read(folder / f"{index:03}.json") for index in range(len(rows))]
    for index, (record, prediction) in enumerate(zip(records, predictions, strict=True)):
        if prediction["index"] != index or prediction["input_sha256"] != e2e.fingerprint(record):
            raise ValueError(f"{arm} normalized prediction changed")
    saved = read(d25.DAY19 / f"{arm}_scored.json")
    by_id = {row["sample_id"]: row for row in saved}
    if set(by_id) != {row["sample_id"] for row in rows}:
        raise ValueError("D19 outcomes do not match Dev")
    return folder, records, predictions, by_id


def normalized_review_sheet(rows, arm):
    """Rows whose normalized output differs byte-wise from the D19 output."""
    folder, records, predictions, by_id = _normalized_parts(rows, arm)
    changed = []
    for row, prediction in zip(rows, predictions, strict=True):
        prior = by_id[row["sample_id"]]
        if (
            prior["text"] == prediction["text"]
            and bool(prior["truncated"]) == bool(prediction["truncated"])
        ):
            continue
        action, body = evaluator.parse(prediction["text"])
        changed.append(
            dict(
                sample_id=row["sample_id"],
                expected_action=row["expected_action"],
                predicted_action=action,
                question=row["query_text"],
                reference_answer=row["reference_answer"],
                output=prediction["text"],
                body=body,
                truncated=bool(prediction["truncated"]),
            )
        )
    return changed


def create_normalized_review_record(
    rows,
    arm,
    reviewed_changes,
    *,
    reviewer="deepseek_ai",
    human_approved=0,
    reviewer_type=None,
    protocol,
    run_id,
    history=(),
):
    """Create a hash-bound approval sheet for changed normalized outputs.

    Reused D19 grades apply only to byte-identical reused outputs. Every changed
    output requires its own review entry carrying the exact output hash.
    """
    folder, records, predictions, by_id = _normalized_parts(rows, arm)
    plain = {}
    provenance = {}
    for row, prediction in zip(rows, predictions, strict=True):
        sid = row["sample_id"]
        prior = by_id[sid]
        if (
            prior["text"] == prediction["text"]
            and bool(prior["truncated"]) == bool(prediction["truncated"])
        ):
            plain[sid] = prior["grade"]
            provenance[sid] = "reused_codex_ai_d19"
        else:
            if sid not in reviewed_changes:
                raise ValueError(f"Changed output has no review mark: {arm} {sid}")
            entry = reviewed_changes[sid]
            if not isinstance(entry, dict) or "mark" not in entry:
                raise ValueError(
                    f"Changed output requires a hash-bound review entry: {arm} {sid}"
                )
            if entry.get("output_sha256") != d25.output_hash(prediction):
                raise ValueError(
                    f"Changed output review hash does not match current output: {arm} {sid}"
                )
            plain[sid] = entry["mark"]
            provenance[sid] = entry.get("reviewer", reviewer)
    reviewers = sorted(set(provenance.values()))
    document = d25.create_review_record(
        rows,
        predictions,
        plain,
        reviewer="+".join(reviewers),
        reviewer_type=reviewer_type or ("human" if human_approved else "ai"),
        human_approved=human_approved,
        protocol=protocol,
        run_id=run_id,
        records=records,
        history=history,
    )
    document["provenance"] = provenance
    write(folder / "marks_bound.json", document)
    write(folder / "marks_provenance.json", provenance)
    return document


def bind_normalized_marks(rows, arm, approval):
    """Bind a hash-bound approval sheet to normalized outputs; reject plain marks."""
    folder, records, predictions, by_id = _normalized_parts(rows, arm)
    del by_id
    if not isinstance(approval, dict) or approval.get("schema") != d25.BOUND_SCHEMA_V2:
        raise ValueError("A hash-bound review record is required; re-review the outputs")
    document = d25.bind_marks(
        rows,
        predictions,
        approval,
        records=records,
        protocol=approval.get("protocol"),
        run_id=approval.get("run_id"),
    )
    write(folder / "marks_bound.json", document)
    if isinstance(document.get("provenance"), dict):
        write(folder / "marks_provenance.json", document["provenance"])
    return document


def _normalized_arm(rows, arm):
    folder, records, predictions, by_id = _normalized_parts(rows, arm)
    del by_id
    path = folder / "marks_bound.json"
    if not path.exists():
        raise ValueError(f"Normalized {arm} marks are not bound/reviewed yet")
    document = read(path)
    d25.validate_marks(rows, predictions, document, records=records)
    outcomes = d25.e6_outcomes(rows, predictions, document, records=records)
    return outcomes, predictions, document, records


def _privacy_trim_metrics(metrics):
    return {
        key: value
        for key, value in metrics.items()
        if key not in {"slices"}
    }


def stage_failures(rows, outputs, outcomes):
    """Count failures by component stage; categories overlap and are diagnostic."""
    counts = Counter()
    reason_counts = Counter()
    branch_counts = Counter()
    for row, output, outcome in zip(rows, outputs, outcomes, strict=True):
        action, _ = evaluator.parse(output["text"])
        branch = output["branch"]
        reason = output["meta"].get("reason_code")
        branch_counts[branch] += 1
        if reason:
            reason_counts[reason] += 1
        if outcome.success:
            continue
        if branch == "direct":
            if action != row["expected_action"]:
                counts["router_direct_action"] += 1
            else:
                counts["content_or_body"] += 1
        elif branch == "exact_lookup":
            counts["exact_lookup"] += 1
        elif branch == "calculator":
            counts["calculator"] += 1
        elif branch == "retrieval_generation_verifier":
            if reason in {"invalid_output", "insufficient_evidence", "not_retrieved"}:
                counts["generation_selection"] += 1
            elif reason in {
                "missing_exception_basis",
                "incomplete_provision",
                "contradiction",
                "unproven_claim",
                "inactive_version",
                "unknown_document",
            }:
                counts["verifier_or_l4"] += 1
                if reason == "missing_exception_basis":
                    counts["verifier_or_l4_missing_exception_basis"] += 1
                if reason == "incomplete_provision":
                    counts["verifier_or_l4_incomplete_provision"] += 1
            elif action != row["expected_action"]:
                counts["router_or_verifier_action"] += 1
            else:
                counts["content_or_body"] += 1
        else:
            counts["other"] += 1
    return dict(
        branches=dict(branch_counts),
        reasons=dict(reason_counts),
        stage_failures=dict(counts),
    )


def transitions(rows, old, new):
    table = Counter()
    by_action = {}
    for row, left, right in zip(rows, old, new, strict=True):
        left_s, right_s = left.success, right.success
        key = (
            "both_success"
            if left_s and right_s
            else "e6_only"
            if left_s
            else "e2e_only"
            if right_s
            else "both_fail"
        )
        table[key] += 1
        action = by_action.setdefault(
            row["expected_action"],
            Counter(both_success=0, e6_only=0, e2e_only=0, both_fail=0),
        )
        action[key] += 1
    return {
        "counts": dict(table),
        "by_expected_action": {key: dict(value) for key, value in sorted(by_action.items())},
    }


def context_packing_report(rows):
    count = None
    try:
        e2e._ensure_vendor()
        from src.rag.expansion import qwen_counter

        count = qwen_counter()
    except Exception:
        count = None
    requests = read(d25.E6 / "requests.json")
    old_predictions = d25.load_predictions(requests)
    old_accounting = (
        d25.context_accounting(requests, count)
        if count is not None
        else dict(error="qwen tokenizer unavailable")
    )
    old_prompt_4096 = d25.prompt_budget(old_predictions, context=4096)
    old_prompt_2048 = d25.prompt_budget(old_predictions, context=2048)
    e2e_outputs = read(e2e.E2E / "outputs.json")
    selection_outputs = [
        output
        for output in e2e_outputs
        if output["branch"] == "retrieval_generation_verifier"
    ]
    e2e_budget = dict(
        n=len(selection_outputs),
        context=e2e.CONTEXT,
        max_new_tokens=e2e.MAX_NEW,
        over_limit=sum(
            output["prompt_tokens"] + e2e.MAX_NEW > e2e.CONTEXT
            for output in selection_outputs
        ),
        max_prompt_tokens=max(
            (output["prompt_tokens"] for output in selection_outputs), default=0
        ),
        max_prompt_plus_new=max(
            (output["prompt_tokens"] + e2e.MAX_NEW for output in selection_outputs),
            default=0,
        ),
        truncated=sum(bool(output["truncated"]) for output in selection_outputs),
        prompt_tokens_total=sum(output["prompt_tokens"] for output in selection_outputs),
        output_tokens_total=sum(output["output_tokens"] for output in selection_outputs),
    )
    e2e_context = dict(error="qwen tokenizer unavailable")
    if count is not None:
        from src.utils import e2e_dev_d26
        from src.rag.vector_store import VectorStore

        with VectorStore() as store:
            prepared = read(e2e.E2E / "prepared.json")
            selection_requests = e2e_dev_d26.build_selection_requests(rows, prepared, store)
            serialized_tokens = 0
            content_tokens = 0
            max_serialized = 0
            max_content = 0
            per_row = []
            for request in selection_requests:
                payload = request["payload"]
                passages = payload["passages"]
                content = "\n".join(passages.values())
                serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
                ct = count(content)
                st = count(serialized)
                content_tokens += ct
                serialized_tokens += st
                max_content = max(max_content, ct)
                max_serialized = max(max_serialized, st)
                per_row.append((ct, st))
            e2e_context = dict(
                n=len(selection_requests),
                content_tokens_total=content_tokens,
                serialized_tokens_total=serialized_tokens,
                json_overhead_tokens_total=serialized_tokens - content_tokens,
                max_content_tokens=max_content,
                max_serialized_tokens=max_serialized,
                serialized_over_2400=sum(st > 2400 for _, st in per_row),
            )
    return {
        "e6_old_context": old_accounting,
        "e6_old_prompt_at_4096": old_prompt_4096,
        "e6_old_prompt_at_2048": old_prompt_2048,
        "e2e_selection_prompt_at_4096": e2e_budget,
        "e2e_selection_context": e2e_context,
    }


def build_report(rows=None):
    rows = d25.load_snapshot_dev() if rows is None else rows
    e0_old = d25.d19_outcomes(rows, "E0")
    oracle_old = d25.d19_outcomes(rows, "Oracle")
    e0, e0_pred, e0_doc, e0_records = _normalized_arm(rows, "E0")
    oracle, oracle_pred, oracle_doc, oracle_records = _normalized_arm(rows, "Oracle")
    requests = read(d25.E6 / "requests.json")
    profiles = read(d25.E6 / "profiles.json")
    manifest = read(d25.E6 / "manifest.json")
    d25.verify_manifest(rows, manifest, profiles, requests)
    e6_pred = d25.load_predictions(requests)
    e6_doc = read(d25.BOUND_MARKS)
    e6 = d25.e6_outcomes(rows, e6_pred, e6_doc, records=requests)
    if sum(outcome.success for outcome in e6) != 67:
        raise ValueError("Original controlled E6 baseline changed, expected 67/120")
    e2e_summary, e2e_outcomes = e2e.score_phase(rows)
    e2e_outputs = read(e2e.E2E / "outputs.json")
    e2e_lock = read(e2e.E2E / "lock.json")
    e2e_marks_doc = read(e2e.E2E / "marks_bound.json")
    e2e_records = e2e.validate_inference_document(rows, read(e2e.E2E / "inference.json"))
    prepared = read(e2e.E2E / "prepared.json")
    e2e.validate_prepared_document(prepared, e2e_records)
    e2e.validate_output_lock(
        e2e_records, e2e_outputs, e2e_lock, protocol=e2e.selection_protocol(), prepared=prepared
    )

    old_report = read(Path("docs/gate_decisions.json"))
    e0_protocol = read(ROOT / "generation/E0_normalized/run.json")["protocol"]
    oracle_protocol = read(ROOT / "generation/Oracle_normalized/run.json")["protocol"]
    e6_protocol = manifest["protocol"]
    e2e_protocol = e2e_lock["protocol"]
    shared = {
        "E0_normalized": e2e.shared_protocol(e0_protocol),
        "Oracle_normalized": e2e.shared_protocol(oracle_protocol),
        "E6_controlled": e2e.shared_protocol(e6_protocol),
        "E6_e2e": e2e.shared_protocol(e2e_protocol),
    }
    normalized = len({json.dumps(value, sort_keys=True) for value in shared.values()}) == 1
    if not normalized:
        raise ValueError("Compared arms do not share context/batch protocol")

    router = d25.router_audit(rows)
    router_summary = d25.router_summary(router)
    errors = stage_failures(rows, e2e_outputs, e2e_outcomes)
    transitions_block = transitions(rows, e6, e2e_outcomes)
    paired = {
        "E2E_minus_E0": evaluator.paired_bootstrap(e0, e2e_outcomes),
        "E2E_minus_Oracle": evaluator.paired_bootstrap(oracle, e2e_outcomes),
        "E2E_minus_E6_controlled": evaluator.paired_bootstrap(e6, e2e_outcomes),
        "E6_controlled_minus_Oracle": evaluator.paired_bootstrap(oracle, e6),
        "E6_controlled_minus_E0": evaluator.paired_bootstrap(e0, e6),
    }

    def metrics_for(outcomes, preds, marks=None):
        return d25.summarize_arm(outcomes, preds, marks)

    def normalized_provenance(arm):
        path = ROOT / "generation" / f"{arm}_normalized" / "marks_provenance.json"
        return dict(Counter(read(path).values())) if path.exists() else {}

    e0_review = normalized_provenance("E0")
    oracle_review = normalized_provenance("Oracle")
    e0_changed = sum(
        not (
            read(ROOT / "generation/E0_normalized" / f"{i:03}.json")["text"]
            == {x["sample_id"]: x for x in read(d25.DAY19 / "E0_scored.json")}[row["sample_id"]][
                "text"
            ]
        )
        for i, row in enumerate(rows)
    )
    oracle_changed = sum(
        not (
            read(ROOT / "generation/Oracle_normalized" / f"{i:03}.json")["text"]
            == {x["sample_id"]: x for x in read(d25.DAY19 / "Oracle_scored.json")}[
                row["sample_id"]
            ]["text"]
        )
        for i, row in enumerate(rows)
    )
    e2e_by_slice = {
        field: d25.slice_success(rows, e2e_outcomes, field)
        for field in (
            "expected_action",
            "topic",
            "difficulty",
            "temporal_regime",
            "evidence_cardinality",
        )
    }
    report = dict(
        day="remediation_d24_d25",
        generated_at=datetime.now(timezone.utc).isoformat(),
        n=len(rows),
        review={
            "e6_reviewer": {"name": e6_doc["reviewer"], "human_approved": e6_doc["human_approved"]},
            "e2e_reviewer": {
                "name": e2e_marks_doc["reviewer"],
                "human_approved": e2e_marks_doc["human_approved"],
            },
            "e0_normalized_review_provenance": e0_review,
            "oracle_normalized_review_provenance": oracle_review,
            "human_review_performed": False,
            "note": (
                "Bang diem la do AI cham tren Dev (codex_ai goc; deepseek_ai cho dong thay doi/"
                "E2E); chua co nguoi duyet doc lap. Dong giong het ban D19 duoc tai su dung ma cu."
            ),
        },
        protocol_normalization=dict(
            normalized=normalized,
            context=e2e.CONTEXT,
            parallel=e2e.BATCH,
            max_new_tokens=e2e.MAX_NEW,
            shared_fields=list(e2e.SHARED_PROTOCOL_FIELDS),
            arms=shared,
            note=(
                "E0/Oracle duoc chay lai voi context 4096, batch 6, max_new_tokens 192; "
                "E6 controlled da dung 4096/6; E6 E2E dung selection server cung 4096/6."
            ),
        ),
        arms=dict(
            E0=dict(
                historical=_privacy_trim_metrics(old_report["arms"]["E0"]),
                normalized=metrics_for(e0, e0_pred, e0_doc["marks"]),
                outputs_changed_from_d19=e0_changed,
                normalized_successes_match_d19=all(
                    a.success == b.success for a, b in zip(e0_old, e0, strict=True)
                ),
            ),
            Oracle=dict(
                historical=_privacy_trim_metrics(old_report["arms"]["Oracle"]),
                normalized=metrics_for(oracle, oracle_pred, oracle_doc["marks"]),
                outputs_changed_from_d19=oracle_changed,
                normalized_successes_match_d19=all(
                    a.success == b.success for a, b in zip(oracle_old, oracle, strict=True)
                ),
            ),
            E6_controlled=dict(
                metrics=metrics_for(e6, e6_pred, e6_doc),
                binding_schema=e6_doc["schema"],
                preserved_baseline=True,
            ),
            E6_e2e=dict(
                metrics=e2e_summary,
                binding_schema=e2e_marks_doc["schema"],
                reviewer=e2e_marks_doc["reviewer"],
                branches=errors["branches"],
                lock_sha256=e2e_lock["outputs_sha256"],
                requests_sha256=e2e_lock["requests_sha256"],
            ),
        ),
        paired=paired,
        context_accounting=context_packing_report(rows),
        router=dict(
            **router_summary,
            diagnostic_only=True,
        ),
        errors=dict(
            e2e=errors,
            e2e_failure_breakdown=d25.failure_breakdown(e2e_outcomes),
            e2e_action_confusion=d25.action_confusion(rows, e2e_outcomes),
            e2e_vs_e6_controlled=transitions_block,
            e2e_slices=e2e_by_slice,
            preparation_traces=dict(
                expanded_chunks_total=sum(
                    entry["trace"].get("expanded_chunks", 0)
                    for entry in prepared["contexts"]
                ),
                candidate_rows=sum(bool(entry["candidates"]) for entry in prepared["contexts"]),
                max_candidates=max(len(entry["candidates"]) for entry in prepared["contexts"]),
            ),
        ),
        gate_a=dict(
            gate_b_open=False,
            e6_controlled_successes=sum(outcome.success for outcome in e6),
            e2e_successes=sum(outcome.success for outcome in e2e_outcomes),
            e6_not_worse_than_oracle_supported=False,
            e6_minus_oracle_ci95=paired["E6_controlled_minus_Oracle"]["overall_success"]["ci95"],
            interpretation=(
                "E6 controlled chi cao hon Oracle tren mau nhung CI 95% chua khoang 0; "
                "khong du co so ket luan khong thua Oracle. E2E day du rot manh vi dinh tuyen, "
                "kiem chung/expander L4 va cau tra loi truc tiep; giu Gate B dong."
            ),
        ),
    )
    # Private per-row comparison for error analysis; never published in docs.
    private = []
    for row, left, right, output in zip(rows, e6, e2e_outcomes, e2e_outputs, strict=True):
        private.append(
            dict(
                sample_id=row["sample_id"],
                expected_action=row["expected_action"],
                topic=row["topic"],
                e6_success=left.success,
                e2e_success=right.success,
                e2e_predicted_action=right.predicted,
                e2e_branch=output["branch"],
                e2e_reason_code=output["meta"].get("reason_code"),
                e6_grade=e6_doc["marks"][row["sample_id"]]["mark"],
                e2e_grade=e2e_marks_doc["marks"][row["sample_id"]]["mark"],
            )
        )
    write(ROOT / "comparison_per_row.json", private)
    write(Path("docs/gate_decisions_remediation.json"), report)
    write(ROOT / "summary_remediation.json", report)
    return report


def main():
    report = build_report()
    print(
        json.dumps(
            {
                "arms": {
                    key: value.get("metrics", value).get("successes")
                    for key, value in report["arms"].items()
                },
                "gate_a": report["gate_a"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
