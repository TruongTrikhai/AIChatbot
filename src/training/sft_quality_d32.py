"""Day 32: frozen pilot remediation, duplicate review, and a non-training split rehearsal."""

from collections import Counter, defaultdict
from copy import deepcopy
import json
from pathlib import Path
import random

from src.ingestion.corpus import checked, TOKENIZERS
from src.rag.semantic import aggregate_nli_scores, softmax3
from src.training import sft_pilot_d31 as pilot
from src.training import sft_teacher_d32 as teacher
from src.training.sft_pilot_d31 import check
from src.training.sft_validation_d31 import cached
from src.training.teacher_pilot import digest, freeze, read, extract_sources
from src.utils.split_audit import inspect_pairs, key

ROOT = teacher.ROOT
RATING = Path("configs/sft_review_d32.json")
SUPPORT = ["41-2024-QH15_D50_K2_v1", "41-2024-QH15_D50_K1_ddd_v1"]
TRIGGER = "41-2024-QH15_D56_K1_v1"


def load_pilot():
    published = read(Path("docs/sft_pilot_d31.json"))
    check(pilot.run() == published, "Day 31 replay changed")
    raw = checked(pilot.ROOT / "pilot.jsonl", published["jsonl_sha256"])
    rows = list(map(json.loads, raw.splitlines()))
    ratings = read(RATING)
    check(digest(rows) == ratings["pilot_sha256"] == published["pilot_sha256"], "Pilot mismatch")
    return rows, published, ratings


def pair_review(pairs, questions, rating):
    material = [[p["i"], p["j"], questions[p["i"]], questions[p["j"]]] for p in pairs]
    check(digest(material) == rating["pairs_sha256"], "Pairs or order changed")
    check(
        len(rating["marks"]) == len(pairs) and set(rating["marks"]) <= set("DEP"),
        "Incomplete pair review",
    )
    return [dict(**p, review=mark) for p, mark in zip(pairs, rating["marks"], strict=True)]


def audit_pairs(rows, report, ratings):
    questions = [json.loads(r["messages"][1]["content"])["cau_hoi"] for r in rows]
    external = pilot.mining.questions(pilot.mining.table(pilot.mining.SEEDS))
    first = [
        q
        for q, r in zip(questions, rows, strict=True)
        if r["template_group"] <= "d31-20" or r["kind"] == "rule"
    ]
    extra = [
        q
        for q, r in zip(questions, rows, strict=True)
        if r["template_group"] > "d31-20" and r["kind"] != "rule"
    ]
    cohorts = iter((first + external, extra))
    vectors = {}
    for entry in report["validation_runs"]:
        if entry["model"] != pilot.mining.MODEL:
            continue
        texts = next(cohorts)
        token = digest([entry["model"], texts])
        data = read(pilot.ROOT / f"bge-{token[:16]}.json")
        check(
            digest(data["data"]) == entry["sha256"] and data["data"]["token"] == token,
            "Embedding cache changed",
        )
        vectors.update(zip(texts, data["data"]["values"], strict=True))
    all_q = questions + external
    matrix = pilot.mining.valid_vectors([vectors[q] for q in all_q], len(all_q))
    _, pairs = inspect_pairs(
        [dict(query_text=q) for q in questions], [dict(query_text=q) for q in external], matrix
    )
    result = {}
    for name, internal in (("internal", True), ("external", False)):
        subset = [p for p in pairs if (p["j"] < len(rows)) == internal]
        result[name] = pair_review(subset, all_q, ratings[name])
    freeze(ROOT / "pairs.json", dict(reviewer=ratings["reviewer"], questions=all_q, **result))
    return result


def replacements(rows, changes, chunks, calc):
    rejected = {
        c["version_id"] for row in rows for c in row["claims"] if c["verdict"] != "supported"
    }
    check(rejected == changes.keys(), "Revisions must cover exactly the rejected claims")
    pairs = []
    for vid, text in changes.items():
        check(
            len(calc.by_version[vid]) == 1 and text.strip() == text and text, "Bad revision source"
        )
        r = calc.by_version[vid][0]
        check(chunks[r["chunk_id"]] == r, "Mismatched revision source")
        pairs.append((r["verbatim_text"], text))
    pairs.sort()
    raw, meta = cached(ROOT, "nli", pairs, day="D32")
    scores = {
        (chunks[c["chunk_id"]]["verbatim_text"], c["claim"]): c["scores"]
        for row in rows
        for c in row["claims"]
    }
    scores.update({p: aggregate_nli_scores([softmax3(z)]) for p, z in zip(pairs, raw, strict=True)})
    return scores, meta


