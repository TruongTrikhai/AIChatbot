"""D27. Mine source-anchored candidates. No training or automatic confirmation."""

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date, datetime
import hashlib
import json
from pathlib import Path

import numpy as np

from src.ingestion.corpus import CORPUS, GRAPH_HASH, checked
from src.ingestion.dated_references import DatedGraph
from src.ingestion.manifest import load_legal_manifest
from src.rag import bm25, dense
from src.rag.vector_store import rank
from src.training.teacher_pilot import DOCS, SCENARIOS, digest, freeze, read
from src.utils.check_e6a import encode
from src.utils.check_holdout import CONFIG, is_heldout, training_pool
from src.utils.compute_logger import ComputeRunRecord, append_run, load_runs
from src.utils.freeze_splits import verify_inputs
from src.utils.split_audit import MODEL, key

WORK = Path("outputs/day27")
SEEDS = Path("configs/retriever_seeds_d27.tsv")
WHEN = date(2026, 12, 22)
SOURCES = {**DOCS, "R": "145-2020-ND-CP", "T": "374-2025-ND-CP"}


def table(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def vectors(queries):
    token = digest([MODEL, queries])
    cache = WORK / f"queries-{token[:16]}.json"
    if not cache.exists():
        items, meta = encode(queries)
        values = [items[q] for q in queries]
        freeze(cache, dict(token=token, values=values, sha=digest(values), metrics=meta))
        cu = float(load_runs()[-1]["cu_after"])
        seconds = (
            datetime.fromisoformat(meta["end"]) - datetime.fromisoformat(meta["start"])
        ).total_seconds()
        append_run(
            ComputeRunRecord(
                run_id="d27-local-" + digest(meta)[:16],
                day="D27",
                stage="local_gpu",
                model_revision=MODEL,
                hardware="RTX 3050 Laptop",
                started_at=meta["start"],
                ended_at=meta["end"],
                gpu_hours=seconds / 3600,
                input_tokens=meta["tokens"],
                output_tokens=0,
                tokens_per_second=0,
                peak_vram_mb=meta["peak_mib"],
                cu_before=cu,
                cu_after=cu,
                cu_used=0,
                artifact_path=cache.as_posix(),
                status="retriever_mining",
            )
        )
    saved = read(cache)
    if saved["token"] != token or digest(saved["values"]) != saved["sha"]:
        raise ValueError("Changed query cache")
    return valid_vectors(saved["values"], len(queries))


def valid_vectors(values, n):
    array = np.asarray(values, dtype=np.float32)
    if array.shape != (n, 1024) or not np.allclose(np.linalg.norm(array, axis=1), 1, atol=1e-4):
        raise ValueError("Invalid BGE vectors")
    return array


def questions(seeds):
    return [s["query"] for s in seeds] + [q for r in table(SCENARIOS) for q in list(r.values())[2:]]


def article(pid):
    return "_".join(pid.split("_")[:2])


def index_sources(rows, graph):
    manifest = load_legal_manifest()
    docs = {
        d.doc_number: d
        for d in manifest.get_effective_documents(WHEN)
        if not d.is_stale(WHEN, manifest.stale_after_days)
    }
    by_id, active = defaultdict(list), {}
    for r in training_pool(rows, read(CONFIG)["heldout_provisions"]):
        vid, pid = r["version_id"], r["provision_id"]
        doc = docs.get(r["doc_number"])
        if (
            not doc
            or r["transitional_rules"]
            or not graph.effective(vid, WHEN)
            or not r["valid_from"] <= WHEN.isoformat() < (r["valid_to"] or "9999")
        ):
            continue
        if (
            doc.official_source_url != r["source_url"]
            or doc.last_verified_at.isoformat() != r["last_verified_at"]
            or hashlib.sha256(r["verbatim_text"].encode()).hexdigest() != r["content_hash"]
            or active.setdefault(pid, vid) != vid
        ):
            raise ValueError(f"Invalid provenance or overlapping versions: {vid}")
        by_id[vid].append(r)
    return active, dict(by_id), article_references(graph)


def article_references(graph):
    refs = defaultdict(set)
    for vid, edges in graph.outgoing.items():
        for edge in edges:
            target = edge.get("target_provision_id")
            if target:
                a, b = article(vid), article(target)
                refs[a].add(b)
                refs[b].add(a)
    return refs


def resolve(seed, active):
    def group(value):
        if value == "-":
            return []
        ids = [active[SOURCES[v[0]] + "_D" + v[1:].replace(".", "_K")] for v in value.split(",")]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate evidence")
        return ids

    alternatives = (
        [] if seed["alternatives"] == "-" else [group(v) for v in seed["alternatives"].split("|")]
    )
    sets = [group(seed["required"]), *alternatives]
    support = group(seed["support"])
    positives = {v for s in sets for v in s}
    if (
        not all(sets)
        or positives.intersection(support)
        or len({frozenset(s) for s in sets}) != len(sets)
    ):
        raise ValueError("Missing or conflicting evidence")
    return dict(
        sample_id="d27-" + seed["group"],
        topic=seed["topic"],
        query_text=seed["query"],
        applicable_date=WHEN.isoformat(),
        expected_action="answer",
        evidence_cardinality="multi" if len(sets[0]) > 1 else "single",
        required_evidence_sets=sets,
        acceptable_alternative_evidence_sets=alternatives,
        supporting_version_ids=support,
        source_version_ids=sorted(positives.union(support)),
    )


def screen(items, qs, embedding):
    """An anonymous exclusion check only. No D17 identifiers, text or labels."""
    from src.utils.split_audit import inspect_pairs

    n = len(items)
    if len({q["sample_id"] for q in items}) != n or len({key(q) for q in qs[:n]}) != n:
        raise ValueError("Duplicate query or ID")
    risks = [set() for _ in items]
    components = [{i} for i in range(n)]

    def merge(i, j):
        joined = components[i] | components[j]
        for k in joined:
            components[k] = joined

    _, flags = inspect_pairs(items, [dict(query_text=q) for q in qs[n:]], embedding)
    for f in flags:
        if f["j"] < n:
            merge(f["i"], f["j"])
        else:
            risks[f["i"]].update("pilot_" + tag for tag in f["signals"])
    roots = {}
    for i, r in enumerate(items):
        for v in r["source_version_ids"]:
            merge(i, roots.setdefault(article(v), i))
    for prefix, size in [("", 400), ("extra_", 16)]:
        base = Path("outputs/day17")
        meta = read(base / (prefix + "encoder.json"))
        values = np.load(base / (prefix + "vectors.npy"), allow_pickle=False)
        if meta["model"] != MODEL or hashlib.sha256(values.tobytes()).hexdigest() != meta["sha256"]:
            raise ValueError("Invalid D17 cache")
        matches = (embedding[:n] @ valid_vectors(values, size).T).max(axis=1)
        for i in np.flatnonzero(matches >= 0.75):
            risks[i].add("d17_cosine")
    for i, r in enumerate(items):
        family = min(items[j]["sample_id"] for j in components[i])
        r.update(
            scenario_group_id=family,
            paraphrase_family_id=family,
            duplicate_flags=sorted(set.union(*(risks[j] for j in components[i]))),
        )
    # Return per-question hits separately from the group exclusions written above.
    return risks


def evidence_ids(row):
    """Reconstruct the protected set instead of trusting the materialized list."""
    groups = row["required_evidence_sets"]
    supporting = row["supporting_version_ids"]
    if (
        not groups
        or groups[1:] != row["acceptable_alternative_evidence_sets"]
        or any(not g or len(g) != len(set(g)) for g in groups)
        or len({frozenset(g) for g in groups}) != len(groups)
        or len(supporting) != len(set(supporting))
    ):
        raise ValueError("Invalid D27 evidence groups")
    positive = set().union(*groups)
    protected = positive.union(supporting)
    if positive.intersection(supporting) or sorted(protected) != row["source_version_ids"]:
        raise ValueError("Inconsistent D27 evidence roles")
    return protected


def exclusions(row, refs):
    protected = evidence_ids(row)
    family = {article(v) for v in protected}
    related = set().union(*(refs.get(a, set()) for a in family))

    def reason(vid):
        if vid in protected:
            return "known_evidence"
        if article(vid) in family:
            return "same_article"
        if article(vid) in related:
            return "reference"
        return None

    return reason


def mine():
    verify_inputs()
    seeds = table(SEEDS)
    rows = [
        json.loads(line) for line in checked(CORPUS, read(CONFIG)["corpus_sha256"]).splitlines()
    ]
    path = CORPUS.parent / "backlog/reference_graph.json"
    checked(path, GRAPH_HASH)
    active, sources, refs = index_sources(rows, DatedGraph.load(path))
    items = [resolve(s, active) for s in seeds]
    qs = questions(seeds)
    embedding = vectors(qs)
    _, vs, _ = dense.load(rows, dense.WORK / "local")
    idx = [i for i, r in enumerate(rows) if r["version_id"] in sources]
    pool = [rows[i] for i in idx]
    ids = {r["chunk_id"] for r in pool}
    matrix = vs[idx].astype(np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    stats = Counter()
    packet = []
    for r, vec in zip(items, embedding[: len(items)], strict=True):
        scores = matrix @ vec
        semantic = [
            (pool[i]["chunk_id"], pool[i]["version_id"], float(scores[i]))
            for i in np.argsort(-scores, kind="stable")[:50]
        ]
        lex = bm25.search(r["query_text"], WHEN, "whitespace", 50, eligible=ids)
        seen = set()
        reason = exclusions(r, refs)
        top = []
        for cid, vid, score, ranks, _ in rank({"bm25": lex, "dense": semantic}, hybrid=True):
            if vid in seen:
                continue
            seen.add(vid)
            blocked = reason(vid)
            if not blocked and sum(len(x["verbatim_text"]) for x in sources[vid]) < 60:
                blocked = "too_short"
            stats[blocked or "unlabeled"] += 1
            if not blocked:
                top.append(
                    dict(
                        version_id=vid,
                        chunk_id=cid,
                        rank=len(seen),
                        ranks=ranks,
                        rrf=round(score, 9),
                    )
                )
            if len(seen) == 20:
                break
        if not top:
            raise ValueError("No candidate: " + r["sample_id"])
        r["candidate"] = top[0]
        packet.append(dict(sample_id=r["sample_id"], shortlist=top))
    screen(items, qs, embedding)

    def extract(v):
        fields = ("chunk_id", "verbatim_text", "hierarchy_path", "source_url", "content_hash")
        return [{k: c[k] for k in fields} for c in sources[v]]

    extracts = {
        v: extract(v)
        for r in items
        for v in [*r["source_version_ids"], r["candidate"]["version_id"]]
    }
    sheet = dict(items=items, extracts=extracts)
    rounds = []
    for record in read(Path("configs/retriever_review_d27.json")):
        decisions = review(sheet, record)
        rounds.append(dict(Counter(v[0] for v in decisions.values())))
        for r, p in zip(items, packet, strict=True):
            sid = r["sample_id"]
            if sid not in decisions:
                continue
            action, note = decisions[sid]
            r["ai_status"], r["ai_note"] = action, note
            if action not in {"support", "alternative"}:
                continue
            vid = r["candidate"]["version_id"]
            if action == "alternative":
                r["required_evidence_sets"].append([vid])
                r["acceptable_alternative_evidence_sets"].append([vid])
            else:
                r["supporting_version_ids"].append(vid)
            r["source_version_ids"] = sorted([*r["source_version_ids"], vid])
            if "reclassified" in r:
                r.setdefault("previous", []).append(r["reclassified"])
            r["reclassified"] = dict(version_id=vid, action=action, note=note)
            reason = exclusions(r, refs)
            r["candidate"] = next(c for c in p["shortlist"] if not reason(c["version_id"]))
            r["ai_status"], r["ai_note"] = "unlabeled", ""
            new = r["candidate"]["version_id"]
            extracts[new] = extract(new)
        screen(items, qs, embedding)
    return (
        sheet,
        packet,
        dict(eligible_chunks=len(ids), filters=dict(stats), review_rounds=rounds),
        refs,
    )


def review(sheet, record):
    decisions = record["decisions"]
    if record["sheet_sha256"] != digest(sheet) or set(decisions) != {
        r["sample_id"] for r in sheet["items"] if r.get("ai_status", "unlabeled") == "unlabeled"
    }:
        raise ValueError("AI review differs from retrieved candidates")
    for status, note in decisions.values():
        if (
            status not in {"likely_negative", "ambiguous", "alternative", "support"}
            or not note.strip()
        ):
            raise ValueError("Unknown AI decision")
    return decisions


def cohort(sheet):
    return [r for r in sheet["items"] if not r["duplicate_flags"]]


def read_review(path):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Repeated review key")
        return result

    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def human_labels(sheet, record):
    """Only complete, explicitly attributed, packet-specific decisions are importable."""
    if record.get("sheet_sha256") != digest(sheet) or record.get("independent_review") is not True:
        raise ValueError("Missing attestation or obsolete review")
    reviewer = record.get("reviewer")
    if not isinstance(reviewer, str) or len(reviewer.strip()) < 2:
        raise ValueError("Reviewer required")
    decisions = record.get("decisions")
    if not isinstance(decisions, dict) or set(decisions) != {r["sample_id"] for r in cohort(sheet)}:
        raise ValueError("Incomplete or quarantined review")
    for item in decisions.values():
        if (
            not isinstance(item, dict)
            or item.get("decision")
            not in {"wrong_subject", "wrong_contract", "related", "uncertain", "bad_evidence"}
            or not isinstance(item.get("reason"), str)
            or len(item["reason"].strip()) < 8
        ):
            raise ValueError("Missing decision or reason")
    return decisions


def triplets(sheet, refs, record=None):
    if len({r["sample_id"] for r in sheet["items"]}) != len(sheet["items"]):
        raise ValueError("Duplicate sample ID")
    roots = read(CONFIG)["heldout_provisions"]
    labels = {} if record is None else human_labels(sheet, record)
    result = []
    for r in sheet["items"]:
        v = r["candidate"]["version_id"]
        for vid in [v, *r["source_version_ids"]]:
            parts = sheet["extracts"].get(vid)
            if (
                is_heldout(vid, roots)
                or not parts
                or any(not c["chunk_id"].startswith(vid + "_") for c in parts)
            ):
                raise ValueError("Held-out or mismatched extract")
        if "chunk_id" in r["candidate"] and r["candidate"]["chunk_id"] not in {
            c["chunk_id"] for c in sheet["extracts"][v]
        }:
            raise ValueError("Candidate chunk mismatch")
        if exclusions(r, refs)(v) or r["ai_status"] not in {"ambiguous", "likely_negative"}:
            raise ValueError("Unsafe candidate")
        label = labels.get(r["sample_id"])
        confirmed = bool(label and label["decision"] in {"wrong_subject", "wrong_contract"})
        status = "quarantined" if r["duplicate_flags"] else "pending_human"
        if label:
            status = "confirmed_negative" if confirmed else label["decision"]
        result.append(
            dict(
                **r,
                review_status=status,
                reviewer=record["reviewer"] if label else None,
                human_review=label,
                annotator="Codex",
                teacher_model_revision=None,
                prompt_version="d27-source-anchored-v1",
                seed=None,
                generation_config={
                    "mode": "source_anchored",
                    "encoder": MODEL,
                    "top_per_list": 50,
                    "rrf_k": 60,
                },
                validation_scores={"rrf": r["candidate"]["rrf"]},
                training_enabled=False,
                confirmed_negative_version_ids=[v] if confirmed else [],
                chunk_ids={
                    e: [x["chunk_id"] for x in sheet["extracts"][e]]
                    for e in [*r["source_version_ids"], v]
                },
            )
        )
    return result


def batch_mask(rows, refs):
    """Per-query allowlist. Never borrow labels from another query in the batch."""
    columns = sorted(
        {vid for r in rows for vid in [*r["source_version_ids"], r["candidate"]["version_id"]]}
    )
    reasons = Counter()
    mask = {}
    for r in rows:
        candidate = r["candidate"]["version_id"]
        allowed = r["confirmed_negative_version_ids"]
        blocked = exclusions(r, refs)
        if r["sample_id"] in mask:
            raise ValueError("Duplicate batch sample ID")
        confirmed = r["review_status"] == "confirmed_negative"
        if allowed != ([candidate] if confirmed else []) or (
            confirmed
            and (
                blocked(candidate)
                or r["duplicate_flags"]
                or not r.get("reviewer")
                or (r.get("human_review") or {}).get("decision")
                not in {"wrong_subject", "wrong_contract"}
            )
        ):
            raise ValueError("Invalid negative allowlist")
        mask[r["sample_id"]] = [v in allowed for v in columns]
        for other in rows:
            if other is r:
                continue
            for v in [*other["source_version_ids"], other["candidate"]["version_id"]]:
                reasons[blocked(v) or ("own_confirmed" if v in allowed else "unlabeled")] += 1
    return dict(columns=columns, negative_mask=mask, cross_query_counts=dict(reasons))


def summarize(rows):
    return dict(
        n=len(rows),
        multi=sum(r["evidence_cardinality"] == "multi" for r in rows),
        alternatives=sum(len(r["acceptable_alternative_evidence_sets"]) for r in rows),
        groups=len({r["scenario_group_id"] for r in rows}),
        ai=dict(Counter(r["ai_status"] for r in rows)),
        status=dict(Counter(r["review_status"] for r in rows)),
    )


def export(sheet, packet, stats, refs, record=None):
    rows = triplets(sheet, refs, record)
    clean = [r for r in rows if not r["duplicate_flags"]]
    mask = batch_mask(clean, refs)
    report = dict(
        **stats,
        sheet_sha256=digest(sheet),
        all=summarize(rows),
        screened=summarize(clean),
        by_topic={
            t: summarize([r for r in rows if r["topic"] == t])
            for t in sorted({r["topic"] for r in rows})
        },
        flags=dict(Counter(f for r in rows for f in r["duplicate_flags"])),
        cross_query_counts=mask["cross_query_counts"],
        gate_b="closed",
        training_enabled=False,
    )
    folder = WORK / ("draft" if record is None else "human/" + digest(record)[:16])
    folder.mkdir(exist_ok=True, parents=True)
    freeze(folder / "audit.json", report)
    freeze(folder / "sheet.json", sheet)
    freeze(folder / "initial_shortlists.json", packet)
    freeze(folder / "batch_mask.json", mask)
    if record is not None:
        freeze(folder / "decisions.json", record)
    else:
        template = Path(__file__).with_name("review_d27.html").read_text(encoding="utf8")
        fields = (
            "sample_id",
            "topic",
            "query_text",
            "required_evidence_sets",
            "supporting_version_ids",
            "candidate",
        )
        visible = {
            v
            for r in cohort(sheet)
            for v in [*r["source_version_ids"], r["candidate"]["version_id"]]
        }
        data = dict(
            sheet_sha256=digest(sheet),
            items=[{k: r[k] for k in fields} for r in cohort(sheet)],
            extracts={v: sheet["extracts"][v] for v in sorted(visible)},
        )
        html = template.replace(
            "__PACKET__", json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
        )
        (folder / "review.html").write_text(html, encoding="utf8")
    for name, subset in [
        ("retriever_triplets", rows),
        ("confirmed_only", [r for r in clean if r["confirmed_negative_version_ids"]]),
    ]:
        content = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in subset)
        (folder / (name + ".jsonl")).write_text(content, encoding="utf8", newline="\n")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--human-review", type=Path)
    args = cli.parse_args()
    report = export(*mine(), record=read_review(args.human_review) if args.human_review else None)
    print(json.dumps(report, indent=2, ensure_ascii=False))
