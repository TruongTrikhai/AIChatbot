"""Build the Day 4 structural corpus from an offline, verified Day 3 snapshot."""

from __future__ import annotations

import argparse
from bisect import bisect_right
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
from uuid import uuid4

from configs.settings import settings
from src.ingestion import crawler
from src.ingestion.legal_parser import (
    numbering_warnings,
    parse_legal_text,
    validate_structure,
    StructureError,
)
from src.ingestion.manifest import load_legal_manifest

# Audited sequence in the main instrument, excluding forms in annexes.
DAY4 = {
    "blld_2019": 220,
    "blld_vbhn_18_2026": 220,
    "nd_145_2020": 115,
    "nd_283_2026": 68,
    "nd_12_2022": 64,
    "nd_293_2025": 5,
    "nd_74_2024": 5,
    "nd_399_2026": 5,
    "nd_158_2025": 45,
    "nd_159_2025": 18,
    "nd_374_2025": 46,
}
HEADER = re.compile(r"(?:\d+\s+)?CÔNG BÁO/Số [\d +]+/Ngày [\d-]+(?:\s+\d+)?")
NEXT = re.compile(r"\(Xem tiếp theo Công báo số [\d +]+\)")
CONTINUED = re.compile(r"\(Tiếp theo Công báo số [\d +]+\)")


def prepare_pages(parts: list[tuple[str, str]]) -> tuple[str, list[dict]]:
    """Retain page provenance for the prepared text. Preserve the raw extracts separately."""
    pages = []
    chunks = []
    offset = 0
    for file, body in parts:
        source_pages = body.replace("\r\n", "\n").split("\f")
        while source_pages and not source_pages[-1].strip():
            source_pages.pop()
        if not source_pages:
            raise StructureError(f"No text in {file}")
        for number, page in enumerate(source_pages, 1):
            lines = page.splitlines(keepends=True)
            # The second volume sometimes repeats the publisher/title before
            # the continuation banner. Do not include that in the preceding clause.
            if number == 1 and len(parts) > 1:
                for i, line in enumerate(lines[:25]):
                    if CONTINUED.fullmatch(line.strip()):
                        lines = lines[i + 1 :]
                        break
            lines = [
                line
                for i, line in enumerate(lines)
                if not HEADER.fullmatch(line.strip())
                and not (i == 0 and number > 1 and line.strip() == str(number))
                and not NEXT.fullmatch(line.strip())
            ]
            content = "".join(lines).strip("\n")
            if content:
                content += "\n"
            pages.append(
                {"file": file, "page": number, "start": offset, "end": offset + len(content)}
            )
            chunks.append(content)
            offset += len(content)
    return "".join(chunks), pages


def extract_pdf(pdf: Path) -> bytes:
    p = subprocess.run(
        ["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, timeout=90
    )
    if p.returncode or not p.stdout.strip():
        raise StructureError(
            f"Cannot extract {pdf.name}: {p.stderr.decode('utf8','replace')[:300]}"
        )
    return p.stdout


def _write_json(path: Path, data) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n"
    )