def revise(original, report, ratings):
    from tokenizers import Tokenizer

    chunks, gate, calc = pilot.environment()
    cases = pilot.make_cases(*pilot.inputs(), calc)
    changes = ratings["revisions"]
    scores, meta = replacements(original, changes, chunks, calc)
    support = extract_sources({"as_of": pilot.DAY.isoformat()}, {"S50_2"})
    # The point-level identifier is outside the D26 shorthand vocabulary.
    support_rows = [calc.by_version[v][0] for v in SUPPORT]
    check(support_rows[0]["chunk_id"] == support["S50_2"]["chunk_id"], "Wrong supporting clause")
    calc._check_basis(SUPPORT, pilot.DAY, pilot.DAY)
    for c, old in zip(cases, original, strict=True):
        check(pilot.chat(c, chunks) == old["messages"], "Unexpected original")
        if "nli" in old["failures"]:
            c["claims"] = [
                (cid, changes.get(chunks[cid]["version_id"], t)) for cid, t in c["claims"]
            ]
            c["text"] = " ".join(t for _, t in c["claims"])
        if TRIGGER in old["cited_version_ids"]:
            c["context"].extend(r["chunk_id"] for r in support_rows)
    config = deepcopy(report["config"])
    config["generation_config"].update(revision="d32-v1", review_sha256=digest(ratings))
    tok = Tokenizer.from_buffer(
        checked(Path("outputs/day10/qwen/tokenizer.json"), TOKENIZERS["qwen"][2])
    )
    tok.no_padding()
    tok.no_truncation()
    revised = pilot.records(
        cases,
        chunks,
        calc,
        scores,
        original,
        config,
        lambda t: len(tok.encode(t, add_special_tokens=False).ids),
    )
    for row, old, c in zip(revised, original, cases, strict=True):
        row["parent_sample_id"] = old["sample_id"]
        row["supporting_version_ids"] = []
        if TRIGGER in row["cited_version_ids"]:
            # Retain the primary-only diagnostic, then check the enlarged evidence set.
            row["primary_graph"] = row["graph"]
            row["supporting_version_ids"] = SUPPORT
            basis = row["cited_version_ids"] + SUPPORT
            check(set(basis) <= set(row["source_version_ids"]), "Missing support in prompt")
            texts = {v: calc.by_version[v][0]["verbatim_text"] for v in basis}
            result = gate.review_evidence(
                basis,
                texts,
                pilot.DAY,
                question=c["query_text"],
                claim_text=c["text"],
                target_text=lambda v: " ".join(r["verbatim_text"] for r in calc.by_version[v]),
            )
            row["validation_scores"]["graph"] = result.ok
            row["graph"] = dict(
                reason=result.reason_code,
                edges=result.edges_checked,
                obligations=len(result.conditions),
            )
        row["failures"] = sorted(k for k, v in row["validation_scores"].items() if v is False)
        row["disposition"] = "quarantine" if row["failures"] else "await_review"
        check(
            old["duplicate_flags"] == row["duplicate_flags"]
            and old["scenario_group_id"] == row["scenario_group_id"],
            "Do not override existing duplicate holds",
        )
    return revised, config, meta


def group_keys(row):
    identifiers = {
        (k, row[k]) for k in ("scenario_group_id", "paraphrase_family_id", "template_group")
    }
    identifiers.add(("question", key(json.loads(row["messages"][1]["content"])["cau_hoi"])))
    identifiers.update(("article", pilot.mining.article(v)) for v in row["source_version_ids"])
    return identifiers


def preview(rows):
    """Only split IDs. Never create a training dataset or clear a hold."""
    eligible = [r for r in rows if not r["failures"]]
    check(
        all(
            r["training_allowed"] is False
            and r["review_status"] == "pending_human"
            and r["disposition"] == ("quarantine" if r["failures"] else "await_review")
            and bool(r["failures"]) == any(v is False for v in r["validation_scores"].values())
            and (not r["duplicate_flags"] or "duplicate_screen" in r["failures"])
            for r in rows
        ),
        "Inconsistent review status",
    )
    check(len({r["sample_id"] for r in rows}) == len(rows), "Repeated ID")
    # Union all linked examples before filtering so a quarantined bridge cannot split a family.
    parent = list(range(len(rows)))

    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen = {}
    for i, row in enumerate(rows):
        for k in group_keys(row):
            parent[root(i)] = root(seen.setdefault(k, i))
    blocks = defaultdict(list)
    for i, row in enumerate(rows):
        if not row["failures"]:
            blocks[root(i)].append(row)
    check(len(blocks) > 1, "No disjoint split possible")
    target = max(1, round(len(eligible) * 0.2))
    totals = Counter(r["expected_action"] for r in eligible)
    rng = random.Random(pilot.SEED)
    candidates = list(blocks)
    best = None
    for _ in range(512):
        rng.shuffle(candidates)
        counts = Counter()
        for j, k in enumerate(candidates[:-1], 1):
            counts.update(r["expected_action"] for r in blocks[k])
            loss = (
                sum(counts[a] in (0, t) for a, t in totals.items() if t > 1),
                abs(sum(counts.values()) - target),
                sum(abs(counts[a] - 0.2 * t) for a, t in totals.items()),
                sorted(candidates[:j]),
            )
            if best is None or loss < best:
                best = loss
    validation = set(best[-1])
    parts = {
        name: [r for k, group in blocks.items() if (k in validation) == is_val for r in group]
        for name, is_val in (("train", False), ("val", True))
    }
    left, right = [set().union(*(group_keys(r) for r in p)) for p in parts.values()]
    check(not left.intersection(right), "Cross-split overlap")
    return dict(
        preview_only=True,
        training_allowed=False,
        seed=pilot.SEED,
        validation_target=0.2,
        group_count=len(blocks),
        shared_keys=0,
        parts={
            k: dict(
                n=len(v),
                actions=dict(Counter(r["expected_action"] for r in v)),
                ids=sorted(r["sample_id"] for r in v),
            )
            for k, v in parts.items()
        },
    )


