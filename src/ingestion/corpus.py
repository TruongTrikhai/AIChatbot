"""Freeze the D7 primary-source chunks and audit them offline for the v1 release."""

from collections import Counter, defaultdict
from datetime import date
import json
from math import ceil
from pathlib import Path
import re
import unicodedata

from configs.settings import settings
from src.ingestion.crawler import sha256
from src.ingestion.manifest import load_legal_manifest
from src.ingestion.reference_graph import ReferenceGraph, assemble
from src.utils.check_ai_review import validate
from src.utils.check_contract_block import _read

ROOT = Path("data/processed")
CHUNKS = ROOT / "day7/20261220T114303Z-2abf2a441e"
EVAL = Path("data/eval")
CORPUS = ROOT / "corpus_v1.jsonl"
CHECKSUM = ROOT / "corpus_v1.sha256"
REPORT = ROOT / "corpus_v1.eda.json"
# Only these exact inputs may produce v1. A subsequent release gets its own pins.
CHUNKS_HASH = "fa4b35b63f4a28c90edc13ffdb8d19ee7a5b67816f176a628495560fb36ff1c4"
GRAPH_HASH = "5af8449b7667b7e46487571ec9887050165674f14f66e724107663c02ceb60c1"
TOKENIZERS = {
    "bge": (
        "BAAI/bge-m3",
        "5617a9f61b028005a4858fdac845db406aefb181",
        "21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08",
        "embedding_text",
    ),
    "qwen": (
        "Qwen/Qwen2.5-7B-Instruct",
        "a09a35458c702b33eeacc393d103063234e8bc28",
        "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
        "verbatim_text",
    ),
}
MOJIBAKE = re.compile("�|Ã¡|Ã©|á»|áº|Ä‘|â€|ï»¿")


def checked(path, digest):
    raw = path.read_bytes()
    if sha256(raw) != digest:
        raise ValueError(f"Unexpected SHA-256 for {path}")
    return raw


def verify_manifest(path, digest):
    """D7 hashed the Windows checkout. Accept Git's LF checkout of the same document."""
    raw = path.read_bytes()
    if sha256(raw) != digest and (b"\r" in raw or sha256(raw.replace(b"\n", b"\r\n")) != digest):
        raise ValueError("Changed legal manifest")


def freeze(path, raw):
    """Idempotent replay, never replace a different release."""
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        checked(path, sha256(raw))
    else:
        with path.open("xb") as output:
            output.write(raw)
        checked(path, sha256(raw))


