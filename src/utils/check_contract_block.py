"""Check local D4–D6 drafts against parsed provisions. Emit only counts, never questions."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from decimal import Decimal
import re
import hashlib
import json
from pathlib import Path
import unicodedata

from configs.settings import settings
from src.ingestion.manifest import load_legal_manifest


def _identity(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFC", text).casefold() if c.isalnum())


def _read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8-sig").split("\n") if line.strip()]


def _provisions(blocks: list[dict]) -> dict[str, str]:
    """Drafts use article and clause IDs. A clause includes its subordinate points."""
    items = {}
    for block in blocks:
        if block["kind"] not in {"article", "clause"} or block["needs_review"]:
            continue
        doc = block["doc_number"]
        prefix = doc.replace("/", "-").replace("Đ", "D")
        article = next(k.split()[1] for k in block["hierarchy_path"] if k.startswith("Điều "))
        clause = f"_K{block['number']}" if block["kind"] == "clause" else ""
        key = f"{prefix}_D{article}{clause}_v1"
        if key in items:
            raise ValueError("Ambiguous local provision ID")
        items[key] = doc
    return items


def _check_rest_day(calc: dict, sets: list) -> None:
    """Recompute the D5 daytime, weekly-rest scenario for time-based pay."""
    refs = {"45-2019-QH14_D98_K1_v1", "145-2020-ND-CP_D55_K1_v1"}
    if not isinstance(calc, dict) or (
        calc.get("rule_id") != "weekly_rest_daytime_ot"
        or calc.get("rule_version") != "draft-1"
        or calc.get("unit") != "VND"
        or not all(refs.issubset(group) for group in sets)
    ):
        raise ValueError("Missing or inconsistent OT rule or evidence")
    inputs = calc.get("inputs")
    if (
        not isinstance(inputs, dict)
        or inputs.get("night") is not False
        or inputs.get("day_type") != "weekly_rest"
    ):
        raise ValueError("Wrong OT regime")
    values = (inputs.get("hourly_wage"), inputs.get("hours"), calc.get("expected_result"))
    if any(
        not isinstance(v, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,4})?", v)
        for v in values
    ):
        raise ValueError("Expected decimal strings")
    rate, hours, result = map(Decimal, values)
    if rate <= 0 or not 0 < hours <= 24 or rate * 2 * hours != result:
        raise ValueError("Incorrect OT inputs or result")


def _check_first_year_leave(calc: dict, sets: list) -> None:
    """Validate exact whole-day examples for a first year with no seniority bonus."""
    refs = {"45-2019-QH14_D113_K1_v1", "45-2019-QH14_D113_K2_v1", "145-2020-ND-CP_D66_K1_v1"}
    if not isinstance(calc, dict) or (
        calc.get("rule_id") != "first_year_annual_leave"
        or calc.get("rule_version") != "draft-1"
        or calc.get("unit") != "day"
        or not all(refs.issubset(group) for group in sets)
    ):
        raise ValueError("Missing leave rule or evidence")
    inputs = calc.get("inputs")
    if not isinstance(inputs, dict) or inputs.get("seniority_days") != "0":
        raise ValueError("Invalid first-year leave inputs")
    days = {"normal": 12, "hazardous": 14}
    months, result = inputs.get("credited_months"), calc.get("expected_result")
    category = inputs.get("category")
    if (
        not isinstance(category, str)
        or category not in days
        or not isinstance(months, str)
        or not re.fullmatch(r"[1-9]|1[01]", months)
        or not isinstance(result, str)
        or not re.fullmatch(r"[1-9][0-9]?", result)
        or Decimal(result) * 12 != Decimal(months) * days[category]
    ):
        raise ValueError("Invalid leave inputs or result")


def validate(
    rows: list[dict], pilot: list[dict], blocks: list[dict], *, topic="contract_probation"
) -> dict:
    manifest = load_legal_manifest()
    ids = _provisions(blocks)
    seen = {_identity(p["query_text"]) for p in pilot}
    groups = {p["scenario_group_id"] for p in pilot}
    families = {p["paraphrase_family_id"] for p in pilot}
    samples = {p["sample_id"] for p in pilot}
    citations = set()
    for line, row in enumerate(rows, 1):

        def reject(reason):
            raise ValueError(f"Draft line {line}: {reason}")

        question = _identity(row["query_text"])
        if not question or question in seen or not row["sample_id"] or row["sample_id"] in samples:
            reject("empty or duplicate question/ID")
        seen.add(question)
        samples.add(row["sample_id"])
        if any(
            not row[k]
            for k in ("scenario_group_id", "paraphrase_family_id", "annotator", "reference_answer")
        ):
            reject("missing provenance or answer")
        if row["scenario_group_id"] in groups or row["paraphrase_family_id"] in families:
            reject("pilot group reuse")
        if (
            row["split"] != "unassigned"
            or row.get("pilot_only") is not False
            or row["topic"] != topic
            or row["review_status"] != "draft"
            or row.get("reviewer")
        ):
            reject("not an unassigned draft for requested topic")
        if row["difficulty"] not in {"easy", "medium", "hard"}:
            reject("invalid difficulty")
        when = date.fromisoformat(row["applicable_date"])
        query = date.fromisoformat(row["query_date"])
        if when != date.fromisoformat(row["event_date"] or row["query_date"]):
            reject("date differs from event or default query date")
        covered, reason = manifest.check_topic_coverage(row["topic"], when)
        action = row["expected_action"]
        sets = row["required_evidence_sets"]
        facts = row["required_missing_facts"]
        if not isinstance(sets, list) or not isinstance(facts, list):
            reject("malformed evidence or missing facts")
        if (action != "calculate" and row.get("expected_calculation") is not None) or any(
            row.get(k) is not None for k in ("out_of_scope_domain", "escalate_reason")
        ):
            reject("conflicting action fields")
        if action == "clarify" and row["temporal_regime"] != "current":
            reject("unexpected temporal regime for this block")
        if row.get("event_start") or row.get("event_end"):
            reject("intervals require a separate temporal review")
        if action in {"answer", "calculate"}:
            if not covered or not sets or facts or row["abstain_reason_code"]:
                reject("incomplete or conflicting answer")
            effective = {
                doc.doc_number for doc in manifest.get_effective_documents(when, row["topic"])
            }
            alternatives = set()
            for group in sets:
                if (
                    not isinstance(group, list)
                    or not group
                    or not all(isinstance(item, str) for item in group)
                    or len(set(group)) != len(group)
                    or frozenset(group) in alternatives
                ):
                    reject("empty or repeated evidence")
                alternatives.add(frozenset(group))
                if any(ids.get(c) not in effective for c in group):
                    reject("unresolved or ineffective evidence")
                citations.update(group)
            current = {
                doc.doc_number for doc in manifest.get_effective_documents(query, row["topic"])
            }
            historical = any(ids[c] not in current for group in sets for c in group)
            if when > query or row["temporal_regime"] != (
                "historical" if historical else "current"
            ):
                reject("inconsistent temporal regime")
            if action == "calculate":
                if topic == "wage_overtime":
                    _check_rest_day(row.get("expected_calculation"), sets)
                elif topic == "leave":
                    _check_first_year_leave(row.get("expected_calculation"), sets)
                else:
                    reject("unexpected calculation topic")
        elif action == "clarify":
            if (
                not covered
                or sets
                or not facts
                or not all(isinstance(x, str) and x.strip() for x in facts)
                or row["abstain_reason_code"]
            ):
                reject("clarification without a specific missing fact")
        elif action == "abstain":
            if (
                covered
                or sets
                or facts
                or row["abstain_reason_code"] != reason
                or row["temporal_regime"] != "out_of_coverage"
            ):
                reject("incorrect coverage refusal")
        else:
            reject("unsupported action for this block")
        size = max(map(len, sets), default=0)
        if row["evidence_cardinality"] != ("multi" if size > 1 else "single" if size else "none"):
            reject("inconsistent evidence count")
    return {
        "samples": len(rows),
        "groups": len({r["scenario_group_id"] for r in rows}),
        "unique_evidence_ids": len(citations),
        **{
            k: dict(Counter(r[k] for r in rows))
            for k in ("difficulty", "expected_action", "evidence_cardinality")
        },
    }


def check(
    report: Path, labels: Path, pilot: Path, wages: Path | None = None, leave: Path | None = None
) -> dict:
    if leave is not None and wages is None:
        raise ValueError("Checking leave requires both earlier draft blocks")
    info = json.loads(report.read_text("utf8"))
    if (
        info["manifest_sha256"]
        != hashlib.sha256(settings.paths.manifest_file.read_bytes()).hexdigest()
    ):
        raise ValueError("Mismatch with active manifest")
    blocks = []
    slugs = ["blld_2019"]
    if wages is not None:
        slugs.extend(["nd_145_2020", "nd_74_2024", "nd_293_2025"])
    for slug in slugs:
        law = next((d for d in info["documents"] if d["doc_slug"] == slug), None)
        path = report.parent / slug / "blocks.jsonl"
        if (
            not law
            or not law["reconstructed"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != law["blocks_sha256"]
        ):
            raise ValueError("Parsed law changed or incomplete")
        blocks.extend(_read(path))
    drafts, prior = _read(labels), _read(pilot)
    if (
        len(drafts) != 25
        or not 20 <= len(prior) <= 30
        or not all(r.get("pilot_only") for r in prior)
    ):
        raise ValueError("Expected 25 D4 drafts and the D3 pilot")
    first = validate(drafts, prior, blocks)
    if wages is None:
        return first
    second = _read(wages)
    if len(second) != 25:
        raise ValueError("Expected 25 D5 drafts")
    summary = {
        "contract_probation": first,
        "wage_overtime": validate(second, prior + drafts, blocks, topic="wage_overtime"),
        "total": len(drafts) + len(second),
    }
    if leave is not None:
        third = _read(leave)
        if len(third) != 25:
            raise ValueError("Expected 25 D6 drafts")
        summary["leave"] = validate(third, prior + drafts + second, blocks, topic="leave")
        summary["total"] += len(third)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    cli.add_argument("labels", type=Path)
    cli.add_argument("pilot", type=Path)
    cli.add_argument("--wages", type=Path, help="Also check the D5 wage draft")
    cli.add_argument("--leave", type=Path, help="Check D6 leave drafts against all earlier blocks")
    args = cli.parse_args()
    print(json.dumps(check(args.report, args.labels, args.pilot, args.wages, args.leave), indent=2))
