"""Build immutable, versioned legal chunks from a verified offline parse."""

from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from configs.settings import make_qdrant_point_id, settings
from src.ingestion.completeness import audit, checked_bytes
from src.ingestion.crawler import sha256
from src.ingestion.legal_parser import StructureError
from src.ingestion.manifest import LegalDocumentSpec, load_legal_manifest

# Audited numbering exceptions are bound to exact D5 parser outputs. A changed
# source, path, warning, or OCR layer needs another review before reuse.
REVIEWED = {
    "nd_145_2020": "38074861fc067b7a7fcc6698a2db0e121f13d6cbf2b455c6406f4dea39c7462c",
    "nd_283_2026": "8a1fc1f2159867d777aaf5b8e0c7e5b47880d1356507ff43d09a0a59e1a5ce4c",
}
MAX_CHARS = 1200
KINDS = {"article", "clause", "point"}


def reviewed_reason(block, digest):
    slug = block["doc_slug"]
    if not digest or block["ocr"] or not block["needs_review"] or REVIEWED.get(slug) != digest:
        return None
    path = block["hierarchy_path"]
    if slug == "nd_145_2020" and path[:1] == ["Chương XI"]:
        return "duplicate_chapter_use_article"
    if slug == "nd_283_2026" and path[:2] == ["Chương I", "Điều 1"]:
        return "unnumbered_lead_no_inferred_clause"
    return None


def provision_id(doc_number: str, path: list[str]) -> str:
    prefix = doc_number.replace("/", "-").replace("Đ", "D")
    parts = [prefix]
    for label in path:
        name, _, n = label.partition(" ")
        if name in {"Điều", "Khoản", "Điểm"}:
            tag = {"Điều": "D", "Khoản": "K", "Điểm": "d"}[name]
            parts.append(tag + n.replace("đ", "dd"))
        elif label.startswith("Địa bàn "):
            parts.append("PL_" + label.removeprefix("Địa bàn "))
    result = "_".join(parts)
    if not re.fullmatch(
        r"[A-Z0-9-]+_(?:D[0-9]+(?:[a-z]|dd)?(?:_K[0-9]+(?:[a-z]|dd)?)?(?:_d(?:[a-z]|dd))?|PL_[0-9]+)",
        result,
    ):
        raise StructureError(f"Invalid provision: {result}")
    return result


@dataclass(frozen=True)
class Version:
    number: int
    valid_from: date
    valid_to: date | None = None

    def __post_init__(self):
        if (
            type(self.number) is not int
            or self.number < 1
            or not self.valid_from
            or (self.valid_to is not None and self.valid_to <= self.valid_from)
        ):
            raise StructureError("Invalid version number or empty interval")

    def contains(self, when: date):
        return self.valid_from <= when and (self.valid_to is None or when < self.valid_to)


def candidates(records, when: date, *, transition_ids=()):
    """Keep explicit transition evidence separate from normally effective provisions."""
    linked = set(transition_ids)
    for row in records:
        start = date.fromisoformat(row["valid_from"])
        end = date.fromisoformat(row["valid_to"]) if row["valid_to"] else None
        if start <= when and (end is None or when < end):
            yield row, "effective"
        elif end and when >= end and row["version_id"] in linked:
            yield row, "transition_evidence_only"


def spans(text: str, limit: int):
    """Prefer complete lines, then whitespace. Each separator belongs to one span."""
    if not text.strip() or limit < 1:
        raise StructureError("Empty provision or invalid chunk size")
    start = 0
    while start < len(text):
        end = min(start + limit, len(text))
        if end < len(text):
            split = text.rfind("\n", start, end)
            if split < start + limit // 2:
                split = text.rfind(" ", start, end)
            if split > start and text[start:split].strip():
                end = split + 1
        yield start, end
        start = end


def version_for(doc, pid, source_hash, revisions):
    """Only use provision dates explicitly attached to this exact text."""
    if pid not in revisions:
        return Version(1, doc.valid_from, doc.valid_to)
    record = revisions.pop(pid)
    if record["provision_hash"] != source_hash:
        raise StructureError(f"Revision text mismatch for {pid}")
    version = Version(
        record["number"],
        date.fromisoformat(record["valid_from"]),
        date.fromisoformat(record["valid_to"]) if record["valid_to"] else None,
    )
    if version.valid_from < doc.valid_from or (
        doc.valid_to and (not version.valid_to or version.valid_to > doc.valid_to)
    ):
        raise StructureError("Provision interval outside source document")
    return version


