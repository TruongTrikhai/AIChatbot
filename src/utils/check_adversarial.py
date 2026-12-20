"""D13 candidate pools. Only aggregate results leave the private evaluation directory."""

from collections import Counter
from datetime import date
import json

from src.ingestion.corpus import CORPUS, GRAPH_HASH, checked, check_evidence
from src.ingestion.manifest import load_legal_manifest
from src.ingestion.reference_graph import ReferenceGraph
from src.utils.check_ai_review import validate
from src.utils.check_holdout import (
    CONFIG,
    CORE,
    EVAL,
    _read,
    blind_only,
    deficits,
    evidence,
    validate_groups,
)
from src.utils.check_routing import check_route

POOLS = ("dev_adversarial", "release_adversarial")


def check_pools(previous, block, pools, reserved):
    if set(pools) != set(POOLS) or any(len(pools[key]) != 15 for key in POOLS):
        raise ValueError("Expected two candidate pools of 15")
    assignment = {sid: name for name, ids in pools.items() for sid in ids}
    if (
        len(block) != 30
        or len(assignment) != 30
        or set(assignment) != {r["sample_id"] for r in block}
        or reserved.intersection(assignment)
    ):
        raise ValueError("Overlapping, unknown or blind-only candidates")
    for field in ("scenario_group_id", "paraphrase_family_id"):
        seen = {r[field]: "previous" for r in previous}
        for r in block:
            pool = assignment[r["sample_id"]]
            if not r[field] or seen.setdefault(r[field], pool) != pool:
                raise ValueError("Candidate family leakage")
    return assignment


def check_label(row, manifest, nodes):
    action = row["expected_action"]
    if row["split"] != "unassigned" or row["expected_calculation"] is not None:
        raise ValueError("Unexpected allocation or calculation")
    if action in {"clarify", "out_of_scope"}:
        check_route(row)
        return
    if (
        action not in {"answer", "abstain", "escalate"}
        or row["required_missing_facts"]
        or row["out_of_scope_domain"]
        or bool(row["abstain_reason_code"]) != (action == "abstain")
        or bool(row["escalate_reason"]) != (action == "escalate")
        or row["event_start"]
        or row["event_end"]
    ):
        raise ValueError("Invalid action fields")
    topic = row["topic"]
    multi = topic == "multi_topic"
    secondary = row["secondary_topics"]
    if multi != row["is_multi_topic"] or multi != bool(secondary):
        raise ValueError("Inconsistent topic fields")
    if multi:
        if action != "answer" or len(set(secondary)) < 2:
            raise ValueError("Incomplete mixed question")
        topic = secondary[0]
    if topic not in CORE:
        raise ValueError("Unknown topic")
    if action == "escalate":
        if (
            row["temporal_regime"] != "not_applicable"
            or row["applicable_date"]
            or row["event_date"]
        ):
            raise ValueError("Unexpected adjudication date")
        return
    when = date.fromisoformat(row["applicable_date"])
    now = date.fromisoformat(row["query_date"])
    if row["applicable_date"] != (row["event_date"] or row["query_date"]):
        raise ValueError("Wrong event date")
    covered = manifest.check_topic_coverage(topic, when)[0]
    if action == "abstain":
        reason = "insufficient_evidence" if covered else "out_of_temporal_coverage"
        regime = "current" if covered else "out_of_coverage"
        if row["abstain_reason_code"] != reason or row["temporal_regime"] != regime:
            raise ValueError("Wrong abstention")
        return
    docs = {nodes[v]["doc_number"] for v in evidence(row)}
    current = {d.doc_number for d in manifest.get_effective_documents(now, topic)}
    active = {d.doc_number for d in manifest.get_effective_documents(when, topic)}
    if not covered or not docs or not docs <= active:
        raise ValueError("Invalid evidence scope")
    if row["temporal_regime"] != ("historical" if docs - current else "current"):
        raise ValueError("Wrong temporal regime")


def audit():
    config = json.loads(CONFIG.read_bytes())
    folder = EVAL / "review_d13"
    previous = _read(EVAL / "review_d12/labels_v1.jsonl")
    drafts = _read(EVAL / "block_09_adversarial.jsonl")
    reviewed = _read(folder / "block_09_ai_reviewed.jsonl")
    rows = _read(folder / "labels_v1.jsonl")
    pools = json.loads((folder / "candidates.json").read_bytes())
    if len(previous) != 205 or rows != previous + reviewed:
        raise ValueError("Unexpected D13 snapshot")
    graph_path = CORPUS.parent / "backlog/reference_graph.json"
    checked(graph_path, GRAPH_HASH)
    summary = validate(drafts, reviewed, ReferenceGraph.load(graph_path))
    chunks = [json.loads(line) for line in checked(CORPUS, config["corpus_sha256"]).splitlines()]
    nodes = {r["version_id"]: r for r in chunks}
    check_evidence(rows, nodes)
    reserved = blind_only(rows, set(config["heldout_provisions"]))
    validate_groups(rows, _read(EVAL / "pilot_d3/self_reviewed.jsonl"), reserved)
    assignment = check_pools(previous, reviewed, pools, reserved)
    manifest = load_legal_manifest()
    for r in reviewed:
        check_label(r, manifest, nodes)
    missing = {}
    for name in POOLS:
        members = [r for r in reviewed if assignment[r["sample_id"]] == name]
        missing[name] = {}
        for axis, floor in config["minimum_per_split"]["adversarial"].items():
            counts = Counter(r[axis] for r in members)
            gap = Counter(floor) - counts
            if sum(gap.values()) > config["split_sizes"][name] - len(members):
                raise ValueError("Infeasible quota")
            missing[name][axis] = dict(gap)
    return dict(
        samples=len(rows),
        scenarios=len({r["scenario_group_id"] for r in rows}),
        blind_only=len(reserved),
        review=summary,
        remaining_by_pool=missing,
        actions=dict(Counter(r["expected_action"] for r in reviewed)),
        aggregate_shortfall=deficits(rows, config),
    )


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
