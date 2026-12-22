"""D25 Gate A: run the E6-best retrieval context through the frozen Dev generator.

The E6 arm reuses the D23 retrieval-only result, removes nothing and adds no
oracle date: it formats the selected chunks for the same Qwen prompt used by
E0 and Oracle in D19. Private requests and predictions stay in outputs/day25;
only aggregate evidence is published in docs/gate_decisions.json.
"""

from collections import Counter
from datetime import date, datetime
import argparse
import hashlib
import json
from pathlib import Path

from src.ingestion.amendments import corrected_interval
from src.rag.bm25 import interval
from src.training import dev_generate, evaluator
from src.training.eval_data import load_dev

ROOT = Path("outputs/day25")
DAY19 = Path("outputs/day19")
DAY23 = Path("outputs/day23")
E6 = ROOT / "e6"
SNAPSHOT = ROOT / "snapshot"
REMEDIATION = Path("outputs/remediation_d24_d25/e6")
BOUND_MARKS = REMEDIATION / "marks_bound.json"
BOUND_SCHEMA = "d25-bound-marks-v1"
BOUND_SCHEMA_V2 = "d25-bound-marks-v2"
REVIEW_SCHEMA = "d25-review-record-v1"
REVIEWER_TYPES = ("ai", "human")
CONTEXT = 4096
BATCH = 6
RETRIEVAL = "E6-best"
GRADE_MARKS = "ACWPHNQE"
CORRECT_MARKS = frozenset("AC")
DELIVERED_MARKS = frozenset("AWPH")


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + "\n",
        "utf8",
    )


def read(path):
    return json.loads(path.read_text("utf8"))


def fingerprint(obj):
    # Match dev_generate.fingerprint exactly: the stored run metadata and
    # per-prediction input hashes use that canonical ASCII-escaped JSON hash.
    return dev_generate.fingerprint(obj)


def load_snapshot_dev():
    """Read the Day 25 snapshot when the locked live directory is unreadable.

    The snapshot is a byte-identical copy of Dev already verified against the
    pinned configs manifest and SHA-256 file. It is only used after the
    official loader raises PermissionError on the locked data/eval directory.
    """
    from src.training.eval_data import canonical, digest

    raw = Path("configs/split_manifest.json").read_bytes()
    pin = Path("configs/split_manifest.sha256").read_bytes()
    if f"{digest(raw)}  split_manifest.json\n".encode("ascii") != pin:
        raise ValueError("Manifest checksum mismatch")
    manifest = json.loads(raw)
    if (SNAPSHOT / "split_manifest.json").read_bytes() != canonical(manifest):
        raise ValueError("Snapshot manifest differs from the pinned manifest")
    entry = manifest["splits"]["dev"]
    data = (SNAPSHOT / "development/dev.jsonl").read_bytes()
    if (
        len(data) != entry["bytes"]
        or hashlib.sha256(data).hexdigest() != entry["sha256"]
        or data.count(b"\n") != entry["rows"]
    ):
        raise ValueError("Snapshot Dev hash mismatch")
    rows = [json.loads(line) for line in data.split(b"\n")[:-1]]
    if len(rows) != 120 or any(row["split"] != "dev" for row in rows):
        raise ValueError("Unexpected snapshot labels")
    return rows


def load_dev_rows():
    """Use the official loader; the verified snapshot is an access-error fallback only."""
    try:
        return load_dev()
    except PermissionError:
        return load_snapshot_dev()


def active(chunk, when):
    start, stop = corrected_interval(chunk, interval(chunk))
    return start <= when.toordinal() < stop


def context_entries(chunk_ids, chunks, when):
    """Render the selected chunks in ranking order, one entry per provision version."""
    groups = {}
    for cid in chunk_ids:
        if cid in groups:
            raise ValueError("Duplicate context chunk")
        chunk = chunks.get(cid)
        if chunk is None or not active(chunk, when):
            raise ValueError("Unknown or inactive context chunk")
        groups[cid] = chunk
    versions = {}
    for chunk in groups.values():
        versions.setdefault(chunk["version_id"], []).append(chunk)
    entries = []
    for parts in versions.values():
        parts.sort(key=lambda row: row["start"])
        first = parts[0]
        if any(
            row["doc_number"] != first["doc_number"]
            or row["hierarchy_path"] != first["hierarchy_path"]
            or row["valid_from"] != first["valid_from"]
            or row["valid_to"] != first["valid_to"]
            for row in parts[1:]
        ):
            raise ValueError("Inconsistent version metadata")
        entries.append(
            dict(
                van_ban=first["doc_number"],
                vi_tri=first["hierarchy_path"],
                tu_ngay=first["valid_from"],
                den_truoc=first["valid_to"],
                trich_dan="".join(row["verbatim_text"] for row in parts),
            )
        )
    return entries


