"""D11 provision exclusions, blind-only group constraints and pre-split coverage audit."""

from collections import Counter
from datetime import date
import json
from pathlib import Path

from src.ingestion.corpus import CORPUS, GRAPH_HASH, checked, check_evidence
from src.ingestion.manifest import load_legal_manifest
from src.ingestion.reference_graph import ReferenceGraph
from src.utils.check_ai_review import validate
from src.utils.check_contract_block import _identity, _read

CONFIG = Path("configs/heldout_provisions.json")
EVAL = Path("data/eval")
CORE = (
    "contract_probation",
    "wage_overtime",
    "leave",
    "termination",
    "social_insurance",
    "unemployment_insurance",
)
AXES = {"topic", "difficulty", "evidence_cardinality", "temporal_regime", "expected_action"}


def evidence(row):
    return {v for group in row["required_evidence_sets"] for v in group} | set(
        row.get("supporting_version_ids", [])
    )


def is_heldout(identifier, roots):
    """Match provision, version and chunk IDs on component boundaries, across versions."""
    return any(identifier == root or identifier.startswith(root + "_") for root in roots)


def training_pool(chunks, roots):
    """Filter source chunks for both training pipelines. Never apply to retrieval."""
    return [c for c in chunks if not is_heldout(c["provision_id"], roots)]


def blind_only(rows, roots):
    """Include every alternative and auxiliary source, then close over both family keys."""
    selected = {r["sample_id"] for r in rows if any(is_heldout(v, roots) for v in evidence(r))}
    while True:
        before = len(selected)
        for field in ("scenario_group_id", "paraphrase_family_id"):
            groups = {r[field] for r in rows if r["sample_id"] in selected}
            selected.update(r["sample_id"] for r in rows if r[field] in groups)
        if len(selected) == before:
            return selected


def validate_groups(rows, pilot, reserved):
    seen = set()
    ids = set()
    for r in [*pilot, *rows]:
        question = _identity(r["query_text"])
        if not question or question in seen or not r["sample_id"] or r["sample_id"] in ids:
            raise ValueError("Duplicate or empty question/ID")
        seen.add(question)
        ids.add(r["sample_id"])
    for field in ("scenario_group_id", "paraphrase_family_id"):
        excluded = {p[field] for p in pilot}
        assigned = {}
        for r in rows:
            key = r[field]
            if not key or key in excluded or r["pilot_only"] is not False:
                raise ValueError("Missing group or pilot leakage")
            split = r["split"]
            if split == "unassigned":
                continue
            if assigned.setdefault(key, split) != split:
                raise ValueError("Family crosses splits")
            if r["sample_id"] in reserved and split != "blind_test":
                raise ValueError("Held-out evidence outside blind test")


def quotas(config):
    if set(config["split_sizes"]) != {
        "dev",
        "blind_test",
        "dev_adversarial",
        "release_adversarial",
    }:
        raise ValueError("Missing split")
    for name, size in config["split_sizes"].items():
        group = "adversarial" if name.endswith("_adversarial") else "standard"
        rules = config["minimum_per_split"][group]
        if set(rules) != AXES or any(
            not floor
            or sum(floor.values()) > size
            or any(type(n) is not int or n <= 0 for n in floor.values())
            for floor in rules.values()
        ):
            raise ValueError("Missing or infeasible minimum")
        yield name, rules


def deficits(rows, config):
    """Necessary aggregate floors only. D17 verifies the actual allocation by split."""
    result = {}
    rules = list(quotas(config))
    for axis in sorted(AXES):
        required = Counter()
        for _, rule in rules:
            required.update(rule[axis])
        result[axis] = dict(required - Counter(r[axis] for r in rows))
    return result


def audit():
    config = json.loads(CONFIG.read_bytes())
    chunks = [json.loads(line) for line in checked(CORPUS, config["corpus_sha256"]).splitlines()]
    nodes = {c["version_id"]: c for c in chunks}
    roots = set(config["heldout_provisions"])
    articles = {c["provision_id"] for c in chunks if c["kind"] == "article"}
    if not roots or len(roots) != len(config["heldout_provisions"]) or not roots <= articles:
        raise ValueError("Invalid held-out article inventory")
    pilot = _read(EVAL / "pilot_d3/self_reviewed.jsonl")
    if any(is_heldout(v, roots) for p in pilot for v in evidence(p)):
        raise ValueError("Pilot provisions in holdout")
    original = _read(EVAL / "review_d10/labels_v1.jsonl")
    drafts = _read(EVAL / "block_07_multi_evidence.jsonl")
    reviewed = _read(EVAL / "review_d11/block_07_ai_reviewed.jsonl")
    graph_path = Path("data/processed/backlog/reference_graph.json")
    checked(graph_path, GRAPH_HASH)
    graph = ReferenceGraph.load(graph_path)
    summary = validate(drafts, reviewed, graph)
    rows = _read(EVAL / "review_d11/labels_v1.jsonl")
    if rows != original + reviewed or len(rows) != 180 or len(reviewed) != 25:
        raise ValueError("Unexpected snapshot or coverage")
    check_evidence(rows, nodes)
    manifest = load_legal_manifest()
    for r in reviewed:
        when = date.fromisoformat(r["applicable_date"])
        documents = {d.doc_number for d in manifest.get_effective_documents(when, r["topic"])}
        current = manifest.get_effective_documents(date.fromisoformat(r["query_date"]), r["topic"])
        active = {d.doc_number for d in current}
        historical = any(nodes[v]["doc_number"] not in active for v in evidence(r))
        if (
            r["topic"] not in CORE
            or r["temporal_regime"] != ("historical" if historical else "current")
            or r["event_start"]
            or r["event_end"]
            or r["required_missing_facts"]
            or any(
                r[k] is not None
                for k in (
                    "abstain_reason_code",
                    "out_of_scope_domain",
                    "escalate_reason",
                    "expected_calculation",
                )
            )
            or not manifest.check_topic_coverage(r["topic"], when)[0]
            or r["evidence_cardinality"] != "multi"
            or r["expected_action"] != "answer"
            or r["difficulty"] not in {"medium", "hard"}
            or r["split"] != "unassigned"
            or r["applicable_date"] != (r["event_date"] or r["query_date"])
            or any(nodes[v]["doc_number"] not in documents for v in evidence(r))
        ):
            raise ValueError("Invalid D11 multi-evidence sample")
    reserved = blind_only(rows, roots)
    validate_groups(rows, pilot, reserved)
    pure = Counter(
        r["topic"] for r in rows if evidence(r) and all(is_heldout(v, roots) for v in evidence(r))
    )
    if len(reserved) > config["split_sizes"]["blind_test"] or any(
        pure[t] < config["blind_minimum_per_core_topic"] for t in CORE
    ):
        raise ValueError("Infeasible blind reserve")
    return dict(
        samples=len(rows),
        scenarios=len({r["scenario_group_id"] for r in rows}),
        evidence=len(set().union(*(evidence(r) for r in rows))),
        block=summary,
        articles=len(roots),
        chunks_excluded=len(chunks) - len(training_pool(chunks, roots)),
        versions_excluded=sum(is_heldout(v, roots) for v in nodes),
        blind_only=len(reserved),
        fully_heldout=dict(pure),
        counts={k: dict(Counter(r[k] for r in rows)) for k in sorted(AXES)},
        aggregate_shortfall=deficits(rows, config),
    )


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
