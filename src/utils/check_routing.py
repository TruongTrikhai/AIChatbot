"""Audit the private D12 snapshot. Return only non-identifying counts."""

from collections import Counter
from copy import deepcopy
import json

from src.ingestion.corpus import CORPUS, checked, check_evidence
from src.ingestion.reference_graph import ReferenceGraph
from src.utils.check_ai_review import validate
from src.utils.check_holdout import CONFIG, CORE, EVAL, _read, blind_only, deficits, validate_groups


def check_route(row):
    if (
        row["evidence_cardinality"] != "none"
        or row["required_evidence_sets"]
        or row["supporting_version_ids"]
        or row["expected_calculation"] is not None
        or row["abstain_reason_code"]
        or row["escalate_reason"]
        or row["event_date"]
        or row["event_start"]
        or row["event_end"]
        or row["split"] != "unassigned"
        or row["is_multi_topic"]
        or row["secondary_topics"]
    ):
        raise ValueError("Conflicting routing fields")
    facts = row["required_missing_facts"]
    if row["expected_action"] == "clarify":
        if (
            row["topic"] not in CORE
            or row["out_of_scope_domain"]
            or not isinstance(facts, list)
            or not facts
            or not all(isinstance(x, str) and x.strip() for x in facts)
            or len(set(facts)) != len(facts)
            or "?" not in row["reference_answer"]
        ):
            raise ValueError("Missing clarification")
        missing = "event_date" in facts
        if row["temporal_regime"] != ("missing_date" if missing else "current") or row[
            "applicable_date"
        ] != (None if missing else row["query_date"]):
            raise ValueError("Wrong clarification date")
    elif row["expected_action"] == "out_of_scope":
        if (
            row["topic"] != "out_of_scope"
            or not (row["out_of_scope_domain"] or "").strip()
            or facts != []
            or row["temporal_regime"] != "not_applicable"
            or row["applicable_date"] is not None
        ):
            raise ValueError("Invalid out-of-scope route")
    else:
        raise ValueError("Unexpected routing action")


def audit():
    folder = EVAL / "review_d12"
    drafts = _read(EVAL / "block_08_clarify_scope.jsonl")
    reviewed = _read(folder / "block_08_ai_reviewed.jsonl")
    graph = ReferenceGraph.load(CORPUS.parent / "backlog/reference_graph.json")
    review = validate(drafts, reviewed, graph)
    previous = _read(EVAL / "review_d11/labels_v1.jsonl")
    current = _read(folder / "labels_v1.jsonl")
    if (
        len(previous) != 180
        or len(reviewed) != 25
        or current[:180] != previous
        or len(current) != 205
    ):
        raise ValueError("Invalid snapshot")
    for before, after in zip(reviewed, current[180:], strict=True):
        expected = deepcopy(before)
        if "fact_review" in after:
            log = after["fact_review"]
            if (
                log["previous"] != before["required_missing_facts"]
                or not log["reason"]
                or not log["reviewer"]
                or after["expected_action"] != "clarify"
            ):
                raise ValueError("Unexplained fact correction")
            expected.update(fact_review=log, required_missing_facts=after["required_missing_facts"])
        if expected != after:
            raise ValueError("Untracked review change")
        check_route(after)
    config = json.loads(CONFIG.read_bytes())
    nodes = {
        r["version_id"]: r
        for r in map(json.loads, checked(CORPUS, config["corpus_sha256"]).splitlines())
    }
    check_evidence(current, nodes)
    reserved = blind_only(current, set(config["heldout_provisions"]))
    validate_groups(current, _read(EVAL / "pilot_d3/self_reviewed.jsonl"), reserved)
    return dict(
        samples=len(current),
        review=review,
        scenarios=len({r["scenario_group_id"] for r in current}),
        actions=Counter(r["expected_action"] for r in reviewed),
        blind_only=len(reserved),
        shortfall=deficits(current, config),
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
