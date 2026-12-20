"""Compare two complete parser reports. Only write review artifacts, never publish."""

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from difflib import unified_diff
from pathlib import Path
from uuid import uuid4

from src.ingestion.chunker import KINDS, provision_id
from src.ingestion.completeness import checked_bytes, require
from src.ingestion.crawler import sha256


@dataclass(frozen=True)
class Snapshot:
    run_id: str
    report_hash: str
    manifest_hash: str
    documents: dict
    blocks: dict
    text_hashes: dict


def load_snapshot(report: Path) -> Snapshot:
    """Verify the stored text spans before comparing, including held and OCR spans."""
    raw = report.read_bytes()
    info = json.loads(raw)
    documents, blocks, text_hashes = {}, {}, {}
    for doc in info["documents"]:
        slug, number = doc["doc_slug"], doc["doc_number"]
        require(re.fullmatch(r"[A-Za-z0-9_-]+", slug), "Unsafe document slug")
        require(
            slug not in documents and doc["reconstructed"] is True,
            "Duplicate or incomplete document",
        )
        folder = report.parent / slug
        prepared = checked_bytes(folder / "prepared.txt", doc["prepared_sha256"]).decode()
        lines = checked_bytes(folder / "blocks.jsonl", doc["blocks_sha256"]).splitlines()
        require(lines and len(lines) == doc["blocks"], "Invalid block count")
        if doc["tables_sha256"]:
            checked_bytes(folder / "tables.json", doc["tables_sha256"])
        documents[slug] = dict(
            doc_number=number,
            role=doc["role"],
            pdf_hashes=[s["pdf_sha256"] for s in doc["sources"]],
            tables_hash=doc["tables_sha256"],
        )
        text_hashes[slug] = doc["prepared_sha256"]
        position = 0
        serial = Counter()
        for line in lines:
            block = json.loads(line)
            text, kind, path = block["verbatim_text"], block["kind"], block["hierarchy_path"]
            require(
                block["doc_number"] == number
                and block["doc_slug"] == slug
                and block["role"] == doc["role"],
                "Wrong document identity",
            )
            require(
                block["start"] == position
                and block["end"] == position + len(text)
                and text
                and prepared[position : block["end"]] == text
                and sha256(text.encode()) == block["content_hash"],
                "Invalid span or content hash",
            )
            position = block["end"]
            if kind in KINDS:
                pid = provision_id(number, path)
            else:
                # Structural material and forms have no legal provision ID.
                key = json.dumps([slug, kind, path], ensure_ascii=False)
                serial[key] += 1
                pid = f"aux:{key}:{serial[key]}"
            require(pid not in blocks, f"Duplicate provision: {pid}")
            blocks[pid] = block
        require(position == len(prepared), "Incomplete reconstruction")
    require(documents, "Empty snapshot")
    require(
        len({d["doc_number"] for d in documents.values()}) == len(documents),
        "Duplicate document number",
    )
    return Snapshot(
        info["run_id"], sha256(raw), info["manifest_sha256"], documents, blocks, text_hashes
    )


def review_item(kind, key, change, before, after):
    return dict(
        scope=kind,
        key=key,
        change=change,
        before=before,
        after=after,
        status="pending_human_review",
        reviewer=None,
        decision=None,
    )


def describe(block):
    if block is None:
        return None
    return {
        k: block[k]
        for k in (
            "doc_slug",
            "kind",
            "hierarchy_path",
            "content_hash",
            "start",
            "end",
            "first_page_index",
            "last_page_index",
            "ocr",
            "needs_review",
            "transition",
        )
    }


