"""D15 private label checks and a disposable feasibility check, without freezing a split."""

from collections import Counter, defaultdict
import json
import random

from src.ingestion.corpus import CORPUS, GRAPH_HASH, checked, check_evidence
from src.ingestion.manifest import load_legal_manifest
from src.ingestion.review_references import fingerprint
from src.ingestion.reference_graph import ReferenceGraph
from src.utils.check_adversarial import POOLS, check_pools
from src.utils.check_ai_review import validate
from src.utils.check_holdout import CONFIG, EVAL, _read, blind_only, validate_groups
from src.utils.check_temporal import check_date, gaps


def components(rows):
    """Close over both grouping keys, including chains through either field."""
    links = defaultdict(list)
    for i, row in enumerate(rows):
        for field in ("scenario_group_id", "paraphrase_family_id"):
            links[field, row[field]].append(i)
    unseen = set(range(len(rows)))
    groups = []
    while unseen:
        todo = [unseen.pop()]
        group = []
        while todo:
            row = rows[todo.pop()]
            group.append(row)
            for field in ("scenario_group_id", "paraphrase_family_id"):
                for j in links[field, row[field]]:
                    if j in unseen:
                        unseen.remove(j)
                        todo.append(j)
        groups.append(group)
    return groups


def feasible(rows, reserved, config, attempts=5000):
    """Find one allocation meeting all floors. Discard its membership immediately."""
    sizes = config["split_sizes"]
    rules = config["minimum_per_split"]["standard"]
    if len(rows) != sizes["dev"] + sizes["blind_test"] or gaps(rows, rules, 2):
        return False
    fixed, free = [], []
    for group in components(rows):
        if any(r["sample_id"] in reserved for r in group):
            fixed.extend(group)
        else:
            free.append(group)
    if len(fixed) > sizes["blind_test"]:
        return False
    rng = random.Random(15)
    for _ in range(attempts):
        rng.shuffle(free)
        dev, blind = [], list(fixed)
        for group in free:
            if len(dev) + len(group) <= sizes["dev"]:
                dev.extend(group)
            else:
                blind.extend(group)
        if len(dev) == sizes["dev"] and not gaps(dev, rules) and not gaps(blind, rules):
            return True
    return False


def audit():
    folder = EVAL / "review_d15"
    cfg = json.loads(CONFIG.read_bytes())
    prior = _read(EVAL / "review_d14/labels_v1.jsonl")
    drafts = _read(EVAL / "block_11_balance.jsonl")
    reviewed = _read(folder / "block_11_ai_reviewed.jsonl")
    rows = _read(folder / "labels_v1.jsonl")
    if len(prior) != 265 or len(reviewed) != 35 or rows != prior + reviewed:
        raise ValueError("Unexpected D15 snapshot")
    graph_path = CORPUS.parent / "backlog/reference_graph.json"
    checked(graph_path, GRAPH_HASH)
    graph = ReferenceGraph.load(graph_path)
    summary = validate(drafts, reviewed, graph)
    checks = _read(folder / "block_10_recheck.jsonl")
    for source, check in zip(prior[235:], checks, strict=True):
        if (
            check["sample_id"] != source["sample_id"]
            or check["sha256"] != fingerprint(source)
            or check["human_approved"] is not False
            or not check["notes"].strip()
            or not check["recheck"]["reason"].strip()
            or check["recheck"]["status"] not in {"CHECK", "OK"}
        ):
            raise ValueError("Missing or mismatched D14 recheck")
    chunks = [json.loads(line) for line in checked(CORPUS, cfg["corpus_sha256"]).splitlines()]
    nodes = {r["version_id"]: r for r in chunks}
    check_evidence(rows, nodes)
    manifest = load_legal_manifest()
    for r in prior[235:] + reviewed:
        check_date(r, manifest, nodes, graph)
    reserved = blind_only(rows, set(cfg["heldout_provisions"]))
    validate_groups(rows, _read(EVAL / "pilot_d3/self_reviewed.jsonl"), reserved)
    assignments = {}
    for day, start in ((13, 205), (14, 235)):
        pools = json.loads((EVAL / f"review_d{day}/candidates.json").read_bytes())
        assignments.update(check_pools(rows[:start], rows[start : start + 30], pools, reserved))
    for group in components(rows):
        if len({assignments.get(r["sample_id"], "standard") for r in group}) != 1:
            raise ValueError("Scenario or paraphrase crosses candidate pools")
    for pool in POOLS:
        members = [r for r in rows if assignments.get(r["sample_id"]) == pool]
        if len(members) != cfg["split_sizes"][pool] or gaps(
            members, cfg["minimum_per_split"]["adversarial"]
        ):
            raise ValueError("Adversarial floor not met")
    standard = [r for r in rows if r["sample_id"] not in assignments]
    if not feasible(standard, reserved, cfg):
        raise ValueError("Could not demonstrate feasible standard allocation")
    return dict(
        samples=len(rows),
        standard=len(standard),
        adversarial=len(assignments),
        scenarios=len({r["scenario_group_id"] for r in rows}),
        blind_only=len(reserved),
        review=summary,
        d14_rechecked=len(checks),
        standard_feasible=True,
        standard_shortfall=gaps(standard, cfg["minimum_per_split"]["standard"], 2),
        actions=dict(Counter(r["expected_action"] for r in rows)),
        new_regimes=dict(Counter(r["temporal_regime"] for r in reviewed)),
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
