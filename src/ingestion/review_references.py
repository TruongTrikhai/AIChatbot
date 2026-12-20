"""Apply pinned, occurrence-level decisions to the Day 8 graph without changing the snapshot."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from src.ingestion.reference_graph import ReferenceGraph

GRAPH_HASH = "6aee273424bab4f008ca0a8f5231c1fe6782e940200ef2712de0f767f91376ba"
CHUNK_HASH = "fa4b35b63f4a28c90edc13ffdb8d19ee7a5b67816f176a628495560fb36ff1c4"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(issue):
    return digest(json.dumps(issue, ensure_ascii=False, sort_keys=True).encode())


def table(name):
    with Path(f"docs/reference_{name}_d8.csv").open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def unique(rows, key):
    index = {r[key]: r for r in rows}
    if len(index) != len(rows) or "" in index:
        raise ValueError(f"Invalid or duplicate {key}")
    return index


def verify_anchor(row, versions, sources):
    pid, source, kind = row["target"], row["source"], row["kind"]
    if kind == "core":
        if source not in versions or source.rsplit("_v", 1)[0] != pid or row["offset"]:
            raise ValueError(f"Invalid core anchor {pid}")
        return
    if kind not in {"quotation", "supplement"}:
        raise ValueError("Unknown anchor kind")
    text = (versions if kind == "quotation" else sources)[source]
    pos = int(row["offset"])
    tag = pid.split("_")[-1]
    if tag.startswith("D"):
        marker = r"“?Điều\s+" + re.escape(tag[1:]) + r"\s*[.:-]"
    elif tag.startswith("K"):
        marker = re.escape(tag[1:]) + r"[.-]"
    else:
        marker = re.escape("đ" if tag == "ddd" else tag[1:]) + r"\)"
    if not 0 <= pos < len(text) or not re.match(marker, text[pos:].lstrip()):
        raise ValueError(f"Missing anchor {pid}")


def review(graph, decisions, anchors):
    """Expand lists and retain external links only as non-executable source locators."""
    pending = unique(decisions, "issue_sha256")
    locators = unique(anchors, "target")
    records, edges, used = [], [], set()
    for group in graph.outgoing.values():
        for edge in group:
            if edge["resolve_status"] == "resolved":
                edges.append(edge)
                continue
            row = pending.pop(fingerprint(edge), None)
            if (
                not row
                or row["source_version_id"] != edge["source_version_id"]
                or int(row["normalized_start"]) != edge["normalized_start"]
            ):
                raise ValueError("Unreviewed or changed occurrence")
            targets = row["targets"].split()
            heading = row["decision"] == "quoted_heading"
            if heading != (not targets) or len(set(targets)) != len(targets):
                raise ValueError("Empty or repeated target")
            if heading and edge["reason"] != "ambiguous_amendment":
                raise ValueError("Unexpected quoted heading")
            if edge["target_provision_id"] and targets != [edge["target_provision_id"]]:
                raise ValueError("Explicit target changed")
            records.append(dict(row, targets=targets, original_status=edge["resolve_status"]))
            for pid in targets:
                anchor = locators[pid]
                used.add(pid)
                core = anchor["kind"] == "core"
                if core and anchor["source"] not in graph.versions.get(pid, ()):
                    raise ValueError("Missing core version")
                edges.append(
                    dict(
                        edge,
                        target_provision_id=pid,
                        review_decision=row["decision"],
                        resolve_status="resolved" if core else "located",
                        reason=None if core else "external_version_unverified",
                        locator=anchor,
                    )
                )
    if pending or used != set(locators):
        raise ValueError("Unused decisions or anchors")
    return ReferenceGraph(graph.nodes, edges), records


def build(graph_file, chunk_file, root):
    if (
        digest(graph_file.read_bytes()) != GRAPH_HASH
        or digest(chunk_file.read_bytes()) != CHUNK_HASH
    ):
        raise ValueError("Review belongs to different inputs")
    versions = defaultdict(str)
    for line in chunk_file.read_bytes().splitlines():
        row = json.loads(line)
        versions[row["version_id"]] += row["verbatim_text"]
    sources = {}
    for row in table("sources"):
        key = row["document"]
        if not re.fullmatch("[A-Za-z0-9-]+", key):
            raise ValueError("Invalid source ID")
        data = (root / "sources" / f"{key}.txt").read_bytes()
        if digest(data) != row["text_sha256"]:
            raise ValueError(f"Different supplement {key}")
        sources[key] = data.decode()
    versions = dict(versions)
    anchors = table("anchors")
    for anchor in anchors:
        verify_anchor(anchor, versions, sources)
    graph, records = review(ReferenceGraph.load(graph_file), table("decisions"), anchors)
    graph.save(root / "reference_graph.json")
    result = dict(
        graph_sha256=digest((root / "reference_graph.json").read_bytes()),
        occurrences=len(records),
        headings=sum(not r["targets"] for r in records),
        targets=Counter(a["kind"] for a in anchors),
        documents=len(sources),
        edges=Counter(e["resolve_status"] for group in graph.outgoing.values() for e in group),
    )
    (root / "reference_review.json").write_text(
        json.dumps(dict(result, records=records), ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    parser.add_argument("chunks", type=Path)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.graph, args.chunks, args.root)))
