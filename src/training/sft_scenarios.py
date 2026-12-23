"""Evidence-backed draft scenarios. No training, release or automatic approval."""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random
import re
from copy import deepcopy

from src.ingestion.dated_references import portals
from src.training import sft_recovery as prev
from src.training import sft_pilot_d31 as d
from src.training.sft_pilot_d31 import check
from src.training.sft_validation_d31 import cached
from src.training.teacher_pilot import digest, freeze, read
from src.utils.split_audit import key, grams

ROOT = Path("outputs/sft_scenarios")
TABLE = Path("data/train/scenario_v1/sft_scenarios.tsv")
EDITS = TABLE.with_name("sft_scenario_edits.json")
BASE = Path("docs/sft_recovery.json")


def prior():
    report = read(BASE)

    def rows(name):
        file = prev.ROOT / "v1" / (name + ".jsonl")
        return list(map(json.loads, d.checked(file, report["jsonl_sha256"][name]).splitlines()))

    holds = {
        r["template_group"]
        for r in rows("excluded")
        if set(r["duplicate_flags"]) - {"similar_draft", "cross_split"}
    }
    parts = {k: rows("draft_" + k) for k in ("train", "val")}
    check(len(holds) == report["screening"]["protected_groups"], "Changed protected groups")
    return holds, parts


def ref(r):
    parts = r["provision_id"].split("_")
    return ".".join([parts[0].split("-")[0]] + [s[1:] for s in parts[1:]])


