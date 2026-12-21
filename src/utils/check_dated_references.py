"""Verify local public sources and reproduce the occurrence-level D20 review."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, timedelta
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path

from src.ingestion.amendments import AMENDMENT, CHANGE, END, ORIGINAL, POINT
from src.ingestion.corpus import CORPUS, GRAPH_HASH, checked
from src.ingestion.dated_references import (
    EDITION_OFFSETS,
    DatedGraph,
    REVIEWED_THROUGH,
    portals,
    windows,
)
from src.ingestion.publish_corpus import DIGEST
from src.ingestion.review_references import table, verify_anchor
from src.rag.expansion import Expander
from src.rag.vector_store import Hit, VectorStore

REPORT = Path("docs/reference_windows_d20.csv")
DAY = timedelta(days=1)


def check_editions(folder, versions):
    files = {
        "20-VBHN-2022": (
            "l15c",
            "08e8479d0bf16c7537cc6826df0433bafc84aca5614604f43210d417db2968c8",
        ),
        "171-VBHN-2026": (
            "l15",
            "c938f21c7d0f92f4b3264560c6c3f45508675623115c138cdaf0f98c6feda168",
        ),
        "08-BNV-2026": ("n112", "b43fe664821121037d31fcbef9ed74d20020be11ef50926ae135fc1fcd065420"),
    }
    texts = {}
    for key, (stem, digest) in files.items():
        text = (folder / (stem + ".txt")).read_text("utf8")
        if sha256(text.encode()).hexdigest() != digest:
            raise ValueError("Changed consolidated text")
        texts[key] = text
    for (edition, section), offset in EDITION_OFFSETS.items():
        kind = "supplement" if edition in texts else "quotation"
        verify_anchor(
            dict(target=section, source=edition, offset=offset, kind=kind), versions, texts
        )
    return len(EDITION_OFFSETS)


def check_files(folder):
    """Validate by digest, including split PDFs. No dependence on local filenames."""
    with Path("docs/reference_sources_d20.csv").open(encoding="utf8") as f:
        expected = {r["file_sha256"] for r in csv.DictReader(f) if r["file_sha256"]}
    observed = {sha256(p.read_bytes()).hexdigest() for p in folder.glob("*.pdf")}
    if expected - observed:
        raise ValueError(f"Missing or changed PDF hashes: {expected - observed}")
    return len(expected)


def check_amendment(graph, rows):
    with VectorStore(rows=rows) as store:
        for day, wanted in (
            (CHANGE - DAY, ORIGINAL),
            (CHANGE, AMENDMENT),
            (END - DAY, AMENDMENT),
            (END, None),
        ):
            for path in ("điểm e khoản 3 Điều 57", "khoản 3 Điều 57", "Điều 57"):
                result = store.lookup(path + " Luật Việc làm 2013", day)
                versions = {r["version_id"] for r in result.chunks}
                if versions & {ORIGINAL, AMENDMENT} != ({wanted} if wanted else set()):
                    raise ValueError(f"Invalid amendment lookup {path} {day}")
            if graph.effective(ORIGINAL, day) != (wanted == ORIGINAL):
                raise ValueError("Stale provision")
            if day >= CHANGE:
                (edge,) = graph.resolve(AMENDMENT, day)
                link = edge["reading_link"]
                if (
                    link.target != POINT
                    or link.edition != (wanted or "")
                    or edge["target_version_id"]
                ):
                    raise ValueError("Invalid amendment link")


def audit(folder=None):
    root = CORPUS.parent / "backlog"
    path = root / "reference_graph.json"
    checked(path, GRAPH_HASH)
    graph = DatedGraph.load(path)
    rows = list(map(json.loads, checked(CORPUS, DIGEST).splitlines()))
    graph.urls = portals(rows)
    versions = defaultdict(str)
    for row in rows:
        versions[row["version_id"]] += row["verbatim_text"]
    sources = {}
    for row in table("sources"):
        key = row["document"]
        sources[key] = checked(root / "sources" / (key + ".txt"), row["text_sha256"]).decode()
    check_amendment(graph, rows)
    report = StringIO()
    writer = csv.writer(report, lineterminator="\n")
    writer.writerow(
        (
            "source",
            "position",
            "target",
            "role",
            "edition_windows_exclusive_end",
            "basis",
            "on_2026_12_21",
            "selected_edition",
        )
    )
    seen, targets, counts = set(), set(), Counter()
    if folder:
        counts["pdfs"] = check_files(folder)
        counts["edition_anchors"] = check_editions(folder, versions)
    expander = Expander(graph, rows, len)
    for src, edges in sorted(graph.outgoing.items()):
        node = graph.nodes[src]
        external = [e for e in edges if e["resolve_status"] == "located"]
        if external:
            first = date.fromisoformat(node["valid_from"])
            seed = Hit(expander.parts[src][0], 1.0, {}, {})
            result = expander.expand([seed], first, parents=False, max_hops=1)
            if [(r.position, r.target) for r in result.reading_links] != [
                (e["normalized_start"], e["target_provision_id"]) for e in external
            ]:
                raise ValueError("Expansion lost a reading link")
            counts["expanded_links"] += len(result.reading_links)
        for idx, edge in enumerate(edges):
            if edge["resolve_status"] != "located":
                continue
            pid = edge["target_provision_id"]
            key = (src, edge["normalized_start"], pid)
            if key in seen or edge["locator"]["target"] != pid:
                raise ValueError("Invalid occurrence")
            seen.add(key)
            targets.add(pid)
            verify_anchor(edge["locator"], versions, sources)
            choices = windows(edge)
            days = {REVIEWED_THROUGH, REVIEWED_THROUGH + DAY}
            for w in choices:
                if not graph.urls[w.edition].startswith("https://"):
                    raise ValueError("Unknown source")
                if w.start and w.stop and w.stop <= w.start:
                    raise ValueError("Reversed reference window")
                if (w.role == "reference") != bool(w.start):
                    raise ValueError("Invalid reading role")
            for previous, current in zip(choices, choices[1:]):
                if not previous.stop or previous.stop != current.start:
                    raise ValueError("Non-contiguous version history")
            for stamp in [node["valid_from"], node["valid_to"]] + [
                d for w in choices for d in (w.start, w.stop)
            ]:
                if stamp:
                    day = date.fromisoformat(stamp)
                    days.update((day - DAY, day, day + DAY))
            for day in sorted(days):
                out = graph.resolve(src, day)[idx]
                if out["target_version_id"] is not None:
                    raise ValueError("Review link promoted to evidence")
                counts["boundary_checks"] += 1
                if not graph.effective(src, day):
                    if out["reason"] != "source_outside_interval" or "reading_link" in out:
                        raise ValueError("Inactive source")
                    continue
                link = out["reading_link"]
                candidates = [
                    w
                    for w in choices
                    if w.start <= day.isoformat()
                    and (not w.stop or day.isoformat() < w.stop)
                    and (not w.start or day <= REVIEWED_THROUGH)
                ]
                if [w.edition for w in candidates] != ([link.edition] if link.edition else []):
                    raise ValueError("Incorrect dated edition")
                if link.target != pid or link.when != day or bool(link.url) != bool(link.edition):
                    raise ValueError("Wrong target or date")
            current = graph.resolve(src, REVIEWED_THROUGH)[idx].get("reading_link")
            status = current.status if current else "inactive_source"
            counts[status] += 1
            details = " | ".join(
                f"{w.edition} [{w.start},{w.stop})" if w.start else w.edition for w in choices
            )
            writer.writerow(
                (
                    *key,
                    choices[0].role,
                    details,
                    " | ".join(w.basis for w in choices),
                    status,
                    current.edition if current else "",
                )
            )
    if (len(seen), len(targets), len(sources)) != (209, 150, 36):
        raise ValueError("Reference coverage changed")
    return report.getvalue(), dict(
        counts, occurrences=len(seen), targets=len(targets), supplements=len(sources)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--pdf-dir", type=Path)
    args = parser.parse_args()
    report, counts = audit(args.pdf_dir)
    if args.write:
        REPORT.write_text(report, encoding="utf8", newline="\n")
    if REPORT.read_text("utf8") != report:
        raise ValueError("Dated reference report changed")
    print(json.dumps(counts, indent=2))