def chunk_block(
    doc: LegalDocumentSpec, block, pages, version: Version, *, digest=None, limit=MAX_CHARS
):
    reason = reviewed_reason(block, digest)
    if (
        doc.role == "consolidated"
        or doc.verification_status != "verified"
        or not doc.last_verified_at
        or not doc.official_source_url
    ):
        raise StructureError("Missing verified primary source")
    if block["doc_slug"] != doc.doc_slug or block["ocr"] or (block["needs_review"] and not reason):
        raise StructureError("Unreviewed block")
    path = block["hierarchy_path"]
    pid = provision_id(doc.doc_number, path)
    vid = f"{pid}_v{version.number}"
    start_date = version.valid_from.isoformat()
    end_date = version.valid_to.isoformat() if version.valid_to else None
    # The two printed Chapter XI titles cannot distinguish article IDs.
    breadcrumb = path[1:] if reason == "duplicate_chapter_use_article" else path
    scope = (
        "document"
        if (version.valid_from, version.valid_to) == (doc.valid_from, doc.valid_to)
        else "provision"
    )
    interval_name = "văn bản" if scope == "document" else "điều khoản"
    header = " | ".join(
        [
            doc.doc_number,
            doc.doc_title,
            *breadcrumb,
            f"Hiệu lực {interval_name} [{start_date}, {end_date or '…'})",
        ]
    )
    starts = [p["start"] for p in pages]
    text = block["verbatim_text"]
    if sha256(text.encode()) != block["content_hash"] or block["end"] - block["start"] != len(text):
        raise StructureError("Changed source text")
    rules = []
    if block["transition"]:
        rules.append(
            {
                "type": "transition_source",
                "source_version_id": vid,
                "status": "requires_interpretation",
            }
        )
    for i, (a, b) in enumerate(spans(text, limit), 1):
        chunk_id = f"{vid}_c{i:02d}"
        fragment = text[a:b]
        start, end = block["start"] + a, block["start"] + b
        first, last = bisect_right(starts, start) - 1, bisect_right(starts, end - 1) - 1
        if first < 0 or end > pages[last]["end"]:
            raise StructureError("Chunk outside source pages")
        yield {
            "qdrant_point_id": make_qdrant_point_id(vid, chunk_id),
            "provision_id": pid,
            "version_id": vid,
            "chunk_id": chunk_id,
            "doc_slug": doc.doc_slug,
            "doc_number": doc.doc_number,
            "doc_title": doc.doc_title,
            "topic_tags": list(doc.topics),
            "hierarchy_path": path,
            "kind": block["kind"],
            "parent_provision_id": provision_id(doc.doc_number, path[:-1])
            if block["kind"] in {"point", "clause"}
            else None,
            "verbatim_text": fragment,
            "embedding_text": f"[{header}]\n{fragment}",
            "valid_from": start_date,
            "valid_to": end_date,
            "temporal_scope": scope,
            "amended_by": list(doc.amended_by),
            "supersedes": doc.supersedes,
            "replaces": f"{pid}_v{version.number-1}" if version.number > 1 else None,
            "transitional_rules": rules,
            "source_url": doc.official_source_url,
            "text_source_url": doc.text_source_url,
            "last_verified_at": doc.last_verified_at.isoformat(),
            "content_hash": sha256(fragment.encode()),
            "provision_hash": block["content_hash"],
            "start": start,
            "end": end,
            "pages": [{"file": p["file"], "page": p["page"]} for p in pages[first : last + 1]],
            "numbering_note": reason,
        }


def register(db, chunks):
    """Reserve one complete version. Idempotent replay requires identical chunk boundaries."""
    first = chunks[0]
    pid, vid = first["provision_id"], first["version_id"]
    start, end = first["valid_from"], first["valid_to"]
    signature = sha256(json.dumps([(c["chunk_id"], c["content_hash"]) for c in chunks]).encode())
    existing = db.execute(
        "SELECT pid, start, end, signature FROM versions WHERE vid=?", (vid,)
    ).fetchone()
    if existing:
        if existing != (pid, start, end, signature):
            raise StructureError(f"Version changed in place: {vid}")
        return
    overlap = db.execute(
        "SELECT vid FROM versions WHERE pid=? AND (? IS NULL OR start < ?) AND (end IS NULL OR end > ?)",
        (pid, end, end, start),
    ).fetchone()
    if overlap:
        raise StructureError(f"Overlapping versions of {pid}")
    db.execute("INSERT INTO versions VALUES (?,?,?,?,?)", (vid, pid, start, end, signature))
    db.executemany(
        "INSERT INTO points VALUES (?,?)", [(c["qdrant_point_id"], c["chunk_id"]) for c in chunks]
    )


