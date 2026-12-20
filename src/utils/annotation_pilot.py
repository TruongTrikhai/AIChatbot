"""Validate paired local pilot files and report aggregate metrics without question text."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
import math
from pathlib import Path
import re
from statistics import fmean

from src.ingestion.manifest import LegalManifest, load_legal_manifest


REQUIRED = {
    "answer": "required_evidence_sets",
    "calculate": "expected_calculation",
    "clarify": "required_missing_facts",
    "abstain": "abstain_reason_code",
    "escalate": "escalate_reason",
    "out_of_scope": "out_of_scope_domain",
}
REVISION_FIELDS = {
    "evidence": ("required_evidence_sets", "evidence_cardinality"),
    "action": (
        "expected_action",
        "expected_calculation",
        "required_missing_facts",
        "abstain_reason_code",
        "escalate_reason",
        "out_of_scope_domain",
    ),
    "time": (
        "query_date",
        "event_date",
        "event_start",
        "event_end",
        "applicable_date",
        "temporal_regime",
    ),
    "other": ("reference_answer", "topic", "secondary_topics", "difficulty", "is_multi_topic"),
}
VERSION = re.compile(r"([A-Z0-9-]+)_D\d+[a-z]?(?:_K\d+[a-z]?)?(?:_d[a-z]+)?_v[1-9]\d*")


def _load(path: Path, status: str) -> dict[str, dict]:
    records = {}
    for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        row = json.loads(line)
        key = row["sample_id"]
        if not key or key in records:
            raise ValueError(f"Missing or duplicate ID at line {n}")
        if row.get("pilot_only") is not True or row["split"] != "unassigned":
            raise ValueError(f"Non-pilot record at line {n}")
        if row["review_status"] != status or (status != "draft" and not row.get("reviewer")):
            raise ValueError(f"Review status mismatch at line {n}")
        records[key] = row
    return records


def _self_review_delay(draft: dict, row: dict) -> float:
    if (
        row["drafted_at"] != draft["drafted_at"]
        or row["reviewer"] != draft["annotator"]
        or row["annotator"] != draft["annotator"]
        or not row.get("self_review_notes", "").strip()
    ):
        raise ValueError("Missing or inconsistent self-review record")
    start = datetime.fromisoformat(draft["drafted_at"])
    finish = datetime.fromisoformat(row["reviewed_at"])
    if start.tzinfo is None or finish.tzinfo is None or finish > datetime.now(timezone.utc):
        raise ValueError("Invalid self-review timestamp")
    if finish - start < timedelta(hours=2):
        raise ValueError("Self-review must be at least two hours after drafting")
    return (finish - start).total_seconds()


def _evidence_dates(row: dict) -> set[date]:
    """The pilot supports one effective version for the whole inclusive event interval."""
    day = date.fromisoformat(row["applicable_date"])
    start, end = row.get("event_start"), row.get("event_end")
    if start is None and end is None:
        return {day}
    if not start or not end or row.get("event_date"):
        raise ValueError("Incomplete or ambiguous event interval")
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if not first <= day <= last:
        raise ValueError("Applicable date outside event interval")
    return {first, day, last}


def _validate_review(row: dict, manifest: LegalManifest) -> None:
    action = row["expected_action"]
    if action not in REQUIRED or not row.get(REQUIRED[action]) or not row.get("reference_answer"):
        raise ValueError("Incomplete action label")
    if row["difficulty"] not in {"easy", "medium", "hard"}:
        raise ValueError("Invalid difficulty")
    if row["topic"] not in {*manifest.topics, "out_of_scope", "multi_topic"}:
        raise ValueError("Invalid pilot topic")
    if row["temporal_regime"] not in {
        "current",
        "historical",
        "transitional",
        "missing_date",
        "out_of_coverage",
        "not_applicable",
        "upcoming_not_effective",
    }:
        raise ValueError("Invalid temporal regime")
    if row["temporal_regime"] == "missing_date" and row["applicable_date"] is not None:
        raise ValueError("Unexpected applicable date")
    if row["temporal_regime"] == "not_applicable" and action not in {"out_of_scope", "escalate"}:
        raise ValueError("Missing temporal assessment")
    if row["temporal_regime"] == "out_of_coverage":
        day = date.fromisoformat(row["applicable_date"])
        if (
            action not in {"abstain", "escalate"}
            or manifest.check_topic_coverage(row["topic"], day)[0]
        ):
            raise ValueError("Inconsistent coverage label")
    if action == "clarify" and not isinstance(row["required_missing_facts"], list):
        raise ValueError("Missing facts must be a list")
    calculation = row.get("expected_calculation")
    if action == "calculate":
        if (
            not isinstance(calculation, dict)
            or not isinstance(calculation.get("inputs"), dict)
            or not all(
                calculation.get(field) for field in ("rule_id", "rule_version", "inputs", "unit")
            )
        ):
            raise ValueError("Incomplete calculation")
        result = calculation.get("expected_result")
        try:
            if not isinstance(result, str) or not Decimal(result).is_finite():
                raise ValueError("Expected a finite decimal string")
        except InvalidOperation as exc:
            raise ValueError("Invalid decimal") from exc
    elif calculation is not None:
        raise ValueError("Unexpected calculation")

    evidence = row["required_evidence_sets"]
    if not isinstance(evidence, list) or any(
        not isinstance(group, list) or not group or len(set(group)) != len(group)
        for group in evidence
    ):
        raise ValueError("Invalid evidence set")
    size = max(map(len, evidence), default=0)
    if row["evidence_cardinality"] != ("multi" if size > 1 else "single" if size else "none"):
        raise ValueError("Incorrect evidence cardinality")
    if action in {"answer", "calculate"} and (not evidence or not row["applicable_date"]):
        raise ValueError("Missing date or evidence")
    for day in _evidence_dates(row) if evidence else ():
        effective = {
            doc.doc_number.replace("/", "-").replace("Đ", "D")
            for doc in manifest.get_effective_documents(day, row["topic"])
        }
        for group in evidence:
            for version in group:
                match = VERSION.fullmatch(version)
                if not match or match[1] not in effective:
                    raise ValueError("Invalid ID or document outside topic/date coverage")


def summarize(drafts: Path, reviewed: Path, *, self_review: bool = False) -> dict:
    before = _load(drafts, "draft")
    status = "ai_self_reviewed" if self_review else "ai_reviewed"
    after = _load(reviewed, status)
    delays = []
    if not before or before.keys() != after.keys():
        raise ValueError("Pilot files must contain the same non-empty set of IDs")
    manifest = load_legal_manifest()
    minutes = []
    revisions = 0
    reasons = Counter(dict.fromkeys(REVISION_FIELDS, 0))
    for key, draft in before.items():
        row = after[key]
        if any(
            draft[k] != row[k]
            for k in (
                "query_text",
                "scenario_group_id",
                "paraphrase_family_id",
                "minutes_per_sample",
            )
        ):
            raise ValueError("Changed case or timing")
        duration = draft["minutes_per_sample"]
        if type(duration) not in (float, int) or not math.isfinite(duration) or duration <= 0:
            raise ValueError("Invalid minutes_per_sample")
        minutes.append(duration)
        _validate_review(row, manifest)
        if self_review:
            delays.append(_self_review_delay(draft, row))
        changed = [
            reason
            for reason, fields in REVISION_FIELDS.items()
            if any(draft.get(k) != row.get(k) for k in fields)
        ]
        revisions += bool(changed)
        reasons.update(changed)
    count = len(minutes)
    return {
        "samples": count,
        "review_status": status,
        "minimum_review_delay_seconds": min(delays) if delays else None,
        "mean_minutes": fmean(minutes),
        "p90_minutes": sorted(minutes)[math.ceil(0.9 * count) - 1],
        "revisions": revisions,
        "revision_rate": revisions / count,
        "revision_reasons": dict(reasons),
        **{
            field: dict(Counter(row[field] for row in after.values()))
            for field in (
                "difficulty",
                "topic",
                "expected_action",
                "evidence_cardinality",
                "temporal_regime",
            )
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="Directory containing drafts.jsonl and reviewed.jsonl"
    )
    parser.add_argument(
        "--self-review",
        action="store_true",
        help="Compare drafts with self_reviewed.jsonl and require a delay of at least two hours",
    )
    args = parser.parse_args()
    labels = "self_reviewed.jsonl" if args.self_review else "reviewed.jsonl"
    try:
        result = summarize(
            args.directory / "drafts.jsonl", args.directory / labels, self_review=args.self_review
        )
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.exit(1, f"Invalid pilot: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