def questions():
    with TABLE.open(encoding="utf8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        check(reader.fieldnames == ["source", "topic", "question", "answer"], "Unexpected columns")
        items = list(reader)
    check(items and len({key(x["question"]) for x in items}) == len(items), "Repeated scenario")
    return items


def bind(item, lookup):
    refs = item["source"].split(",")
    claims = item["answer"].split("|")
    check(
        all(isinstance(v, str) and v == v.strip() and v for v in item.values())
        and len(refs) == len(set(refs)) == len(claims)
        and len(refs) in (1, 2)
        and all(x in lookup for x in refs),
        "Unknown or incomplete evidence",
    )
    sources = [lookup[k] for k in refs]
    groups = {d.mining.article(s["version_id"]) for s in sources}
    check(
        len(groups) == 1 and all(t and t == t.strip() and t.endswith(".") for t in claims),
        "Invalid claim group",
    )
    check(not any(key(t) in key(item["question"]) for t in claims), "Answer disclosed")
    return dict(
        query_text=item["question"],
        group=groups.pop(),
        topic=item["topic"],
        text=" ".join(claims),
        kind="both" if len(refs) == 2 else "one",
        applicable_date=d.DAY.isoformat(),
        claims=[(s["chunk_id"], t) for s, t in zip(sources, claims, strict=True)],
    )


def build(chunks, holds, parts):
    lookup = {}
    for s in prev.pool(chunks).values():
        if d.mining.article(s["version_id"]) in holds or s["kind"] not in ("article", "clause"):
            continue
        k = ref(s)
        check(k not in lookup, "Ambiguous citation")
        lookup[k] = s
    cases = [bind(item, lookup) for item in questions()]
    focus = {c["group"] for c in cases}
    by_side = defaultdict(set)
    for part, subset in parts.items():
        for r in subset:
            by_side[part].update(
                key(s["trich_dan"]) for s in json.loads(r["messages"][1]["content"])["can_cu"]
            )
    candidates = defaultdict(list)
    for s in lookup.values():
        article = d.mining.article(s["version_id"])
        t = prev.text(s)
        if s["kind"] != "clause" or not (12 <= len(t.split()) <= 70 and t.endswith(".")):
            continue
        part = prev.side(article)
        if key(t) in by_side["train" if part == "val" else "val"]:
            continue
        candidates[part, s["doc_number"]].append((s, article, grams(t)))
    for c in cases:
        ids = [cid for cid, _ in c["claims"]]
        group = c["group"]
        doc = chunks[ids[0]]["doc_number"]
        g = grams(c["query_text"])
        options = [
            (a == group, 2 * len(g & terms) / (len(g) + len(terms)), s["chunk_id"])
            for s, a, terms in candidates[prev.side(group), doc]
            if s["chunk_id"] not in ids
            and (a == group or a not in focus)
            and all(key(t) not in key(prev.text(s)) for _, t in c["claims"])
        ]
        check(bool(options), f"No suitable distractor {group}")
        ids.append(max(options)[2])
        random.Random(digest([prev.SEED, c["query_text"]])).shuffle(ids)
        c["context"] = ids
    return cases


def ablations(c, chunks):
    for cid, t in c["claims"]:
        others = [chunks[k]["verbatim_text"] for k in c["context"] if k != cid]
        for passage in dict.fromkeys(others + ["\n".join(others)]):
            yield passage, t


def score(cases, chunks):
    inputs = sorted(
        {p for c in cases for p in ablations(c, chunks)}
        | {(chunks[k]["verbatim_text"], t) for c in cases for k, t in c["claims"]}
    )
    raw, nli = cached(ROOT, "nli", inputs, day="D32")
    scores = {p: d.aggregate_nli_scores([d.softmax3(v)]) for p, v in zip(inputs, raw, strict=True)}
    return scores, nli


def compute(cases, chunks, parts):
    scores, nli = score(cases, chunks)
    external = prev.controls() + [
        json.loads(r["messages"][1]["content"])["cau_hoi"] for part in parts.values() for r in part
    ]
    qs = [c["query_text"] for c in cases] + external
    embeddings, bge = cached(ROOT, "bge", qs, day="D32")
    vectors = d.mining.valid_vectors(embeddings, len(qs))
    hits, links = prev.leakage(cases, qs, vectors)
    return scores, hits, links, [nli, bge], vectors


def proposals(cases):
    edits = read(EDITS)
    result = {}
    for i, (item, c) in enumerate(zip(questions(), cases, strict=True)):
        if digest(item) not in edits:
            continue
        fields = edits[digest(item)].split("|")
        check(
            all(
                t and t == t.strip() and t.endswith(".") and key(t) not in key(c["query_text"])
                for t in fields
            ),
            "Invalid edit",
        )
        claims = [(cid, t) for (cid, _), t in zip(c["claims"], fields, strict=True)]
        check(claims != c["claims"], "Unchanged revision")
        result[i] = c | dict(text=" ".join(fields), claims=claims)
    check(len(result) == len(edits), "Stale edit")
    return result


def quantities(t):
    """Check written digits with their units. Ignore clause numbers at the start of a source."""
    return Counter(
        re.findall(
            r"(?<!\w)(?:\d+(?:[.,]\d+)?|½)(?:%| (?:ngày làm việc|ngày|tháng|năm|giờ|lần|người)\b)?",
            " ".join(t.lower().split()),
        )
    )


def numeric_support(claim, source):
    return quantities(claim) <= quantities(re.sub(r"^\s*\d+\.\s+", "", source))


def screen(cases, chunks, calc, parts):
    scores, hits, links, runs, vectors = compute(cases, chunks, parts)
    flags = defaultdict(set)
    for i, signals in hits.items():
        flags[cases[i]["group"]].update(signals)
    for i, j in links:
        for a, b in ((i, j), (j, i)):
            if a in hits:
                flags[cases[b]["group"]].add("control_neighbour")
    groups = [
        dict(
            scenario_group_id=c["group"],
            paraphrase_family_id=c["group"],
            direct_flags=sorted(hits.get(i, ())),
            duplicate_flags=sorted(flags[c["group"]]),
        )
        for i, c in enumerate(cases)
    ]
    cfg = prev.config("authored_scenarios_with_distractor")
    cfg["prompt_version"] = "scenario-v1"
    cfg["generation_config"].update(
        table_sha256=digest(questions()), base_sha256=digest(read(BASE))
    )
    initial = validate(cases, chunks, calc, scores, groups, cfg)
    changes = proposals(cases)
    check(
        all(
            initial[i]["failures"] == ["nli"] and initial[i]["validation_scores"]["source_removed"]
            for i in changes
        ),
        "Edit outside semantic-only queue",
    )
    revised, meta = score(list(changes.values()), chunks)
    cfg = cfg | dict(
        generation_config=cfg["generation_config"] | dict(edits_sha256=digest(read(EDITS)))
    )
    trials = validate(
        list(changes.values()), chunks, calc, revised, [groups[i] for i in changes], cfg
    )
    rows = deepcopy(initial)
    for i, trial in zip(changes, trials, strict=True):
        trial["parent_sample_id"] = initial[i]["sample_id"]
        check(
            trial["messages"][:2] == initial[i]["messages"][:2]
            and trial["cited_version_ids"] == initial[i]["cited_version_ids"],
            "Changed evidence",
        )
        if all(trial["validation_scores"].values()):
            rows[i] = deepcopy(trial)
    details = dict(
        initial=prev.quality(initial),
        trials=prev.quality(trials),
        revised=sum("parent_sample_id" in r for r in rows),
    )
    return rows, links, runs + [meta], vectors, details, initial, trials


def validate(cases, chunks, calc, scores, groups, cfg):
    rows = d.records(cases, chunks, calc, scores, groups, cfg, prev.counter())
    limits = prev.thresholds()
    for r, c in zip(rows, cases, strict=True):
        tests = [
            dict(
                input_sha256=digest(p),
                verdict=d.classify_scores(scores[p], limits),
                support=scores[p]["supported"],
            )
            for p in ablations(c, chunks)
        ]
        r["ablations"] = tests
        r["validation_scores"]["numbers"] = all(
            numeric_support(t, chunks[cid]["verbatim_text"]) for cid, t in c["claims"]
        )
        r["required_evidence_sets"] = [r["cited_version_ids"]]
        r["acceptable_alternative_evidence_sets"] = []
        r["validation_scores"]["source_removed"] = bool(tests) and all(
            t["verdict"] != "supported" for t in tests
        )
        r["split"] = prev.side(c["group"])
        r["failures"] = sorted(k for k, v in r["validation_scores"].items() if v is not True)
        r["disposition"] = "quarantine" if r["failures"] else "await_review"
    return rows


def source_keys(row):
    # Use the same normalization and grouping as the v1 preview.
    return prev.identifiers(row | dict(form="", anchors=[])) - {("form", "")}


def choose(rows, links, parts):
    protected = {p: set().union(*(prev.identifiers(r) for r in part)) for p, part in parts.items()}
    keys = [source_keys(r) for r in rows]
    blocked = set()
    for i, r in enumerate(rows):
        other = "val" if r["split"] == "train" else "train"
        if keys[i] & protected[other]:
            r["duplicate_flags"].append("opposite_lookup")
            r["validation_scores"]["duplicate_screen"] = False
        if not all(r["validation_scores"].values()):
            blocked.add(i)
    edges = list(links)
    for i, a in enumerate(rows):
        for j in range(i):
            b = rows[j]
            if (a["split"] != b["split"] and keys[i] & keys[j]) or (
                set(a["cited_version_ids"]) & set(b["cited_version_ids"])
                or key(a["messages"][2]["content"]) == key(b["messages"][2]["content"])
            ):
                edges.append((j, i))
    previous = set(blocked)
    prev.suppress(blocked, edges, rows)
    for i in blocked - previous:
        rows[i]["duplicate_flags"].append("similar_scenario")
        rows[i]["validation_scores"]["duplicate_screen"] = False
    for r in rows:
        r["failures"] = sorted(k for k, v in r["validation_scores"].items() if v is not True)
        r["disposition"] = "quarantine" if r["failures"] else "await_review"
    check(all(i in blocked or j in blocked for i, j in edges), "Pair survived")
    return {
        k: [i for i, r in enumerate(rows) if r["split"] == k and i not in blocked] for k in parts
    }


def audit(rows, parts, selected, vectors):
    import numpy as np
    from src.utils.split_audit import inspect_pairs

    check(
        len({r["sample_id"] for r in rows}) == len(rows)
        and all(
            r["sample_id"] == digest(r["messages"])[:20]
            and r["training_allowed"] is False
            and r["review_status"] == "pending_human"
            for r in rows
        ),
        "Draft lock changed",
    )
    left, right = selected["train"], selected["val"]
    indices = left + right
    check(
        left
        and right
        and len(set(indices)) == len(indices)
        and set(indices) == {i for i, r in enumerate(rows) if not r["failures"]},
        "Unexpected split coverage",
    )
    sets = {}
    stats = {}
    for p, idx in selected.items():
        sets[p] = set().union(*(prev.identifiers(r) for r in parts[p]))
        for i in idx:
            r = rows[i]
            ids = r["cited_version_ids"]
            check(
                r["split"] == p
                and r["expected_action"] == "answer"
                and all(prev.side(d.mining.article(v)) == p for v in r["source_version_ids"])
                and len(set(r["source_version_ids"]) - set(ids)) == 1
                and r["required_evidence_sets"] == [ids]
                and ids == [c["version_id"] for c in r["claims"]]
                and all(c["verdict"] == "supported" for c in r["claims"])
                and all(r["validation_scores"].values())
                and not r["duplicate_flags"]
                and len(r["ablations"]) == (1 if len(ids) == 1 else 6)
                and all(t["verdict"] != "supported" for t in r["ablations"]),
                "Invalid support",
            )
            sets[p].update(source_keys(r))
        stats[p] = dict(
            n=len(idx),
            topics=len({rows[i]["topic"] for i in idx}),
            multi=sum(rows[i]["kind"] == "both" for i in idx),
        )
    check(not sets["train"] & sets["val"], "Shared evidence or group across splits")
    q = [dict(query_text=json.loads(rows[i]["messages"][1]["content"])["cau_hoi"]) for i in indices]
    mat = np.asarray(vectors, dtype=np.float64)
    sim, alerts = inspect_pairs(q, [], mat[indices])
    check(not alerts, "Near duplicates in chosen scenarios")
    return dict(
        parts=stats,
        shared_keys=0,
        internal_alerts=0,
        all_pairs=len(indices) * (len(indices) - 1) // 2,
        cross_pairs=len(left) * len(right),
        max_cross_cosine=round(float(sim[: len(left), len(left) :].max()), 6),
    )


def run():
    holds, parts = prior()
    chunks, _, calc = d.environment()
    calc.gate.graph.urls = portals(chunks.values())
    cases = build(chunks, holds, parts)
    rows, links, runs, vectors, details, initial, trials = screen(cases, chunks, calc, parts)
    original = choose(initial, links, parts)
    details["initial_selected"] = sum(map(len, original.values()))
    selected = choose(rows, links, parts)
    check(
        all(set(original[k]) <= set(selected[k]) for k in original),
        "Lost a previously selected case",
    )
    split = audit(rows, parts, selected, vectors)
    ready = [rows[i] for ids in selected.values() for i in ids]
    held = [r for r in rows if r["failures"]]
    check(len(ready) + len(held) == len(cases), "Missing rows")
    return (
        ready,
        held,
        initial,
        trials,
        dict(
            stage="scenario_v1",
            edits_sha256=digest(read(EDITS)),
            changes=details,
            as_of=d.DAY.isoformat(),
            seed=prev.SEED,
            inputs_sha256=digest(questions()),
            prior_sha256=digest(read(BASE)),
            candidates=prev.quality(rows),
            selected=prev.quality(ready),
            split=split,
            topics=dict(Counter(r["topic"] for r in ready)),
            documents=dict(
                Counter(chunks[r["claims"][0]["chunk_id"]]["doc_number"] for r in ready)
            ),
            articles=len({r["template_group"] for r in ready}),
            claims=sum(len(r["claims"]) for r in ready),
            ablations=sum(len(r["ablations"]) for r in ready),
            controls=len(prev.controls()),
            previous_lookups=sum(map(len, parts.values())),
            d17_vectors=416,
            held=len(held),
            runs=runs,
            cu_used=0,
            human_approved=0,
            training_allowed=False,
            gate_c="pilot_only",
        ),
    )


def export():
    ready, held, initial, trials, report = run()
    target = ROOT / "v1"
    files = {"draft_" + part: [r for r in ready if r["split"] == part] for part in ("train", "val")}
    files.update(held=held, initial=initial, trials=trials)
    report["jsonl_sha256"] = {k: d.save_rows(target / (k + ".jsonl"), v) for k, v in files.items()}
    # Put the multi-source questions first. Keep the review packet separate from the split.
    packet = sorted(ready, key=lambda r: (r["kind"] != "both", r["topic"], r["sample_id"]))
    report["packet_sha256"] = digest(packet)
    prev.view(packet, "scenarios", folder=ROOT)
    prev.view(held, "scenario_holds", folder=ROOT)
    freeze(target / "report.json", report)
    freeze(Path("docs/sft_scenarios.json"), report)
    return report


if __name__ == "__main__":
    print(json.dumps(export(), ensure_ascii=False, indent=2))