def compare(old: Snapshot, new: Snapshot):
    """Compare by stable ID. Page and character shifts alone do not change a provision."""
    if old.manifest_hash != new.manifest_hash:
        yield review_item("manifest", "manifest", "metadata", old.manifest_hash, new.manifest_hash)
    for slug in sorted(old.documents.keys() | new.documents.keys()):
        a, b = old.documents.get(slug), new.documents.get(slug)
        if a != b:
            change = "added" if not a else "removed" if not b else "metadata"
            yield review_item("document", slug, change, a, b)
    for pid in sorted(old.blocks.keys() | new.blocks.keys()):
        a, b = old.blocks.get(pid), new.blocks.get(pid)
        if a is None:
            change = "added"
        elif b is None:
            change = "removed"
        elif a["content_hash"] != b["content_hash"]:
            change = "modified"
        elif any(
            a[k] != b[k]
            for k in ("hierarchy_path", "doc_slug", "kind", "ocr", "needs_review", "transition")
        ):
            change = "metadata"
        else:
            continue
        scope = "structure" if pid.startswith("aux:") else "provision"
        # Older parses sometimes put a signature inside the last clause.
        # Different span hashes with identical document bytes mean resegmentation.
        slug = (a or b)["doc_slug"]
        if (
            change != "metadata"
            and slug in old.text_hashes
            and old.text_hashes[slug] == new.text_hashes.get(slug)
            and old.documents[slug]["doc_number"] == new.documents[slug]["doc_number"]
            and (not b or b["doc_slug"] == slug)
        ):
            change = "resegmented"
        item = review_item(scope, pid, change, describe(a), describe(b))
        left, right = (x["verbatim_text"] if x else "" for x in (a, b))
        item["patch"] = list(
            unified_diff(
                left.splitlines(keepends=True),
                right.splitlines(keepends=True),
                fromfile="before",
                tofile="after",
                lineterm="",
            )
        )
        yield item


def simulate_clause(snapshot, pid):
    """Create a comparison-only copy of one span. Never generate a corpus revision."""
    block = snapshot.blocks.get(pid)
    require(
        block and block["kind"] == "clause" and not block["ocr"] and not block["needs_review"],
        "Choose a clean clause",
    )
    text = "[D9 SIMULATION] " + block["verbatim_text"]
    simulated = dict(
        block,
        verbatim_text=text,
        content_hash=sha256(text.encode()),
        end=block["start"] + len(text),
    )
    return replace(
        snapshot,
        run_id="simulation",
        report_hash="",
        blocks={**snapshot.blocks, pid: simulated},
        text_hashes={k: v for k, v in snapshot.text_hashes.items() if k != block["doc_slug"]},
    )


def build(before: Path, after: Path | None, output: Path, *, simulate=None):
    require(
        (after is None) != (simulate is None), "Choose either a candidate report or a simulation"
    )
    old = load_snapshot(before)
    new = simulate_clause(old, simulate) if simulate is not None else load_snapshot(after)
    items = list(compare(old, new))
    if simulate is not None:
        require(
            len(items) == 1 and items[0]["key"] == simulate and items[0]["change"] == "modified",
            "Simulation did not isolate one change",
        )
    for item in items:
        item["simulation"] = simulate is not None
    started = datetime.now(timezone.utc)
    run = started.strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:10]
    folder = output / run
    folder.mkdir(parents=True, exist_ok=False)
    payload = "".join(
        json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in items
    ).encode()
    (folder / "review_queue.jsonl").write_bytes(payload)

    def summary(s):
        return dict(
            run_id=s.run_id,
            report_sha256=s.report_hash or None,
            manifest_sha256=s.manifest_hash,
            documents=len(s.documents),
            provisions=sum(x["kind"] in KINDS for x in s.blocks.values()),
        )

    result = dict(
        run_id=run,
        created_at=started.isoformat(),
        before=summary(old),
        after=summary(new),
        simulated_clause=simulate,
        queue_sha256=sha256(payload),
        pending=len(items),
        changes=Counter(x["change"] for x in items),
        by_scope=Counter(x["scope"] for x in items),
        provision_changes=Counter(x["change"] for x in items if x["scope"] == "provision"),
        publish_allowed=False,
    )
    tmp = folder / "report.tmp"
    tmp.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    return tmp.replace(folder / "report.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--after", type=Path)
    target.add_argument("--simulate-clause")
    parser.add_argument("--output", type=Path, default=Path("data/processed/day9"))
    args = parser.parse_args()
    print(build(args.before, args.after, args.output, simulate=args.simulate_clause))
