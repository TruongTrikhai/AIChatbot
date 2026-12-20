"""Verify a complete parse against the input snapshot and stored extraction layers."""

import argparse
from bisect import bisect_right
from collections import Counter
from dataclasses import fields
import json
from pathlib import Path

from src.ingestion import crawler, scan_pages, wage_tables
from src.ingestion.crawler import sha256
from src.ingestion.legal_parser import (
    Block,
    StructureError,
    numbering_warnings,
    parse_legal_text,
    validate_structure,
)
from src.ingestion.manifest import load_legal_manifest
from src.ingestion.parse_snapshot import ADDITIONAL, DAY4, TRANSITION, prepare_pages


def require(condition, reason):
    if not condition:
        raise StructureError(reason)


def checked_bytes(path, digest):
    data = path.read_bytes()
    require(sha256(data) == digest, f"Hash mismatch for {path.name}")
    return data


def rebuild(folder, sources, assets):
    """Replay page assembly using the stored raw extracts, including rotated forms."""
    pdfs = [a for a in assets if a["path"].endswith(".pdf")]
    selected = [a for a in pdfs if a["method"] == "audited_supplement"] or pdfs
    require(
        [(s["path"], s["pdf_sha256"]) for s in sources]
        == [(a["path"], a["content_hash"]) for a in selected],
        "Wrong source PDFs or order",
    )
    parts = []
    ocr = set()
    for source in sources:
        name = Path(source["path"]).name
        scan = folder.name in scan_pages.ARTICLE_PAGES
        forms = source["path"] == "nd_145_2020/congbao-2.pdf"
        if scan:
            pages = [""] * 9
        else:
            raw = checked_bytes(folder / f"{name}.txt", source["text_sha256"])
            pages = raw.decode("utf-8-sig").split("\f")
        expected = set(range(1, 10)) if scan else {16, 17} if forms else set()
        hashes = source.get("ocr_sha256", {})
        require(set(hashes) == {str(i) for i in expected}, "Wrong OCR page set")
        if expected:
            require(source["ocr_model_sha256"] == scan_pages.VIE_HASH, "Unexpected OCR model")
        for n in expected:
            raw = checked_bytes(folder / f"{name}.{n}.ocr.txt", hashes[str(n)])
            pages[n - 1] = raw.decode()
            ocr.add((source["path"], n))
        parts.append((source["path"], "\f".join(pages)))
    text, pages = prepare_pages(parts)
    for page in pages:
        if (page["file"], page["page"]) in ocr:
            page["ocr"] = True
    return text, pages


def check_records(rows, text, pages, doc, expected_articles):
    blocks = [
        Block(
            **{f.name: row[f.name] for f in fields(Block) if f.name != "hierarchy_path"},
            hierarchy_path=tuple(row["hierarchy_path"]),
        )
        for row in rows
    ]
    counts = validate_structure(blocks, text, expected_articles=expected_articles)
    replay = parse_legal_text(
        text,
        doc_number=doc.doc_number,
        valid_from=doc.valid_from.isoformat() if doc.valid_from else None,
        valid_to=doc.valid_to.isoformat() if doc.valid_to else None,
        reference_only=doc.role == "consolidated",
        article_only=doc.doc_slug in scan_pages.ARTICLE_PAGES,
    )
    require(len(replay) == len(blocks), "Different block count on replay")
    warnings = numbering_warnings(blocks)
    transitions = {
        b.hierarchy_path
        for b in blocks
        if b.kind == "article" and TRANSITION.match(b.verbatim_text.strip())
    }
    starts = [p["start"] for p in pages]
    held = 0
    for row, block, parsed in zip(rows, blocks, replay):
        require(
            (block.start, block.end, block.kind, block.hierarchy_path)
            == (parsed.start, parsed.end, parsed.kind, parsed.hierarchy_path),
            "Changed parser boundaries",
        )
        require(
            (row["doc_slug"], row["doc_number"], row["role"])
            == (doc.doc_slug, doc.doc_number, doc.role),
            "Wrong document metadata",
        )
        require(sha256(block.verbatim_text.encode()) == row["content_hash"], "Bad fragment hash")
        first = bisect_right(starts, block.start) - 1
        last = bisect_right(starts, block.end - 1) - 1
        require(
            (first, last) == (row["first_page_index"], row["last_page_index"]), "Wrong page span"
        )
        ocr = any(p.get("ocr") for p in pages[first : last + 1])
        review = ocr or any(block.hierarchy_path[: len(k)] == k for k in warnings)
        transition = any(block.hierarchy_path[: len(k)] == k for k in transitions)
        require(
            row["ocr"] is ocr and row["needs_review"] is review and row["transition"] is transition,
            "Incorrect review or transition flags",
        )
        held += review
        if review or doc.role == "consolidated" or block.kind not in {"article", "clause", "point"}:
            require(block.embedding_text is None, "Unexpected retrieval text")
        else:
            require(
                block.embedding_text and block.embedding_text == parsed.embedding_text,
                "Missing or changed retrieval text",
            )
    return blocks, {
        "counts": counts,
        "blocks": len(blocks),
        "review_blocks": held,
        "numbering_warnings": {" / ".join(k): v for k, v in warnings.items()},
        "transition_articles": sorted(k[-1] for k in transitions),
        "ocr_pages": sum(p.get("ocr", False) for p in pages),
        "low_text_pages": [p for p in pages if len(text[p["start"] : p["end"]].strip()) < 100],
        "reconstructed": "".join(b.verbatim_text for b in blocks) == text,
    }


