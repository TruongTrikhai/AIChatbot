"""D17 grouped allocation and independent checks. Does not create a D18 freeze."""

from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import random

import numpy as np

from src.ingestion.corpus import CORPUS, GRAPH_HASH, check_evidence, checked
from src.ingestion.reference_graph import ReferenceGraph
from src.utils.check_adversarial import POOLS, check_pools
from src.utils.check_ai_review import validate
from src.utils.check_balance import components
from src.utils.check_contract_block import _check_severance
from src.utils.check_holdout import (
    AXES,
    CONFIG,
    CORE,
    EVAL,
    _read,
    blind_only,
    evidence,
    is_heldout,
    quotas,
    validate_groups,
)
from src.utils.check_routing import check_route
from src.utils.check_temporal import gaps
from src.utils.split_audit import FOLDER, digest, inputs, screen

SEED = 20261217
FIELDS = ("scenario_group_id", "paraphrase_family_id")
DEST = EVAL / "splits_d17"


def merge_links(rows, links):
    """Only union existing labels, including all siblings of both endpoints."""
    by_id = {x["sample_id"]: dict(x) for x in rows}
    if len(by_id) != len(rows):
        raise ValueError("Duplicate sample ID")
    for item in links:
        field, ids = item["field"], item["ids"]
        if (
            field not in FIELDS
            or len(set(ids)) < 2
            or not set(ids) <= by_id.keys()
            or not item["reason"].strip()
        ):
            raise ValueError("Invalid reviewed link")
        names = {by_id[k][field] for k in ids}
        for row in by_id.values():
            if row[field] in names:
                row[field] = min(names)
    return list(by_id.values())


def check_reviews(original, final, external, before, after, decisions):
    """Require an explicit review of every flagged pair in both screening rounds."""
    records = {tuple(x["ids"]): x for x in decisions}
    if len(records) != len(decisions):
        raise ValueError("Duplicate pair review")
    seen = set()
    omitted = {x["sample_id"] for x in original} - {x["sample_id"] for x in final}
    kept = {r["sample_id"]: r for r in final}
    for rows, flags in ((original, before), (final, after)):
        data = rows + external
        for pair in flags:
            ids = tuple(data[pair[k]]["sample_id"] for k in ("i", "j"))
            seen.add(ids)
            review = records.get(ids)
            if not review or not review["reason"].strip() or not review["reviewer"].strip():
                raise ValueError("Missing pair review")
            decision = review["decision"]
            if omitted.intersection(ids):
                if decision != "quarantine":
                    raise ValueError("Missing quarantine disposition")
                continue
            if "exact" in pair["signals"]:
                raise ValueError("Exact collision with another sample, pilot or public example")
            if decision == "together":
                if not all(k in kept for k in ids) or len({kept[k][FIELDS[0]] for k in ids}) != 1:
                    raise ValueError("Unmerged scenario or pilot overlap")
            elif decision != "distinct":
                raise ValueError("Unresolved pair")
    if seen != records.keys():
        raise ValueError("Stale pair review")
    return dict(Counter(x["decision"] for x in decisions))


def allocate(rows, reserved, assigned, cfg, seed=SEED, attempts=12000):
    """Honor fixed adversarial pools. Minimize imbalance subject to all declared floors."""
    sizes = cfg["split_sizes"]
    rules = cfg["minimum_per_split"]["standard"]
    rows = sorted(rows, key=lambda x: x["sample_id"])
    ids = {r["sample_id"] for r in rows}
    if (
        len(ids) != len(rows)
        or not (set(assigned) | reserved) <= ids
        or reserved.intersection(assigned)
        or not set(assigned.values()) <= set(POOLS)
    ):
        raise ValueError("Invalid fixed membership")
    groups = []
    fixed = []
    for block in components(rows):
        names = {assigned.get(r["sample_id"]) for r in block}
        if len(names) != 1:
            raise ValueError("Group crosses candidate pools")
        if None in names:
            if any(x["sample_id"] in reserved for x in block):
                fixed.extend(block)
            else:
                groups.append(block)
    standard = [r for r in rows if r["sample_id"] not in assigned]
    if (
        len(standard) != sizes["dev"] + sizes["blind_test"]
        or len(fixed) > sizes["blind_test"]
        or gaps(standard, rules, 2)
    ):
        raise ValueError("Insufficient standard capacity or strata")

    keys = sorted({(axis, r[axis]) for axis in rules for r in standard})

    def counts(block):
        hist = Counter((axis, r[axis]) for r in block for axis in rules)
        return np.array([hist[k] for k in keys], dtype=int)

    totals = counts(standard)
    floors = np.array([rules[axis].get(k, 0) for axis, k in keys])
    matrix = np.array([counts(group) for group in groups])
    rng = random.Random(seed)
    indices = list(range(len(groups)))
    best, chosen = float("inf"), None
    for _ in range(attempts):
        rng.shuffle(indices)
        left = sizes["dev"]
        picked = []
        for idx in indices:
            if len(groups[idx]) <= left:
                picked.append(idx)
                left -= len(groups[idx])
            if left == 0:
                break
        if left:
            continue
        dev = matrix[picked].sum(axis=0)
        if (dev < floors).any() or (totals - dev < floors).any():
            continue
        cost = float(np.sum((2 * dev - totals) ** 2 / totals))
        if cost < best:
            best, chosen = cost, picked
    if chosen is None:
        raise ValueError("No feasible grouped allocation found within search budget")
    development = {r["sample_id"] for i in chosen for r in groups[i]}
    return [
        dict(
            r,
            split=assigned.get(
                r["sample_id"], "dev" if r["sample_id"] in development else "blind_test"
            ),
        )
        for r in rows
    ]


