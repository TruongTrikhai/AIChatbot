"""Pre-training diagnostics. All outputs stay in quarantine or pending human review."""

from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path

from src.training import sft_pilot_d31 as d
from src.training import sft_recovery as prev
from src.training import sft_scenarios as sc
from src.training import sft_expansion as exp
from src.training.sft_expansion import ROOT, articles, dev_versions, teacher_articles
from src.training.teacher_pilot import read, freeze, digest
from src.training.sft_pilot_d31 import check
from src.training.sft_validation_d31 import cached
from src.training.eval_data import load_dev
from src.utils.split_audit import key


def question(r):
    return json.loads(r["messages"][1]["content"])["cau_hoi"]


def legacy():
    _, parts = sc.prior()
    ids = read(prev.ROOT / "v1/strict_ids.json")
    check(
        digest(ids) == read(Path("docs/sft_sensitivity.json"))["ids_sha256"], "Changed strict list"
    )
    strict = [r for part in parts.values() for r in part if r["sample_id"] in ids]
    check(len(strict) == len(set(ids)) == 475, "Missing strict row")
    report = read(Path("docs/sft_scenarios.json"))
    scenarios = []
    for name in ("draft_train", "draft_val"):
        raw = d.checked(sc.ROOT / "v1" / (name + ".jsonl"), report["jsonl_sha256"][name])
        scenarios.extend(map(json.loads, raw.splitlines()))
    return strict, scenarios


def overlap(strict, dev):
    matches = []
    for r in strict:
        versions = set(r["source_version_ids"])
        related = [x for x in dev if articles(versions) & articles(dev_versions(x))]
        if not related:
            continue
        answer = key(r["messages"][-1]["content"].split("\n", 1)[1])
        shared = versions & set().union(*(dev_versions(x) for x in related))
        matches.append(
            dict(
                sample_id=r["sample_id"],
                action=r["expected_action"],
                version=bool(shared),
                cited=bool(set(r["cited_version_ids"]) & shared),
                same_question=any(key(question(r)) == key(x["query_text"]) for x in related),
                same_answer=any(answer == key(x["reference_answer"] or "") for x in related),
                dev_ids=[x["sample_id"] for x in related],
            )
        )
    return matches