def review_packet(rows):
    """Order the entire review pool, rotating through topic and action strata."""
    priorities = defaultdict(list)
    for r in rows:
        priority = (
            0 if r["kind"] in {"rule", "inactive", "both"} or r["supporting_version_ids"] else 1
        )
        priorities[priority, r["topic"], r["expected_action"], r["disposition"]].append(r)
    result = []
    for priority in (0, 1):
        groups = [g for k, g in sorted(priorities.items()) if k[0] == priority]
        while any(groups):
            for group in groups:
                if group:
                    result.append(group.pop())
    check(len(result) == len(rows), "Review rows lost")
    return result


def render_review(bundle):
    data = json.dumps(bundle, ensure_ascii=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("review_d32.html").read_text(encoding="utf8")
    (ROOT / "review.html").write_text(template.replace("__PACKET__", data), encoding="utf8")


def run():
    rows, published, ratings = load_pilot()
    diagnostic = teacher.report()
    check(diagnostic is not None, "Pending teacher review")
    pairs = audit_pairs(rows, published, ratings)
    revised, config, meta = revise(rows, published, ratings)
    summary = pilot.summary(revised, config, [meta])
    split = preview(revised)
    freeze(ROOT / "split_preview.json", split)
    candidates = {r["sample_id"] for r in revised if not r["failures"]}
    membership = {sid: k for k, part in split["parts"].items() for sid in part["ids"]}
    check(set(membership) == candidates, "Unexpected split coverage")
    for pair in pairs["internal"]:
        a, b = [membership.get(revised[pair[k]]["sample_id"]) for k in ("i", "j")]
        check(not a or not b or a == b, "Near duplicate across splits")
    for part in split["parts"].values():
        del part["ids"]
    counts = {k: dict(Counter(p["review"] for p in v)) for k, v in pairs.items()}
    assessment = dict(
        family_d17=sum("d17_cosine" in r["duplicate_flags"] for r in rows),
        other_family_only=sum(
            bool(r["duplicate_flags"]) and "d17_cosine" not in r["duplicate_flags"] for r in rows
        ),
        revised=sum(a["sample_id"] != b["sample_id"] for a, b in zip(rows, revised, strict=True)),
        cleared_nli=sum(
            "nli" in a["failures"] and "nli" not in b["failures"]
            for a, b in zip(rows, revised, strict=True)
        ),
        supplemented=sum(bool(r["supporting_version_ids"]) for r in revised),
        failure_sets=dict(Counter("+".join(r["failures"]) or "none" for r in revised)),
        pair_review=counts,
        reviewer=ratings["reviewer"],
        review_sha256=digest(ratings),
    )
    check(not diagnostic["all_metrics_passed"], "Reassess decision for a new teacher")
    report = dict(
        day="D32",
        source_sha256=published["pilot_sha256"],
        teacher=diagnostic,
        audit=assessment,
        split_preview=split,
        pilot={
            k: summary[k]
            for k in (
                "n",
                "counts",
                "gates",
                "claim_verdicts",
                "graph_reasons",
                "before_duplicate_screen",
                "all_automatic",
                "by_action",
                "disposition",
                "screening",
                "max_tokens",
            )
        },
        revised_sha256=pilot.save_rows(ROOT / "revised_drafts.jsonl", revised),
        validation_run=meta,
        human_approved=0,
        training_allowed=False,
        full_generation=False,
        hf_upload=False,
        decision="hold",
        cu_used=0,
    )
    packet = review_packet(revised)
    bundle = dict(digest=digest(packet), rows=packet)
    freeze(ROOT / "review_packet.json", bundle)
    render_review(bundle)
    freeze(ROOT / "quality.json", report)
    return report


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