def serialize(rows):
    return b"".join(
        (json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
        for r in rows
    )


def prepare(row):
    text = row["verbatim_text"]
    header, _, body = row["embedding_text"].partition("\n")
    if (
        not text.strip()
        or not header
        or body != text
        or sha256(text.encode()) != row["content_hash"]
    ):
        raise ValueError("Missing or inconsistent original text")
    normalized = unicodedata.normalize("NFC", row["embedding_text"])
    if MOJIBAKE.search(normalized) or any(
        c != "\n" and unicodedata.category(c).startswith("C") for c in normalized
    ):
        raise ValueError(f"Suspicious encoding in {row['chunk_id']}")
    return dict(
        row,
        corpus_version="v1",
        embedding_text=normalized,
        embedding_hash=sha256(normalized.encode()),
    )


def stats(lengths):
    lengths = sorted(lengths)
    return {
        "min": lengths[0],
        "p50": lengths[ceil(0.5 * len(lengths)) - 1],
        "p95": lengths[ceil(0.95 * len(lengths)) - 1],
        "p99": lengths[ceil(0.99 * len(lengths)) - 1],
        "max": lengths[-1],
        "over_512": sum(n > 512 for n in lengths),
        "total": sum(lengths),
    }


def measure(rows):
    from tokenizers import Tokenizer, __version__

    if __version__ != "0.21.4":
        raise ValueError("Use tokenizers==0.21.4 for v1")
    result = {}
    for key, (model, revision, digest, field) in TOKENIZERS.items():
        raw = checked(Path("outputs/day10") / key / "tokenizer.json", digest)
        tokenizer = Tokenizer.from_buffer(raw)
        tokenizer.no_truncation()
        tokenizer.no_padding()
        unknown = tokenizer.token_to_id("<unk>")
        lengths = defaultdict(list)
        for row, encoding in zip(
            rows,
            tokenizer.encode_batch([r[field] for r in rows], add_special_tokens=key == "bge"),
            strict=True,
        ):
            if not encoding.ids or unknown in encoding.ids:
                raise ValueError(f"Empty or unknown token for {row['chunk_id']}")
            lengths[row["doc_slug"]].append(len(encoding.ids))
        result[key] = dict(
            model=model,
            revision=revision,
            tokenizer_sha256=digest,
            field=field,
            add_special_tokens=key == "bge",
            unknown=0,
            overall=stats(n for ns in lengths.values() for n in ns),
            documents={slug: stats(ns) for slug, ns in lengths.items()},
        )
    return result


def check_evidence(rows, nodes):
    for row in rows:
        sets = row["required_evidence_sets"]
        if bool(sets) != (row["expected_action"] in {"answer", "calculate"}):
            raise ValueError("Missing or unexpected evidence")
        if not sets and row["evidence_cardinality"] != "none":
            raise ValueError("Wrong empty evidence cardinality")
        if sets and row["evidence_cardinality"] != (
            "single" if min(map(len, sets)) == 1 else "multi"
        ):
            raise ValueError("Wrong evidence cardinality")
        unique_sets = {frozenset(group) for group in sets}
        if len(unique_sets) != len(sets) or any(a < b for a in unique_sets for b in unique_sets):
            raise ValueError("Redundant evidence group")
        support = row["supporting_version_ids"]
        if (
            len(set(support)) != len(support)
            or (support and not sets)
            or any(group.intersection(support) for group in unique_sets)
        ):
            raise ValueError("Invalid supporting evidence")
        for group in sets:
            if not group or len(group) != len(set(group)):
                raise ValueError("Invalid evidence group")
        for vid in [v for group in sets for v in group] + row["supporting_version_ids"]:
            if vid not in nodes:
                raise ValueError("Evidence missing from corpus")
            node = nodes[vid]
            start = date.fromisoformat(node["valid_from"])
            end = date.fromisoformat(node["valid_to"]) if node["valid_to"] else None
            for field in ("applicable_date", "event_start", "event_end"):
                if field != "applicable_date" and not row.get(field):
                    continue
                when = date.fromisoformat(row[field])
                if when < start or (end and when >= end):
                    raise ValueError(f"Evidence outside validity: {vid}")


def audit_labels(graph, nodes):
    originals = [
        row for i in range(1, 7) for p in EVAL.glob(f"block_{i:02d}_*.jsonl") for row in _read(p)
    ]
    source = EVAL / "review_d9/ai_reviewed.jsonl"
    reviews = _read(source)
    summary = validate(originals, reviews, graph)
    check_evidence(reviews, nodes)
    # Apply private adjudications only to the exact reviewed snapshot, preserving its audit log.
    folder = EVAL / "review_d10"
    changes = json.loads((folder / "temporal_review.json").read_bytes())
    checked(source, changes["source_sha256"])
    by_id = {r["sample_id"]: r for r in reviews}
    for key, change in changes["changes"].items():
        row = by_id[key]
        if (
            row["temporal_regime"] != change["from"]
            or not change["reason"]
            or change["to"] not in {"transitional", "missing_date"}
        ):
            raise ValueError("Invalid temporal review")
        row["temporal_regime"] = change["to"]
        if change["to"] == "missing_date":
            if row["expected_action"] != "clarify" or row["event_date"] or row["event_start"]:
                raise ValueError("Expected clarification without event date")
            row["applicable_date"] = None
        row["temporal_review"] = change
    check_evidence(reviews, nodes)
    freeze(folder / "labels_v1.jsonl", serialize(reviews))
    summary["temporal_regime"] = Counter(r["temporal_regime"] for r in reviews)
    return summary


def build():
    info = json.loads((CHUNKS / "report.json").read_bytes())
    if info["chunks_sha256"] != CHUNKS_HASH:
        raise ValueError("Wrong D7 release")
    verify_manifest(settings.paths.manifest_file, info["manifest_sha256"])
    checked(ROOT / "day5" / info["parsed_run"] / "report.json", info["input_sha256"])
    graph_path = ROOT / "backlog/reference_graph.json"
    checked(graph_path, GRAPH_HASH)
    graph = ReferenceGraph.load(graph_path)
    docs = {d.doc_slug: d for d in load_legal_manifest().get_required_documents()}
    chunks = checked(CHUNKS / "chunks.jsonl", CHUNKS_HASH)
    raw = serialize(prepare(json.loads(line)) for line in chunks.splitlines())
    rows = [json.loads(line) for line in raw.splitlines()]
    nodes = assemble(rows, docs).nodes
    if (
        nodes != graph.nodes
        or len(nodes) != info["totals"]["provisions"]
        or len(rows) != info["totals"]["chunks"]
    ):
        raise ValueError("Inconsistent corpus, report or graph")
    report = dict(
        corpus_version="v1",
        sha256=sha256(raw),
        bytes=len(raw),
        chunks_sha256=CHUNKS_HASH,
        graph_sha256=GRAPH_HASH,
        manifest_sha256=info["manifest_sha256"],
        totals=info["totals"],
        documents=Counter(r["doc_slug"] for r in rows),
        scope=Counter(r["temporal_scope"] for r in rows),
        nfc_changes=Counter(
            r["doc_slug"] for r in rows if not unicodedata.is_normalized("NFC", r["verbatim_text"])
        ),
        distinct_content=len({r["content_hash"] for r in rows}),
        encoding_flags=0,
        tokens=measure(rows),
        labels=audit_labels(graph, nodes),
    )
    freeze(CORPUS, raw)
    freeze(CHECKSUM, f"{sha256(raw)}  {CORPUS.name}\n".encode())
    freeze(
        REPORT, (json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    )
    return report


if __name__ == "__main__":
    result = build()
    print(result["sha256"], result["bytes"], result["nfc_changes"], result["labels"])
    for key, model in result["tokens"].items():
        print(key, model["overall"])
