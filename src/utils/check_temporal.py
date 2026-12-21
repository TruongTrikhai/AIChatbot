"""D14 temporal annotation, source dates and candidate-pool audit. Output counts only."""

from collections import Counter
from datetime import date
import json
import re

from src.ingestion.corpus import CORPUS, GRAPH_HASH, checked, check_evidence
from src.ingestion.manifest import load_legal_manifest
from src.ingestion.reference_graph import ReferenceGraph
from src.utils.check_adversarial import POOLS, check_label, check_pools
from src.utils.check_ai_review import validate
from src.utils.check_holdout import (
    CONFIG,
    EVAL,
    _read,
    blind_only,
    deficits,
    evidence,
    validate_groups,
)


def check_date(row, manifest, nodes, graph):
    regime = row["temporal_regime"]
    if regime not in {"transitional", "upcoming_not_effective"}:
        check_label(row, manifest, nodes)
        return
    if (
        row["expected_action"] != "answer"
        or row["split"] != "unassigned"
        or row["required_missing_facts"]
        or not row["notes"].strip()
        or any(
            row[k]
            for k in (
                "event_start",
                "event_end",
                "expected_calculation",
                "abstain_reason_code",
                "escalate_reason",
                "out_of_scope_domain",
            )
        )
        or row["applicable_date"] != (row["event_date"] or row["query_date"])
    ):
        raise ValueError("Inconsistent temporal fields")
    multi = row["topic"] == "multi_topic"
    if (
        row["is_multi_topic"] != multi
        or bool(row["secondary_topics"]) != multi
        or (multi and len(set(row["secondary_topics"])) < 2)
    ):
        raise ValueError("Invalid topic combination")
    topic = row["secondary_topics"][0] if multi else row["topic"]
    when = date.fromisoformat(row["applicable_date"])
    docs = {nodes[vid]["doc_number"] for vid in evidence(row)}
    active = {d.doc_number for d in manifest.get_effective_documents(when, topic)}
    if not docs or not docs <= active or not manifest.check_topic_coverage(topic, when)[0]:
        raise ValueError("Wrong legal scope")
    if regime == "upcoming_not_effective":
        named = set(re.findall(r"\b\d+/\d{4}\b", row["query_text"]))
        if not any(
            d.role == "upcoming"
            and d.doc_number.rsplit("/", 1)[0] in named
            and topic in d.topics
            and d.issued_date <= when < d.valid_from
            and d.supersedes in docs
            and d.doc_number not in docs
            for d in manifest.documents
        ):
            raise ValueError("Missing future distractor or active predecessor")
    else:
        # The wage decree puts its saving provisions under the commencement article.
        exceptions = {"293-2025-ND-CP_D5_K4", "293-2025-ND-CP_D5_K5"}
        for group in row["required_evidence_sets"]:
            if not any(
                graph.nodes[v]["transition"] or nodes[v]["provision_id"] in exceptions
                for v in group
            ):
                raise ValueError("Missing transition basis")


def gaps(rows, floor, copies=1):
    missing = {}
    for axis, minimum in floor.items():
        count = Counter(r[axis] for r in rows)
        gap = Counter({k: copies * v for k, v in minimum.items()}) - count
        if gap:
            missing[axis] = dict(gap)
    return missing


def audit():
    folder = EVAL / "review_d14"
    config = json.loads(CONFIG.read_bytes())
    previous = _read(EVAL / "review_d13/labels_v1.jsonl")
    drafts = _read(EVAL / "block_10_temporal_v2.jsonl")
    reviewed = _read(folder / "block_10_ai_reviewed.jsonl")
    rows = _read(folder / "labels_v1.jsonl")
    if len(previous) != 235 or rows != previous + reviewed or len(rows) != 265:
        raise ValueError("Unexpected snapshot")
    graph_path = CORPUS.parent / "backlog/reference_graph.json"
    checked(graph_path, GRAPH_HASH)
    graph = ReferenceGraph.load(graph_path)
    summary = validate(drafts, reviewed, graph)
    chunks = [json.loads(line) for line in checked(CORPUS, config["corpus_sha256"]).splitlines()]
    nodes = {r["version_id"]: r for r in chunks}
    check_evidence(rows, nodes)
    manifest = load_legal_manifest()
    for r in reviewed:
        check_date(r, manifest, nodes, graph)
    reserved = blind_only(rows, set(config["heldout_provisions"]))
    validate_groups(rows, _read(EVAL / "pilot_d3/self_reviewed.jsonl"), reserved)
    old = json.loads((EVAL / "review_d13/candidates.json").read_bytes())
    new = json.loads((folder / "candidates.json").read_bytes())
    check_pools(previous[:205], previous[205:], old, reserved)
    check_pools(previous, reviewed, new, reserved)
    sizes = {}
    for pool in POOLS:
        ids = set(old[pool] + new[pool])
        members = [r for r in rows if r["sample_id"] in ids]
        sizes[pool] = len(members)
        if sizes[pool] != config["split_sizes"][pool] or gaps(
            members, config["minimum_per_split"]["adversarial"]
        ):
            raise ValueError("Insufficient candidate coverage")
    return dict(
        samples=len(rows),
        scenarios=len({r["scenario_group_id"] for r in rows}),
        blind_only=len(reserved),
        review=summary,
        candidate_sizes=sizes,
        regimes=dict(Counter(r["temporal_regime"] for r in reviewed)),
        aggregate_shortfall=deficits(rows, config),
        standard_shortfall=gaps(previous[:205], config["minimum_per_split"]["standard"], 2),
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
