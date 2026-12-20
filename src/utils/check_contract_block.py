"""Check the local D4 draft against parsed provisions. Emit only counts, never questions."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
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
    """D4 uses article and clause IDs. A clause includes its subordinate points."""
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


def validate(rows: list[dict], pilot: list[dict], blocks: list[dict]) -> dict:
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
            or row["topic"] != "contract_probation"
            or row["review_status"] != "draft"
            or row.get("reviewer")
        ):
            reject("not an unassigned contract draft")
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
        if any(
            row.get(k) is not None
            for k in ("expected_calculation", "out_of_scope_domain", "escalate_reason")
        ):
            reject("conflicting action fields")
        if action in {"answer", "clarify"} and row["temporal_regime"] != "current":
            reject("unexpected temporal regime for this block")
        if row.get("event_start") or row.get("event_end"):
            reject("intervals require a separate temporal review")
        if action == "answer":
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
            if row["temporal_regime"] == "current" and query != when:
                current = {
                    doc.doc_number for doc in manifest.get_effective_documents(query, row["topic"])
                }
                if any(ids[c] not in current for group in sets for c in group):
                    reject("historical document labelled current")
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


def check(report: Path, labels: Path, pilot: Path) -> dict:
    info = json.loads(report.read_text("utf8"))
    if (
        info["manifest_sha256"]
        != hashlib.sha256(settings.paths.manifest_file.read_bytes()).hexdigest()
    ):
        raise ValueError("Mismatch with active manifest")
    law = next(d for d in info["documents"] if d["doc_slug"] == "blld_2019")
    path = report.parent / "blld_2019" / "blocks.jsonl"
    if (
        not law["reconstructed"]
        or hashlib.sha256(path.read_bytes()).hexdigest() != law["blocks_sha256"]
    ):
        raise ValueError("Parsed law changed or incomplete")
    drafts, prior = _read(labels), _read(pilot)
    if (
        len(drafts) != 25
        or not 20 <= len(prior) <= 30
        or not all(r.get("pilot_only") for r in prior)
    ):
        raise ValueError("Expected 25 D4 drafts and the D3 pilot")
    return validate(drafts, prior, _read(path))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    cli.add_argument("labels", type=Path)
    cli.add_argument("pilot", type=Path)
    args = cli.parse_args()
    print(json.dumps(check(args.report, args.labels, args.pilot), indent=2))