def audit_legacy():
    strict, scenarios = legacy()
    dev = load_dev()
    matches = overlap(strict, dev)
    blocked = {m["sample_id"] for m in matches}
    teacher = teacher_articles()
    keep = [
        r
        for r in strict
        if r["sample_id"] not in blocked and not articles(r["source_version_ids"]) & teacher
    ]
    # Residual lookup-only control. Cap abstentions at 15% of this diagnostic.
    core = [r for r in keep if r["expected_action"] != "abstain"]
    for kind in ("inactive", "missing"):
        pool = sorted((r for r in keep if r["kind"] == kind), key=lambda r: r["sample_id"])
        core += pool[: int(0.15 / 0.85 * sum(r["expected_action"] != "abstain" for r in keep)) // 2]
    freeze(ROOT / "dev_overlap.json", matches)
    freeze(ROOT / "lookup_control_ids.json", sorted(r["sample_id"] for r in core))
    report = dict(
        total=len(strict),
        shared_article=len(matches),
        **{
            k: sum(m[k] for m in matches)
            for k in ("version", "cited", "same_question", "same_answer")
        },
        shared_teacher=sum(bool(articles(r["source_version_ids"]) & teacher) for r in strict),
        remaining=len(keep),
        lookup_control=dict(Counter(r["expected_action"] for r in core)),
        control_sha256=digest(sorted(r["sample_id"] for r in core)),
        training_allowed=False,
    )
    return report


def assemble(plan, parsed, calc):
    import re

    cases = []
    groups = {g["group"]: g for g in plan["rows"]}
    for g, values in zip(plan["rows"], parsed, strict=True):
        _, topic, qa, aa, qb, ab, qab, qpartial, ask = values
        a, b = g["ids"]
        for kind, q, response, claims in [
            ("one", qa, aa, [(a, aa)]),
            ("two", qb, ab, [(b, ab)]),
            ("both", qab, aa + " " + ab, [(a, aa), (b, ab)]),
            ("partial", qpartial, ask, []),
        ]:
            cases.append(
                dict(
                    group=g["group"],
                    topic=topic,
                    query_text=q,
                    kind=kind,
                    context=[a, b] if int(digest(q)[0], 16) % 2 else [b, a],
                    claims=claims,
                    text=response,
                    split=g["split"],
                    applicable_date=d.DAY.isoformat(),
                )
            )
    contrasts = exp.ts.previous.groups(Path("configs/sft_contrasts.tsv"))
    for row in contrasts:
        kind = row["kind"]
        g = groups.get(row["group"])
        check(
            (kind == "outside" and g is None)
            or (kind in {"inactive", "missing"} and g and g["split"] == "train"),
            "Invalid contrast group",
        )
        q = row["query"]
        when = d.DAY
        if kind == "inactive":
            day, month, year = map(int, re.search(r"(\d{2})/(\d{2})/(\d{4})", q).groups())
            when = date(year, month, day)
        cases.append(
            dict(
                group=row["group"],
                topic=row["group"],
                query_text=q,
                kind=kind,
                context=g["ids"] if g else [],
                claims=[],
                text=row["response"],
                split="train",
                applicable_date=when.isoformat(),
            )
        )
    for category, years, q in [
        (
            "normal",
            9,
            "Năm nay tôi làm đủ 12 tháng ở điều kiện bình thường, gắn bó tròn 9 năm với xưởng. Sổ phép sẽ ghi nhận mấy ngày?",
        ),
        (
            "hazardous",
            5,
            "Thợ làm công việc nặng nhọc độc hại đã đủ 5 năm ở nhà máy, cả năm 12 tháng đều tính nghỉ phép. Tính số ngày được nghỉ.",
        ),
        (
            "especially_hazardous",
            19,
            "Tôi tròn 19 năm làm việc cho một công ty ở vị trí đặc biệt nặng nhọc, độc hại, nguy hiểm. Đủ 12 tháng tính phép năm nay thì được nghỉ mấy ngày?",
        ),
        (
            "minor_or_disabled",
            11,
            "Nhân viên khuyết tật làm việc ở điều kiện bình thường liên tục 11 năm tại cùng doanh nghiệp có mấy ngày nghỉ năm nếu đủ 12 tháng được tính?",
        ),
        (
            "normal",
            20,
            "Tính số ngày nghỉ hằng năm của nhân viên văn phòng làm việc điều kiện bình thường tại một đơn vị từ đủ 20 năm tròn, kỳ này đủ 12 tháng.",
        ),
    ]:
        facts = dict(credited_months=12, category=category, completed_years=years)
        result = calc.calculate("annual_leave", d.Facts(**facts), d.DAY, query_date=d.DAY)
        cases.append(
            dict(
                group="leave",
                topic="leave",
                query_text=q,
                kind="rule",
                split="train",
                applicable_date=d.DAY.isoformat(),
                context=[s.chunk_id for s in result.basis],
                claims=[],
                facts=facts,
                tool=d.tool_output(result),
                text=d.calculation_text(result),
            )
        )
    check(len({key(c["query_text"]) for c in cases}) == len(cases) == 195, "Unexpected pilot size")
    return cases


def compute(cases, chunks):
    pairs = sorted(
        {p for c in cases for p in sc.ablations(c, chunks)}
        | {(chunks[k]["verbatim_text"], t) for c in cases for k, t in c["claims"]}
    )
    print("NLI", len(pairs), flush=True)
    raw, nli = cached(ROOT, "nli", pairs, day="D32")
    scores = {p: d.aggregate_nli_scores([d.softmax3(v)]) for p, v in zip(pairs, raw, strict=True)}
    controls = prev.controls() + [c["question"] for c in exp.ts.prepare(exp.ts.TRANSFER)["cases"]]
    controls.extend(r["query_text"] for r in load_dev())
    controls.extend(question(r) for subset in legacy() for r in subset)
    qs = [c["query_text"] for c in cases] + list(dict.fromkeys(controls))
    print("BGE", len(qs), flush=True)
    raw, bge = cached(ROOT, "bge", qs, day="D32")
    vectors = d.mining.valid_vectors(raw, len(qs))
    hits, links = prev.leakage(cases, qs, vectors)
    return scores, hits, links, [nli, bge]


def mask_check(rows):
    from tokenizers import Tokenizer

    tok = Tokenizer.from_buffer(
        d.checked(Path("outputs/day10/qwen/tokenizer.json"), d.TOKENIZERS["qwen"][2])
    )
    tok.no_padding()
    tok.no_truncation()
    sizes = []
    targets = 0
    for row in rows:
        messages = row["messages"]
        prefix = (
            "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages[:-1])
            + "<|im_start|>assistant\n"
        )
        text = messages[-1]["content"]
        ids = tok.encode(prefix + text + "<|im_end|>\n", add_special_tokens=False).ids
        start = tok.encode(prefix, add_special_tokens=False).ids
        check(ids[: len(start)] == start, "Prompt changed")
        span = ids[len(start) :]
        eos = tok.token_to_id("<|im_end|>")
        check(
            span.count(eos) == 1
            and tok.decode(span[: span.index(eos)], skip_special_tokens=False) == text,
            "Invalid supervision span",
        )
        check(
            row["token_counts"] == dict(total=len(ids), completion=span.index(eos) + 1),
            "Token count mismatch",
        )
        targets += span.index(eos) + 1
        sizes.append(len(ids))
    return dict(
        checked=len(rows), max_tokens=max(sizes), supervised=targets, masked=sum(sizes) - targets
    )


def flags_for(cases, chunks, hits, links):
    dev = articles(v for r in load_dev() for v in dev_versions(r))
    protected = dev | teacher_articles()
    flags = defaultdict(set)
    for i, c in enumerate(cases):
        flags[c["group"]].update(hits.get(i, ()))
        if articles(chunks[k]["version_id"] for k in c["context"]) & protected:
            flags[c["group"]].add("protected_article")
    for i, j in links:
        for a, b in ((i, j), (j, i)):
            if a in hits:
                flags[cases[b]["group"]].add("control_neighbour")
    return [
        dict(
            scenario_group_id=c["group"],
            paraphrase_family_id=c["group"],
            direct_flags=sorted(hits.get(i, ())),
            duplicate_flags=sorted(flags[c["group"]]),
        )
        for i, c in enumerate(cases)
    ]


def check_split(rows, links):
    val = {i for i, r in enumerate(rows) if r["split"] == "val"}
    train = {i for i, r in enumerate(rows) if r["split"] == "train" and not r["failures"]}
    check(val and train and len({r["sample_id"] for r in rows}) == len(rows), "Incomplete pilot")
    check(
        all(
            r["training_allowed"] is False
            and r["review_status"] == "pending_human"
            and r["sample_id"] == digest(r["messages"])[:20]
            for r in rows
        ),
        "Changed status or content",
    )
    check(
        not any(i in train and j in train | val or j in train and i in val for i, j in links),
        "Similarity conflict",
    )

    def keys(idx):
        return set().union(*(sc.source_keys(rows[i]) for i in idx))

    check(not keys(val) & keys(train), "Cross-split reuse")
    return dict(
        val_locked=len(val),
        train_unflagged=len(train),
        cross_pairs=len(train) * len(val),
        cross_alerts=0,
        within_val_links=sum(i in val and j in val for i, j in links),
    )


def report(cases, chunks, calc, scores, hits, links, runs):
    cfg = prev.config("bounded_scenario_pilot")
    cfg["prompt_version"] = "d335-v1"
    cfg["generation_config"].update(
        design=digest(read(ROOT / "design.json")),
        writer=digest(read(ROOT / "authored.json")),
        cases=digest(cases),
    )
    flags = flags_for(cases, chunks, hits, links)
    rows = d.records(cases, chunks, calc, scores, flags, cfg, prev.counter())
    limits = prev.thresholds()
    for r, c in zip(rows, cases, strict=True):
        r["split"] = c["split"]
        if c["kind"] in {"one", "two", "both", "partial"}:
            r.update(author="Gemini", teacher_model_revision=exp.MODEL)
        if c["claims"]:
            tests = [
                dict(input_sha256=digest(p), verdict=d.classify_scores(scores[p], limits))
                for p in sc.ablations(c, chunks)
            ]
            r["ablations"] = tests
            r["validation_scores"].update(
                numbers=all(
                    sc.numeric_support(t, chunks[k]["verbatim_text"]) for k, t in c["claims"]
                ),
                source_removed=bool(tests) and all(t["verdict"] != "supported" for t in tests),
                answer_hidden=all(key(t) not in key(c["query_text"]) for _, t in c["claims"]),
            )
        r["required_evidence_sets"] = [r["cited_version_ids"]] if r["cited_version_ids"] else []
        r["acceptable_alternative_evidence_sets"] = []
    valkeys = set().union(*(sc.source_keys(r) for r in rows if r["split"] == "val"))
    blocked = set()
    for i, r in enumerate(rows):
        if r["split"] == "val" or any(v is False for v in r["validation_scores"].values()):
            blocked.add(i)
        elif valkeys & sc.source_keys(r):
            r["duplicate_flags"].append("validation_overlap")
            blocked.add(i)
    for i, j in links:
        for a, b in ((i, j), (j, i)):
            if rows[a]["split"] == "val" and rows[b]["split"] == "train":
                rows[b]["duplicate_flags"].append("validation_similarity")
                blocked.add(b)
    # Prefer a two-source question over reusing the same response in separate singles.
    used = set()
    for i in sorted(
        set(range(len(rows))) - blocked,
        key=lambda i: (cases[i]["kind"] != "both", rows[i]["sample_id"]),
    ):
        ids = set(rows[i]["cited_version_ids"])
        if ids & used:
            rows[i]["duplicate_flags"].append("reused_claim")
            blocked.add(i)
        used.update(ids)
    initial = blocked.copy()
    prev.suppress(blocked, links, rows)
    for i, r in enumerate(rows):
        if i in blocked - initial:
            r["duplicate_flags"].append("similar_draft")
        r["duplicate_flags"] = sorted(set(r["duplicate_flags"]))
        r["validation_scores"]["duplicate_screen"] = not r["duplicate_flags"]
        r["failures"] = sorted(k for k, v in r["validation_scores"].items() if v is False)
        r["disposition"] = "quarantine" if r["failures"] else "await_review"
    audit = check_split(rows, links)
    val = [r for r in rows if r["split"] == "val"]
    train = [r for r in rows if r["split"] == "train"]
    ready = [r for r in train if not r["failures"]]
    held = [r for r in train if r["failures"]]
    files = dict(validation_all=val, train_review=ready, train_held=held)
    stats = dict(
        gate_c="pilot_only",
        human_approved=0,
        training_allowed=False,
        hf_upload=False,
        pilot=prev.quality(rows),
        split=audit,
        legacy=audit_legacy(),
        masks=mask_check(rows),
        val_lock_sha256=digest(read(ROOT / "validation_lock.json")),
        runs=runs,
        files={
            name: dict(
                **prev.quality(items),
                actions=dict(Counter(r["expected_action"] for r in items)),
                kinds=dict(Counter(r["kind"] for r in items)),
                groups=len({r["template_group"] for r in items}),
                sha256=d.save_rows(ROOT / (name + ".jsonl"), items),
            )
            for name, items in files.items()
        },
    )
    for name, items in files.items():
        prev.view(items, name, folder=ROOT)
    freeze(ROOT / "report.json", stats)
    freeze(Path("docs/sft_readiness.json"), stats)
    return stats["split"], stats["masks"], stats["files"]["train_review"]["kinds"]


def run():
    plan = exp.design()
    freeze(ROOT / "design.json", plan)
    authored = exp.write(plan)
    chunks, _, calc = d.environment()
    calc.gate.graph.urls = sc.portals(chunks.values())
    cases = assemble(plan, authored, calc)
    freeze(ROOT / "cases.json", json.loads(json.dumps(cases)))
    scores, hits, links, runs = compute(cases, chunks)
    print("Screened", len(hits), len(links), flush=True)
    return report(cases, chunks, calc, scores, hits, links, runs)


if __name__ == "__main__":
    print(run())