def check_tables(table, blocks, starts, doc):
    expected = wage_tables.extract_tables(doc.doc_slug, blocks, starts)
    require(
        table
        == dict(
            expected,
            doc_slug=doc.doc_slug,
            doc_number=doc.doc_number,
            valid_from=doc.valid_from.isoformat(),
            valid_to=doc.valid_to.isoformat() if doc.valid_to else None,
        ),
        "Wage cells, annexes or effective dates differ from source",
    )


def audit_document(folder, result, assets, doc):
    slug = doc.doc_slug
    text, pages = rebuild(folder, result["sources"], assets)
    require(
        text.encode() == checked_bytes(folder / "prepared.txt", result["prepared_sha256"]),
        "Text differs from extracts",
    )
    require(
        pages == json.loads((folder / "pages.json").read_bytes()), "Page map differs from extracts"
    )
    raw = checked_bytes(folder / "blocks.jsonl", result["blocks_sha256"])
    rows = [json.loads(line) for line in raw.splitlines()]
    blocks, stats = check_records(rows, text, pages, doc, (DAY4 | ADDITIONAL)[slug])
    stats.update(wage_rows=0, area_sections=0)
    if slug in wage_tables.ANNEX_COUNTS:
        table = json.loads(checked_bytes(folder / "tables.json", result["tables_sha256"]))
        check_tables(table, blocks, [p["start"] for p in pages], doc)
        stats.update(wage_rows=len(table["rates"]), area_sections=len(table["areas"]))
    require(
        stats["reconstructed"] and all(result[k] == v for k, v in stats.items()), "Report mismatch"
    )
    low_text = len(stats.pop("low_text_pages"))
    return dict(
        doc_slug=slug,
        expected_articles=(DAY4 | ADDITIONAL)[slug],
        embeddable=sum(b.embedding_text is not None for b in blocks),
        ocr_blocks=sum(row["ocr"] for row in rows),
        transition_blocks=sum(row["transition"] for row in rows),
        pages=len(pages),
        characters=len(text),
        articles=stats["counts"]["article"],
        low_text=low_text,
        **stats,
    )


def audit(report: Path, index: Path):
    info = json.loads(report.read_bytes())
    raw = json.loads(checked_bytes(index, info["index_sha256"]))
    crawler.verify(index)
    require(
        info["source_run"] == raw["run_id"]
        and info["manifest_sha256"] == raw["manifest_sha256"]
        and raw["include_supplements"],
        "Incorrect source run",
    )
    assets = {d["doc_slug"]: d["assets"] for d in raw["documents"]}
    results = {d["doc_slug"]: d for d in info["documents"]}
    require(
        len(results) == len(info["documents"]) and set(results) == set(assets),
        "Incomplete or duplicate document set",
    )
    documents = []
    totals = Counter()
    for doc in load_legal_manifest().get_required_documents():
        slug = doc.doc_slug
        result = results[slug]
        require(
            (doc.doc_number, doc.role) == (result["doc_number"], result["role"]),
            "Wrong report document",
        )
        stats = audit_document(report.parent / slug, result, assets[slug], doc)
        documents.append(stats)
        totals.update({k: v for k, v in stats.items() if isinstance(v, int)})
    return {
        "run_id": info["run_id"],
        "source_run": info["source_run"],
        "totals": dict(totals),
        "documents": documents,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    cli.add_argument("index", type=Path)
    args = cli.parse_args()
    print(json.dumps(audit(args.report, args.index), ensure_ascii=False, indent=2))