def init_registry(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS versions (vid TEXT PRIMARY KEY, pid TEXT, start TEXT, end TEXT, signature TEXT)"
    )
    db.execute("CREATE INDEX IF NOT EXISTS by_provision ON versions(pid)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS points (point_id TEXT PRIMARY KEY, chunk_id TEXT UNIQUE)"
    )


def eligible(folder, result, counts):
    raw = checked_bytes(folder / "blocks.jsonl", result["blocks_sha256"])
    digest = sha256(raw)
    for line in raw.splitlines():
        row = json.loads(line)
        reason = reviewed_reason(row, digest)
        if row["needs_review"] and not reason:
            counts["held"] += 1
            continue
        if row["kind"] not in KINDS:
            if reason:
                counts["reviewed_headings"] += 1
            continue
        if reason:
            counts["reviewed_provisions"] += 1
        yield row
    if result["tables_sha256"]:
        table = json.loads(checked_bytes(folder / "tables.json", result["tables_sha256"]))
        for area in table["areas"]:
            yield dict(
                area,
                doc_slug=table["doc_slug"],
                kind="area",
                hierarchy_path=["Phụ lục", f"Địa bàn {area['number']}"],
                needs_review=False,
                ocr=False,
                transition=False,
            )
            counts["areas"] += 1


def build(report: Path, index: Path, output_root: Path, versions: Path | None = None):
    revisions = json.loads(versions.read_bytes()) if versions else {}
    if not isinstance(revisions, dict):
        raise StructureError("Expected a provision revision mapping")
    started = datetime.now(timezone.utc)
    inputs = report.read_bytes()
    audit(report, index)
    if report.read_bytes() != inputs:
        raise StructureError("Input report changed during audit")
    info = json.loads(inputs)
    by_slug = {d["doc_slug"]: d for d in info["documents"]}
    manifest = load_legal_manifest()
    run_id = started.strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:10]
    output = output_root / run_id
    output.mkdir(parents=True, exist_ok=False)
    target = output / "chunks.jsonl"
    seen = set()
    points = set()
    totals = Counter()
    documents = []
    db = sqlite3.connect(output_root / "identities.sqlite")
    try:
        init_registry(db)
        with db, target.with_suffix(".tmp").open("x", encoding="utf8", newline="\n") as stream:
            db.execute("BEGIN IMMEDIATE")
            for doc in manifest.get_required_documents():
                if doc.role == "consolidated":
                    continue
                slug = doc.doc_slug
                result = by_slug[slug]
                folder = report.parent / slug
                pages = json.loads((folder / "pages.json").read_bytes())
                counts = Counter()
                for block in eligible(folder, result, counts):
                    pid = provision_id(doc.doc_number, block["hierarchy_path"])
                    version = version_for(doc, pid, block["content_hash"], revisions)
                    chunks = list(
                        chunk_block(doc, block, pages, version, digest=result["blocks_sha256"])
                    )
                    vid = chunks[0]["version_id"]
                    if vid in seen:
                        raise StructureError(f"Duplicate provision: {vid}")
                    seen.add(vid)
                    if "".join(c["verbatim_text"] for c in chunks) != block["verbatim_text"]:
                        raise StructureError("Fragment reconstruction failed")
                    counts["provisions"] += 1
                    counts["split_provisions"] += int(len(chunks) > 1)
                    counts["transition_sources"] += int(block["transition"])
                    register(db, chunks)
                    for c in chunks:
                        if c["qdrant_point_id"] in points:
                            raise StructureError("Duplicate point")
                        points.add(c["qdrant_point_id"])
                        counts["chunks"] += 1
                        stream.write(json.dumps(c, ensure_ascii=False) + "\n")
                totals.update(counts)
                documents.append({"doc_slug": slug, **counts})
            if revisions:
                raise StructureError(f"Unmatched revision keys: {sorted(revisions)}")
    finally:
        db.close()
    target.with_suffix(".tmp").replace(target)
    result = {
        "run_id": run_id,
        "parsed_run": info["run_id"],
        "manifest_sha256": info["manifest_sha256"],
        "input_sha256": sha256(inputs),
        "started_at": started.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "chunks_sha256": sha256(target.read_bytes()),
        "totals": dict(totals),
        "documents": documents,
    }
    tmp = output / "report.tmp"
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    return tmp.replace(output / "report.json")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    cli.add_argument("index", type=Path)
    cli.add_argument("--output-root", type=Path, default=settings.paths.data_processed / "day7")
    cli.add_argument(
        "--versions", type=Path, help="Reviewed per-provision intervals and text hashes"
    )
    args = cli.parse_args()
    print(build(args.report, args.index, args.output_root, args.versions))