def verify(rows, pilot, cfg, assigned):
    roots = set(cfg["heldout_provisions"])
    reserved = blind_only(rows, roots)
    validate_groups(rows, pilot, reserved)
    sizes = cfg["split_sizes"]
    if Counter(r["split"] for r in rows) != Counter(sizes):
        raise ValueError("Unexpected split size")
    if {r["sample_id"]: r["split"] for r in rows if r["split"] in POOLS} != assigned:
        raise ValueError("Adversarial membership drift")
    pure = Counter(
        r["topic"]
        for r in rows
        if r["split"] == "blind_test"
        and evidence(r)
        and all(is_heldout(v, roots) for v in evidence(r))
    )
    if any(pure[t] < cfg["blind_minimum_per_core_topic"] for t in CORE):
        raise ValueError("Insufficient fully held-out topic coverage")
    report = {}
    for name, floor in quotas(cfg):
        members = [x for x in rows if x["split"] == name]
        if gaps(members, floor):
            raise ValueError("Minimum per split violated")
        report[name] = {axis: dict(Counter(x[axis] for x in members)) for axis in sorted(AXES)}
    return dict(
        distributions=report,
        blind_only=len(reserved),
        fully_heldout=dict(pure),
        scenarios=len({x[FIELDS[0]] for x in rows}),
        families=len({x[FIELDS[1]] for x in rows}),
        components=len(components(rows)),
        human_approved=sum(x["human_approved"] for x in rows),
    )


def distribution(scores):
    return dict(
        n=len(scores),
        **{
            k: round(float(x), 6)
            for k, x in zip(
                ("p50", "p95", "p99", "max"), np.percentile(scores, [50, 95, 99, 100]), strict=True
            )
        },
    )


def similarities(scores, rows, allocated, pilot_size):
    n = len(rows)
    split = {r["sample_id"]: r["split"] for r in allocated}
    names = np.array([split[r["sample_id"]] for r in rows])
    i, j = np.triu_indices(n, 1)
    cross = names[i] != names[j]
    report = dict(
        all=distribution(scores[i, j]),
        cross=distribution(scores[i[cross], j[cross]]),
        pilot=distribution(scores[:n, n : n + pilot_size].ravel()),
        public=distribution(scores[:n, n + pilot_size :].ravel()),
    )
    for left, right in (("dev", "blind_test"), POOLS):
        report[left + "_vs_" + right] = distribution(
            scores[np.ix_(names == left, names == right)].ravel()
        )
    return report


def check_calculations(rows):
    """Check the declared fixture arithmetic, not a general calculator."""
    for row in rows:
        calc = row["expected_calculation"]
        if (calc is not None) != (row["expected_action"] == "calculate"):
            raise ValueError("Inconsistent calculation label")
        if calc is None:
            continue
        groups = row["required_evidence_sets"]
        values = calc["inputs"]
        rule = calc["rule_id"]
        if rule == "eligible_severance_net_months":
            _check_severance(calc, groups)
            continue
        if rule == "piece_daytime_ot":
            if values["night"] is not False or values["day_type"] != "ordinary":
                raise ValueError("Unexpected piecework shift")
            unit = "VND"
            price, count = Decimal(values["unit_price"]), int(values["extra_units"])
            if price <= 0 or count <= 0:
                raise ValueError("Invalid piecework quantity")
            result = price * count * Decimal("1.5")
        elif rule == "full_year_seniority":
            if (
                values["credited_months"] != "12"
                or values["category"] != "hazardous"
                or int(values["completed_years"]) < 1
            ):
                raise ValueError("Unexpected leave basis")
            unit = "day"
            result = 14 + int(values["completed_years"]) // 5
        else:
            raise ValueError("Unknown calculation rule")
        if (
            calc["unit"] != unit
            or calc["rule_version"] != "draft-1"
            or Decimal(calc["expected_result"]) != result
        ):
            raise ValueError("Incorrect calculation")