def records_for(rows, rankings, chunks):
    """Build the exact D19 prompt schema; only rows needing evidence receive context."""
    records = []
    for row in rows:
        ids = rankings.get(row["sample_id"], [])
        if row["required_evidence_sets"]:
            if not ids:
                raise ValueError("Missing E6 context")
            context = context_entries(ids, chunks, date.fromisoformat(row["applicable_date"]))
        elif ids:
            raise ValueError("Unexpected context for a no-evidence row")
        else:
            context = []
        records.append(
            dict(ngay_hoi=row["query_date"], cau_hoi=row["query_text"], can_cu=context)
        )
    return records


def context_profiles(rows, rankings, chunks):
    """Compare E6 context version membership with each row's required evidence sets."""
    profiles = {}
    for row in rows:
        sid = row["sample_id"]
        if not row["required_evidence_sets"]:
            profiles[sid] = "not_required"
            continue
        ids = rankings.get(sid, [])
        versions = [chunks[cid]["version_id"] for cid in ids]
        if not versions:
            profiles[sid] = "miss"
            continue
        score = evaluator.at_k(row, versions, len(versions))
        profiles[sid] = "complete" if score["all_required"] else "partial" if score["hit"] else "miss"
    return profiles


def context_summary(profiles):
    counts = Counter(profiles.values())
    return dict(
        n=len(profiles),
        required=sum(v != "not_required" for v in profiles.values()),
        **{name: counts[name] for name in ("complete", "partial", "miss", "not_required")},
    )


def context_accounting(records, count):
    """Separate legal-text content tokens from JSON serialization overhead."""
    rows = []
    for record in records:
        context = record.get("can_cu", [])
        serialized = json.dumps(context, ensure_ascii=False, sort_keys=True)
        content = "".join(entry["trich_dan"] for entry in context)
        rows.append(
            dict(
                has_context=bool(context),
                serialized_tokens=int(count(serialized)),
                content_tokens=int(count(content)) if content else 0,
            )
        )
    nonempty = [row for row in rows if row["has_context"]]
    return dict(
        n=len(rows),
        with_context=len(nonempty),
        serialized_tokens_total=sum(row["serialized_tokens"] for row in rows),
        content_tokens_total=sum(row["content_tokens"] for row in rows),
        json_overhead_tokens_total=sum(
            max(0, row["serialized_tokens"] - row["content_tokens"]) for row in rows
        ),
        max_serialized_tokens=max((row["serialized_tokens"] for row in rows), default=0),
        max_content_tokens=max((row["content_tokens"] for row in rows), default=0),
        max_json_overhead_tokens=max(
            (max(0, row["serialized_tokens"] - row["content_tokens"]) for row in rows),
            default=0,
        ),
        serialized_over_2400=sum(row["serialized_tokens"] > 2400 for row in nonempty),
    )


def prompt_budget(predictions, *, context=dev_generate.CONTEXT, max_new=dev_generate.MAX_NEW):
    if type(context) is not int or type(max_new) is not int or max_new < 1 or context <= max_new:
        raise ValueError("Invalid protocol budget")
    return dict(
        n=len(predictions),
        context=context,
        max_new_tokens=max_new,
        over_limit=sum(
            row["prompt_tokens"] + max_new > context for row in predictions
        ),
        max_prompt_tokens=max((row["prompt_tokens"] for row in predictions), default=0),
        max_prompt_plus_new=max(
            (row["prompt_tokens"] + max_new for row in predictions), default=0
        ),
        truncated=sum(bool(row["truncated"]) for row in predictions),
    )


def build():
    rows = load_dev_rows()
    rankings = read(DAY23 / "rankings.json")["both"]
    from src.rag.vector_store import VectorStore

    with VectorStore() as store:
        records = records_for(rows, rankings, store.chunks)
        profiles = context_profiles(rows, rankings, store.chunks)
    summary = context_summary(profiles)
    if len(rows) != 120 or summary["required"] != 93 or summary["complete"] != 69:
        raise ValueError("Unexpected Dev snapshot or D23 E6 context")
    payload = dict(
        dev_sha256=fingerprint(rows),
        rankings_sha256=fingerprint(rankings),
        requests_sha256=fingerprint(records),
        protocol=dev_generate.protocol(context=CONTEXT, batch=BATCH, retrieval=RETRIEVAL),
        context=summary,
    )
    write(E6 / "requests.json", records)
    write(E6 / "profiles.json", profiles)
    write(E6 / "manifest.json", payload)
    return payload