def _parse_one(folder, snapshot, doc, assets):
    pdfs = [a for a in assets if a["path"].endswith(".pdf")]
    supplements = [a for a in pdfs if a["method"] == "audited_supplement"]
    if doc.text_source_url and not supplements:
        raise StructureError(f"{doc.doc_slug}: include audited Công báo PDFs via --supplements")
    parts = []
    sources = []
    for a in supplements or pdfs:
        pdf = snapshot / a["path"]
        if crawler.sha256(pdf.read_bytes()) != a["content_hash"]:
            raise StructureError(f"Source changed: {a['path']}")
        raw = extract_pdf(pdf)
        (folder / (pdf.name + ".txt")).write_bytes(raw)
        parts.append((a["path"], raw.decode("utf-8-sig")))
        sources.append(
            {"path": a["path"], "pdf_sha256": a["content_hash"], "text_sha256": crawler.sha256(raw)}
        )
    text, pages = prepare_pages(parts)
    reference = doc.role == "consolidated"
    blocks = parse_legal_text(
        text,
        doc_number=doc.doc_number,
        valid_from=doc.valid_from.isoformat() if doc.valid_from else None,
        valid_to=doc.valid_to.isoformat() if doc.valid_to else None,
        reference_only=reference,
    )
    counts = validate_structure(blocks, text, expected_articles=DAY4[doc.doc_slug])
    warnings = numbering_warnings(blocks)
    # Hold flagged numbering for review. The source stays intact and can be audited.
    text_bytes = text.encode("utf8")
    (folder / "prepared.txt").write_bytes(text_bytes)
    _write_json(folder / "pages.json", pages)
    # page indices here refer to the concatenated pages.json, including blank image pages.
    starts = [p["start"] for p in pages]
    target = folder / "blocks.jsonl"
    with target.open("x", encoding="utf-8", newline="\n") as f:
        for b in blocks:
            first = bisect_right(starts, b.start) - 1
            last = bisect_right(starts, b.end - 1) - 1
            record = {
                **asdict(b),
                "doc_slug": doc.doc_slug,
                "doc_number": doc.doc_number,
                "role": doc.role,
                "first_page_index": first,
                "last_page_index": last,
                "content_hash": crawler.sha256(b.verbatim_text.encode("utf8")),
            }
            record["needs_review"] = any(
                b.hierarchy_path[: len(prefix)] == prefix for prefix in warnings
            )
            if record["needs_review"]:
                record["embedding_text"] = None
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    restored = "".join(
        json.loads(line)["verbatim_text"] for line in target.read_text("utf8").split("\n") if line
    )
    if restored != text:
        raise StructureError("Serialized blocks fail reconstruction")
    return {
        "doc_slug": doc.doc_slug,
        "doc_number": doc.doc_number,
        "role": doc.role,
        "sources": sources,
        "counts": counts,
        "blocks": len(blocks),
        "prepared_sha256": crawler.sha256(text_bytes),
        "blocks_sha256": crawler.sha256(target.read_bytes()),
        "reconstructed": True,
        "numbering_warnings": {" / ".join(k): v for k, v in warnings.items()},
        "low_text_pages": [p for p in pages if len(text[p["start"] : p["end"]].strip()) < 100],
    }


def build(index: Path, output_root: Path) -> Path:
    started_at = datetime.now(timezone.utc)
    source_hash = crawler.sha256(index.read_bytes())
    crawler.verify(index)
    data = json.loads(index.read_text(encoding="utf8"))
    if crawler.sha256(index.read_bytes()) != source_hash or not data["include_supplements"]:
        raise StructureError("Require a stable verified snapshot including --supplements")
    manifest = load_legal_manifest()
    docs = {d.doc_slug: d for d in manifest.get_required_documents()}
    assets = {r["doc_slug"]: r["assets"] for r in data["documents"]}
    run_id = started_at.strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:10]
    output = output_root / run_id
    output.mkdir(exist_ok=False, parents=True)
    report = {
        "run_id": run_id,
        "source_run": data["run_id"],
        "index_sha256": source_hash,
        "manifest_sha256": data["manifest_sha256"],
        "started_at": started_at.isoformat(),
        "documents": [],
    }
    for slug in DAY4:
        folder = output / slug
        folder.mkdir()
        result = _parse_one(folder, index.parent, docs[slug], assets[slug])
        report["documents"].append(result)
        print(slug, result["counts"], result["numbering_warnings"], flush=True)
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    tmp = output / "report.tmp"
    _write_json(tmp, report)
    return tmp.replace(output / "report.json")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("index", type=Path)
    cli.add_argument("--output-root", type=Path, default=settings.paths.data_processed / "day4")
    args = cli.parse_args()
    try:
        print(build(args.index, args.output_root))
    except (ValueError, OSError, subprocess.SubprocessError, KeyError) as exc:
        cli.exit(1, f"Review required: {exc}\n")


if __name__ == "__main__":
    main()