def prepare():
    cfg = json.loads(CONFIG.read_bytes())
    original, pilot, public = inputs()
    corrected, scores, flags, old_flags = screen()
    replacements = json.loads((FOLDER / "replacements.json").read_bytes())
    links = json.loads((FOLDER / "links.json").read_bytes())
    log = json.loads((FOLDER / "decisions.json").read_bytes())
    if not all(x["reason"].strip() for x in replacements.values()):
        raise ValueError("Missing quarantine reason")
    if log["input_hash"] != digest([original, pilot, public, corrected, links]):
        raise ValueError("Pair review inputs changed")
    drafts = _read(FOLDER / "drafts.jsonl")
    reviewed = _read(FOLDER / "reviewed.jsonl")
    path = CORPUS.parent / "backlog/reference_graph.json"
    checked(path, GRAPH_HASH)
    review = validate(drafts, reviewed, ReferenceGraph.load(path))
    updates = {r["sample_id"]: r for r in reviewed}
    for row in reviewed:
        if row["expected_action"] in ("clarify", "out_of_scope"):
            check_route(row)
    if any(r["query_text"] != updates[r["sample_id"]]["query_text"] for r in drafts):
        raise ValueError("Changed question after encoding")
    rows = merge_links([updates.get(r["sample_id"], r) for r in corrected], links)
    if any(r["split"] != "unassigned" or r["review_status"] != "ai_reviewed" for r in rows):
        raise ValueError("Unreviewed or previously allocated record")
    for group in components(original):
        if len({r["sample_id"] in replacements for r in group}) != 1:
            raise ValueError("Partial removal of original family")
    disposition = check_reviews(original, rows, pilot + public, old_flags, flags, log["pairs"])
    nodes = {
        r["version_id"]: r
        for r in map(json.loads, checked(CORPUS, cfg["corpus_sha256"]).splitlines())
    }
    check_evidence(rows, nodes)
    check_calculations(rows)
    roots = set(cfg["heldout_provisions"])
    assigned = {}
    for day, start in ((13, 205), (14, 235)):
        pools = json.loads((EVAL / f"review_d{day}/candidates.json").read_bytes())
        prior = check_pools(
            original[:start], original[start : start + 30], pools, blind_only(original, roots)
        )
        assigned.update({replacements.get(k, {}).get("new", k): v for k, v in prior.items()})
    allocated = allocate(rows, blind_only(rows, roots), assigned, cfg)
    report = verify(allocated, pilot, cfg, assigned)
    report.update(
        seed=SEED,
        exact_before=sum("exact" in x["signals"] for x in old_flags),
        groups_per_split={
            name: len({r["scenario_group_id"] for r in allocated if r["split"] == name})
            for name in cfg["split_sizes"]
        },
        before_scenarios=len({x[FIELDS[0]] for x in original}),
        split_sizes=dict(Counter(x["split"] for x in allocated)),
        ai_reviewed=len(rows),
        replacements=review,
        reviewed_pairs=disposition,
        flagged_before=len(old_flags),
        flagged_after=len(flags),
        exact_after=sum("exact" in x["signals"] for x in flags),
        similarity=similarities(scores, rows, allocated, len(pilot)),
    )
    return allocated, report, assigned


def read_splits(dest, sizes):
    records = []
    for name, size in sizes.items():
        part = _read(dest / f"{name}.jsonl")
        if len(part) != size or any(row["split"] != name for row in part):
            raise ValueError("Misplaced records or incorrect file length")
        records.extend(part)
    return sorted(records, key=lambda r: r["sample_id"])


def export(dest=DEST, write=False):
    """Write only an unpublished candidate directory. Never modify a prior export."""
    rows, report, assigned = prepare()
    cfg = json.loads(CONFIG.read_bytes())
    if write:
        if not dest.resolve().is_relative_to(EVAL.resolve()):
            raise ValueError("Keep private splits under data/eval")
        dest.mkdir(parents=True, exist_ok=False)
        for name in cfg["split_sizes"]:
            text = "".join(
                json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                for r in rows
                if r["split"] == name
            )
            (dest / f"{name}.jsonl").write_text(text, "utf8", newline="\n")
        (dest / "audit.json").write_text(json.dumps(report, sort_keys=True, indent=2), "utf8")
    exported = read_splits(dest, cfg["split_sizes"])
    if exported != rows or json.loads((dest / "audit.json").read_bytes()) != report:
        raise ValueError("Export does not match the audited allocation")
    verify(exported, inputs()[1], cfg, assigned)
    return report


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--dest", type=Path, default=DEST)
    args = cli.parse_args()
    print(json.dumps(export(args.dest, args.write), indent=2))