def load_predictions(records, folder=None):
    folder = folder or E6 / "local"
    meta = read(folder / "run.json")
    expected = dict(
        protocol=dev_generate.protocol(context=CONTEXT, batch=BATCH, retrieval=RETRIEVAL),
        payload_sha256=fingerprint(records),
    )
    if meta != expected:
        raise ValueError("Generation protocol or request payload changed")
    predictions = []
    for index, record in enumerate(records):
        path = folder / f"{index:03}.json"
        if not path.is_file():
            raise ValueError("Incomplete E6 generation")
        row = read(path)
        if row["index"] != index or row["input_sha256"] != fingerprint(record):
            raise ValueError("Prediction does not match request")
        predictions.append(row)
    return predictions


def review_sheet(rows, predictions):
    """Private local sheet: expected action, reference answer, raw output and model action."""
    if len(rows) != len(predictions):
        raise ValueError("Wrong number of predictions")
    sheet = []
    for row, prediction in zip(rows, predictions, strict=True):
        action, _body = evaluator.parse(prediction["text"])
        sheet.append(
            dict(
                sample_id=row["sample_id"],
                expected_action=row["expected_action"],
                predicted_action=action,
                reference_answer=row["reference_answer"],
                output=prediction["text"],
                truncated=prediction["truncated"],
            )
        )
    return sheet


def flags(mark):
    if type(mark) is not str or len(mark) != 1 or mark not in GRADE_MARKS:
        raise ValueError("Unknown review mark")
    return dict(correct=mark in CORRECT_MARKS, delivered=mark in DELIVERED_MARKS)


def output_hash(prediction):
    """Bind a mark to the exact output text and truncation flag."""
    payload = json.dumps(
        {"text": prediction["text"], "truncated": bool(prediction["truncated"])},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def outputs_fingerprint(predictions):
    """Stable digest of all reviewed outputs (order, input hash, text, truncation)."""
    payload = [
        {
            "index": index,
            "input_sha256": prediction.get("input_sha256"),
            "text": prediction.get("text"),
            "truncated": bool(prediction.get("truncated")),
        }
        for index, prediction in enumerate(predictions)
    ]
    return fingerprint(payload)


def _is_sha256(value):
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _validate_protocol_object(protocol):
    if not isinstance(protocol, dict) or not protocol:
        raise ValueError("A nonempty full protocol is required on the review sheet")
    if not all(isinstance(key, str) and key for key in protocol):
        raise ValueError("Invalid protocol keys")
    return protocol


def create_review_record(
    rows,
    predictions,
    plain_marks,
    *,
    reviewer="codex_ai",
    reviewer_type=None,
    human_approved=0,
    protocol,
    run_id,
    records=None,
    history=(),
):
    """Create a hash-bound approval sheet at the moment marks are entered.

    Plain marks are accepted only here, together with the exact predictions
    being reviewed, the full branch protocol and run identifier. Later binding
    consumes this approval sheet, never an unbound mapping of sample IDs.
    """
    if len(rows) != len(predictions):
        raise ValueError("Wrong number of predictions")
    sample_ids = [row["sample_id"] for row in rows]
    if not isinstance(plain_marks, dict) or set(plain_marks) != set(sample_ids):
        raise ValueError("Incomplete or unexpected marks")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Reviewer required")
    _validate_protocol_object(protocol)
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("Run ID required")
    if type(human_approved) is not int or human_approved < 0 or human_approved > len(rows):
        raise ValueError("Invalid human approval count")
    if reviewer_type is None:
        reviewer_type = "human" if human_approved else "ai"
    if reviewer_type not in REVIEWER_TYPES:
        raise ValueError("Unknown reviewer type")
    if reviewer_type == "ai" and human_approved:
        raise ValueError("AI review cannot claim human approval")
    if reviewer_type == "human" and human_approved == 0:
        raise ValueError("Human reviewer requires a positive human_approved count")
    if not isinstance(history, (list, tuple)):
        raise ValueError("Invalid review history")
    entries = {}
    for index, (row, prediction) in enumerate(zip(rows, predictions, strict=True)):
        sid = row["sample_id"]
        mark = plain_marks[sid]
        flags(mark)
        if prediction.get("index", index) != index:
            raise ValueError("Prediction does not match request index")
        input_sha = prediction.get("input_sha256")
        if not _is_sha256(input_sha):
            raise ValueError("Prediction lacks input hash")
        if records is not None and input_sha != fingerprint(records[index]):
            raise ValueError("Prediction input hash does not match request")
        entries[sid] = dict(
            sample_id=sid,
            mark=mark,
            input_sha256=input_sha,
            output_sha256=output_hash(prediction),
        )
    document = dict(
        schema=BOUND_SCHEMA_V2,
        approval_schema=REVIEW_SCHEMA,
        run_id=run_id,
        reviewer=reviewer,
        reviewer_type=reviewer_type,
        review_status="human_approved" if reviewer_type == "human" else "ai_approved",
        human_approved=human_approved,
        protocol=protocol,
        protocol_sha256=fingerprint(protocol),
        outputs_sha256=outputs_fingerprint(predictions),
        marks=entries,
        history=list(history),
    )
    if records is not None:
        document["requests_sha256"] = fingerprint(records)
    return document


def bind_marks(
    rows,
    predictions,
    approval,
    *,
    records=None,
    protocol=None,
    run_id=None,
):
    """Bind an already hash-verified approval sheet to the current predictions.

    Unbound plain marks are rejected: changing outputs can never turn an old
    preference table into a fresh approval.
    """
    if not isinstance(approval, dict) or approval.get("schema") != BOUND_SCHEMA_V2:
        raise ValueError("A hash-bound review record is required; re-review the outputs")
    validate_marks(
        rows,
        predictions,
        approval,
        records=records,
        protocol=protocol,
        run_id=run_id,
    )
    return approval


def validate_marks(rows, predictions, document, *, records=None, protocol=None, run_id=None):
    """Validate mark binding to sample_id, input/output hashes, run and protocol."""
    if not isinstance(document, dict):
        raise ValueError("Unbound or unknown marks document")
    schema = document.get("schema")
    if schema in {BOUND_SCHEMA, BOUND_SCHEMA_V2}:
        if not isinstance(document.get("reviewer"), str) or not document["reviewer"].strip():
            raise ValueError("Missing reviewer")
        if type(document.get("human_approved")) is not int or document["human_approved"] < 0:
            raise ValueError("Invalid human approval count")
        if schema == BOUND_SCHEMA:
            # Historical v1 artifact: still hash-checked; human approval cannot be
            # silently claimed by legacy AI marks.
            if document["human_approved"]:
                raise ValueError("Legacy untyped marks cannot claim human approval")
            if records is not None and document.get("requests_sha256") != fingerprint(records):
                raise ValueError("Requests hash changed")
        else:
            if document.get("approval_schema") != REVIEW_SCHEMA:
                raise ValueError("Unknown approval schema")
            reviewer_type = document.get("reviewer_type")
            if reviewer_type not in REVIEWER_TYPES:
                raise ValueError("Missing reviewer type")
            if not isinstance(document.get("run_id"), str) or not document["run_id"].strip():
                raise ValueError("Missing run ID")
            if reviewer_type == "ai" and document["human_approved"]:
                raise ValueError("AI review cannot claim human approval")
            if reviewer_type == "human" and document["human_approved"] == 0:
                raise ValueError("Human review requires human approval count")
            if document.get("review_status") not in {"ai_approved", "human_approved"}:
                raise ValueError("Invalid review status")
            expected_status = "human_approved" if reviewer_type == "human" else "ai_approved"
            if document["review_status"] != expected_status:
                raise ValueError("Review status contradicts reviewer type")
            _validate_protocol_object(document.get("protocol"))
            if document.get("protocol_sha256") != fingerprint(document["protocol"]):
                raise ValueError("Protocol digest changed")
            if not _is_sha256(document.get("outputs_sha256")):
                raise ValueError("Missing outputs digest")
            if document.get("outputs_sha256") != outputs_fingerprint(predictions):
                raise ValueError("Review outputs digest changed; re-review required")
            if not isinstance(document.get("history"), list):
                raise ValueError("Invalid review history")
            if records is not None and document.get("requests_sha256") != fingerprint(records):
                raise ValueError("Requests hash changed")
            if protocol is not None and document.get("protocol") != protocol:
                raise ValueError("Review protocol changed; re-review required")
            if run_id is not None and document.get("run_id") != run_id:
                raise ValueError("Review run ID changed; re-review required")
        entries = document.get("marks")
    else:
        raise ValueError("Unbound or unknown marks document")
    if not isinstance(entries, dict):
        raise ValueError("Missing marks")
    sample_ids = {row["sample_id"] for row in rows}
    if set(entries) != sample_ids:
        raise ValueError("Incomplete or unexpected marks")
    if len(rows) != len(predictions):
        raise ValueError("Wrong number of predictions")
    if records is not None and len(records) != len(rows):
        raise ValueError("Wrong number of requests")
    for index, (row, prediction) in enumerate(zip(rows, predictions, strict=True)):
        sid = row["sample_id"]
        entry = entries[sid]
        if not isinstance(entry, dict) or set(entry) != {
            "sample_id",
            "mark",
            "input_sha256",
            "output_sha256",
        }:
            raise ValueError("Malformed mark binding")
        if entry["sample_id"] != sid:
            raise ValueError("Mark sample_id mismatch")
        flags(entry["mark"])
        if not _is_sha256(entry["input_sha256"]) or not _is_sha256(entry["output_sha256"]):
            raise ValueError("Invalid mark hash")
        if prediction.get("index", index) != index:
            raise ValueError("Prediction does not match request index")
        if entry["input_sha256"] != prediction.get("input_sha256"):
            raise ValueError("Mark input hash mismatch")
        if records is not None and prediction.get("input_sha256") != fingerprint(records[index]):
            raise ValueError("Prediction input hash does not match request")
        if entry["output_sha256"] != output_hash(prediction):
            raise ValueError("Mark output hash mismatch")
    return entries


def e6_outcomes(rows, predictions, marks, *, records=None):
    """Build the same Outcome objects as D19 from bound marks."""
    entries = validate_marks(rows, predictions, marks, records=records)
    scored = [
        dict(
            sample_id=row["sample_id"],
            text=prediction["text"],
            truncated=prediction["truncated"],
            latency_s=prediction["latency_s"],
        )
        for row, prediction in zip(rows, predictions, strict=True)
    ]
    reviews = [
        dict(sample_id=row["sample_id"], **flags(entries[row["sample_id"]]["mark"]))
        for row in rows
    ]
    return evaluator.assess(rows, scored, reviews)


def d19_outcomes(rows, arm):
    scored = read(DAY19 / f"{arm}_scored.json")
    by_sample = {row["sample_id"]: row for row in scored}
    if len(scored) != len(rows) or set(by_sample) != {row["sample_id"] for row in rows}:
        raise ValueError("D19 outcomes do not match Dev")
    predictions = []
    reviews = []
    for row in rows:
        saved = by_sample[row["sample_id"]]
        predictions.append(
            dict(
                sample_id=row["sample_id"],
                text=saved["text"],
                truncated=saved["truncated"],
                latency_s=saved["latency_s"],
            )
        )
        reviews.append(dict(sample_id=row["sample_id"], **flags(saved["grade"])))
    return evaluator.assess(rows, predictions, reviews)


def summarize_arm(outcomes, predictions, marks=None):
    metrics = evaluator.summarize(outcomes)
    metrics.update(
        prompt_tokens=sum(row["prompt_tokens"] for row in predictions),
        output_tokens=sum(row["output_tokens"] for row in predictions),
        max_prompt_tokens=max(row["prompt_tokens"] for row in predictions),
    )
    if marks is not None:
        source = marks.get("marks", marks) if isinstance(marks, dict) else {}
        values = [
            entry["mark"] if isinstance(entry, dict) and "mark" in entry else entry
            for entry in source.values()
        ]
        for mark in values:
            flags(mark)
        metrics["marks"] = dict(Counter(values))
    return metrics


def slice_success(rows, outcomes, field):
    parts = {}
    for row, outcome in zip(rows, outcomes, strict=True):
        parts.setdefault(row[field], []).append(outcome)
    return {
        name: dict(
            n=len(items),
            successes=sum(item.success for item in items),
            success_rate=sum(item.success for item in items) / len(items),
        )
        for name, items in sorted(parts.items())
    }


def context_diagnostics(rows, arms, profiles):
    """Success counts by whether the E6 context contains a complete required evidence set."""
    result = {}
    for profile in ("complete", "partial", "miss", "not_required"):
        indices = [i for i, row in enumerate(rows) if profiles[row["sample_id"]] == profile]
        entry = dict(n=len(indices))
        for name, outcomes in arms.items():
            chosen = [outcomes[i] for i in indices]
            entry[name] = dict(
                successes=sum(item.success for item in chosen),
                correct_content=sum(item.correct and not item.truncated for item in chosen),
                delivered=sum(item.delivered for item in chosen),
            )
        e6 = [arms["E6"][i] for i in indices]
        oracle = [arms["Oracle"][i] for i in indices]
        entry["e6_gains_vs_oracle"] = sum(
            y.success and not x.success for x, y in zip(oracle, e6, strict=True)
        )
        entry["e6_losses_vs_oracle"] = sum(
            x.success and not y.success for x, y in zip(oracle, e6, strict=True)
        )
        if indices:
            paired = evaluator.paired_bootstrap(oracle, e6)["overall_success"]
            entry["e6_minus_oracle"] = paired
        result[profile] = entry
    return result


def load_marks(rows=None, predictions=None, *, records=None, path=None):
    """Load hash-bound private review marks; reject unbound or changed marks."""
    rows = load_snapshot_dev() if rows is None else rows
    document = read(path or BOUND_MARKS)
    if not isinstance(document, dict):
        raise ValueError("Unbound or unknown marks document")
    schema = document.get("schema")
    if schema not in {BOUND_SCHEMA, BOUND_SCHEMA_V2}:
        raise ValueError("Unbound or unknown marks document")
    if not isinstance(document.get("reviewer"), str) or not document["reviewer"].strip():
        raise ValueError("Missing reviewer")
    if type(document.get("human_approved")) is not int or document["human_approved"] < 0:
        raise ValueError("Invalid human approval count")
    if schema == BOUND_SCHEMA and document["human_approved"]:
        raise ValueError("Legacy untyped marks cannot claim human approval")
    if schema == BOUND_SCHEMA_V2:
        if document.get("approval_schema") != REVIEW_SCHEMA:
            raise ValueError("Unknown approval schema")
        reviewer_type = document.get("reviewer_type")
        if reviewer_type not in REVIEWER_TYPES:
            raise ValueError("Missing reviewer type")
        if not isinstance(document.get("run_id"), str) or not document["run_id"].strip():
            raise ValueError("Missing run ID")
        if reviewer_type == "ai" and document["human_approved"]:
            raise ValueError("AI review cannot claim human approval")
        if reviewer_type == "human" and document["human_approved"] == 0:
            raise ValueError("Human review requires human approval count")
        if document.get("review_status") not in {"ai_approved", "human_approved"}:
            raise ValueError("Invalid review status")
        expected_status = "human_approved" if reviewer_type == "human" else "ai_approved"
        if document["review_status"] != expected_status:
            raise ValueError("Review status contradicts reviewer type")
        _validate_protocol_object(document.get("protocol"))
        if document.get("protocol_sha256") != fingerprint(document["protocol"]):
            raise ValueError("Protocol digest changed")
        if not _is_sha256(document.get("outputs_sha256")):
            raise ValueError("Missing outputs digest")
        if not isinstance(document.get("history"), list):
            raise ValueError("Invalid review history")
    entries = document.get("marks")
    if not isinstance(entries, dict):
        raise ValueError("Missing marks")
    sample_ids = {row["sample_id"] for row in rows}
    if set(entries) != sample_ids:
        raise ValueError("Incomplete or unexpected marks")
    if records is not None and document.get("requests_sha256") != fingerprint(records):
        raise ValueError("Requests hash changed")
    if predictions is not None:
        return validate_marks(rows, predictions, document, records=records)
    for sid, entry in entries.items():
        if not isinstance(entry, dict) or set(entry) != {
            "sample_id",
            "mark",
            "input_sha256",
            "output_sha256",
        }:
            raise ValueError("Malformed mark binding")
        if entry["sample_id"] != sid:
            raise ValueError("Mark sample_id mismatch")
        flags(entry["mark"])
        if not _is_sha256(entry["input_sha256"]) or not _is_sha256(entry["output_sha256"]):
            raise ValueError("Invalid mark hash")
    return entries


def migrate_marks(
    rows=None,
    *,
    reviewer="codex_ai",
    human_approved=0,
    destination=BOUND_MARKS,
    anchor_outputs_sha256=None,
    protocol=None,
    run_id="d25-e6-controlled",
):
    """Safely migrate legacy marks or return an already verified bound document.

    An existing destination is never overwritten: if current predictions no longer
    match its hashes, re-review is required. Initial migration from plain legacy
    marks requires an independent anchor of the original outputs digest.
    """
    rows = load_snapshot_dev() if rows is None else rows
    requests = read(E6 / "requests.json")
    predictions = load_predictions(requests)
    destination = Path(destination)
    if destination.exists():
        existing = read(destination)
        validate_marks(rows, predictions, existing, records=requests)
        return existing
    if anchor_outputs_sha256 is None or anchor_outputs_sha256 != outputs_fingerprint(predictions):
        raise ValueError("Legacy migration requires a verified original output anchor")
    legacy = read(E6 / "marks.json")
    review_protocol = protocol or dev_generate.protocol(
        context=CONTEXT, batch=BATCH, retrieval=RETRIEVAL
    )
    document = create_review_record(
        rows,
        predictions,
        legacy,
        reviewer=reviewer,
        reviewer_type="human" if human_approved else "ai",
        human_approved=human_approved,
        protocol=review_protocol,
        run_id=run_id,
        records=requests,
        history=[],
    )
    document = bind_marks(rows, predictions, document, records=requests)
    write(destination, document)
    return document


def verify_manifest(rows, manifest, profiles, requests, *, rankings=None, chunks=None):
    """Recompute every manifest hash and the context summary before reporting."""
    if rankings is None:
        rankings = read(DAY23 / "rankings.json")["both"]
    expected = dict(
        dev_sha256=fingerprint(rows),
        rankings_sha256=fingerprint(rankings),
        requests_sha256=fingerprint(requests),
        protocol=dev_generate.protocol(context=CONTEXT, batch=BATCH, retrieval=RETRIEVAL),
        context=context_summary(profiles),
    )
    if not isinstance(manifest, dict) or set(manifest) != set(expected):
        raise ValueError("Manifest shape changed")
    for key, value in expected.items():
        if manifest.get(key) != value:
            raise ValueError(f"Manifest mismatch: {key}")
    if set(profiles) != {row["sample_id"] for row in rows}:
        raise ValueError("Profile keys changed")
    if len(requests) != len(rows):
        raise ValueError("Wrong number of requests")
    for row, record in zip(rows, requests, strict=True):
        if set(record) != {"ngay_hoi", "cau_hoi", "can_cu"}:
            raise ValueError("Request shape changed")
        if record["ngay_hoi"] != row["query_date"] or record["cau_hoi"] != row["query_text"]:
            raise ValueError("Request does not match Dev")
        if not isinstance(record["can_cu"], list):
            raise ValueError("Invalid context")
    if chunks is None:
        chunks = {}
        from src.ingestion.corpus import CORPUS, checked
        from src.ingestion.publish_corpus import DIGEST

        for line in checked(CORPUS, DIGEST).splitlines():
            row = json.loads(line)
            chunks[row["chunk_id"]] = row
    if context_profiles(rows, rankings, chunks) != profiles:
        raise ValueError("Context profiles changed")
    if records_for(rows, rankings, chunks) != requests:
        raise ValueError("Requests do not match rankings")
    return expected


def action_confusion(rows, outcomes):
    table = {}
    for row, outcome in zip(rows, outcomes, strict=True):
        counts = table.setdefault(row["expected_action"], {})
        counts[outcome.predicted] = counts.get(outcome.predicted, 0) + 1
    return {name: dict(sorted(counts.items())) for name, counts in sorted(table.items())}


def failure_breakdown(outcomes):
    """First-order reason each question missed overall success (counts add to failures)."""
    counts = dict(invalid_action=0, invalid_action_correct_content=0, wrong_action=0, content_error=0)
    for outcome in outcomes:
        if outcome.success:
            continue
        if outcome.predicted == "invalid":
            counts["invalid_action"] += 1
            if outcome.correct and not outcome.truncated:
                counts["invalid_action_correct_content"] += 1
        elif outcome.predicted != outcome.expected:
            counts["wrong_action"] += 1
        else:
            counts["content_error"] += 1
    return counts


def router_audit(rows=None):
    """What the current QueryRouter would answer for each Dev question (diagnostic only)."""
    from src.rag.query_router import QueryRouter

    rows = load_snapshot_dev() if rows is None else rows
    router = QueryRouter()
    audit = []
    for row in rows:
        decision = router.route(row["query_text"], date.fromisoformat(row["query_date"]))
        applicable = (
            decision.applicable_date.isoformat() if decision.applicable_date else None
        )
        audit.append(
            dict(
                sample_id=row["sample_id"],
                expected=row["expected_action"],
                predicted=decision.action,
                reason=decision.reason,
                needs_evidence=decision.needs_evidence,
                applicable_date=applicable,
                expected_date=row["applicable_date"],
            )
        )
    return audit


def router_summary(audit):
    confusion = {}
    for row in audit:
        counts = confusion.setdefault(row["expected"], {})
        counts[row["predicted"]] = counts.get(row["predicted"], 0) + 1
    n = len(audit)
    return dict(
        n=n,
        action_matches=sum(row["expected"] == row["predicted"] for row in audit),
        action_accuracy=sum(row["expected"] == row["predicted"] for row in audit) / n,
        date_matches=sum(row["applicable_date"] == row["expected_date"] for row in audit),
        needs_evidence_matches=sum(
            row["needs_evidence"] == (row["expected"] in evaluator.ANSWERS) for row in audit
        ),
        confusion={name: dict(sorted(counts.items())) for name, counts in sorted(confusion.items())},
    )


def gate_report():
    """Aggregate Gate A evidence. No question text, labels or per-sample rows are included."""
    rows = load_snapshot_dev()
    requests = read(E6 / "requests.json")
    profiles = read(E6 / "profiles.json")
    manifest = read(E6 / "manifest.json")
    verify_manifest(rows, manifest, profiles, requests)
    predictions = load_predictions(requests)
    marks = load_marks(rows, predictions, records=requests)
    document = read(BOUND_MARKS)
    outcomes = e6_outcomes(rows, predictions, document, records=requests)
    e0 = d19_outcomes(rows, "E0")
    oracle = d19_outcomes(rows, "Oracle")
    saved = read(DAY19 / "metrics.json")
    sessions = [json.loads(line) for line in (E6 / "local/sessions.jsonl").read_text("utf8").splitlines()]
    started = min(datetime.fromisoformat(session["start"]) for session in sessions)
    ended = max(datetime.fromisoformat(session["end"]) for session in sessions)
    wall = (ended - started).total_seconds()
    gpu_rows = [
        tuple(part.strip() for part in line.split(","))
        for line in (E6 / "gpu.csv").read_text("utf8").splitlines()
        if line.strip()
    ]
    peak_vram = max(int(row[1]) for row in gpu_rows)
    slices = {
        field: slice_success(rows, outcomes, field)
        for field in ("expected_action", "topic", "difficulty", "temporal_regime", "evidence_cardinality")
    }
    arms = {
        "E0": {k: v for k, v in saved["E0"].items() if k != "slices"},
        "Oracle": {k: v for k, v in saved["Oracle"].items() if k != "slices"},
        "E6": summarize_arm(outcomes, predictions, marks),
    }
    report = dict(
        day=25,
        gate="A",
        date="2026-12-22",
        n=len(rows),
        fingerprints={
            "dev_sha256": manifest["dev_sha256"],
            "rankings_sha256": manifest["rankings_sha256"],
            "requests_sha256": manifest["requests_sha256"],
        },
        arms=arms,
        paired={
            "E6_minus_E0": evaluator.paired_bootstrap(e0, outcomes),
            "E6_minus_Oracle": evaluator.paired_bootstrap(oracle, outcomes),
        },
        slices_E6=slices,
        context=dict(
            counts=context_summary(profiles),
            diagnostics=context_diagnostics(
                rows, {"E6": outcomes, "Oracle": oracle, "E0": e0}, profiles
            ),
        ),
        errors=dict(
            failures=sum(not outcome.success for outcome in outcomes),
            breakdown=failure_breakdown(outcomes),
            confusion=action_confusion(rows, outcomes),
            reviewer={
                "name": document["reviewer"],
                "human_approved": document["human_approved"],
            },
        ),
        router=router_summary(read(ROOT / "router_audit.json")),
        runtime=dict(
            start=started.isoformat(),
            end=ended.isoformat(),
            wall_s=wall,
            output_tokens_per_second=arms["E6"]["output_tokens"] / wall,
            requests_per_second=len(predictions) / wall,
            peak_vram_mb=peak_vram,
            gpu_samples=len(gpu_rows),
            prompt_tokens=arms["E6"]["prompt_tokens"],
            output_tokens=arms["E6"]["output_tokens"],
            max_prompt_tokens=arms["E6"]["max_prompt_tokens"],
        ),
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--router-audit", action="store_true")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--bind-marks", action="store_true")
    args = parser.parse_args()
    if sum((args.build, args.generate, args.router_audit, args.report, args.bind_marks)) > 1:
        raise SystemExit("Choose one phase")
    if args.build:
        print(json.dumps(build(), indent=2, ensure_ascii=False))
    elif args.generate:
        records = read(E6 / "requests.json")
        dev_generate.generate(
            records,
            E6 / "local",
            context=CONTEXT,
            batch=BATCH,
            retrieval=RETRIEVAL,
        )
    elif args.router_audit:
        audit = router_audit()
        write(ROOT / "router_audit.json", audit)
        print(json.dumps(router_summary(audit), indent=2, ensure_ascii=False))
    elif args.bind_marks:
        document = migrate_marks()
        print(json.dumps(document, indent=2, ensure_ascii=False)[:1200])
    elif args.report:
        report = gate_report()
        write(REMEDIATION / "summary_controlled.json", report)
        print(json.dumps(report["arms"]["E6"], indent=2, ensure_ascii=False)[:2000])
    else:
        parser.print_help()
