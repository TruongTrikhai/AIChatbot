"""D31. Assemble and screen draft ChatML examples without granting training approval."""

from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import random


from src.ingestion.corpus import CORPUS, GRAPH_HASH, TOKENIZERS, checked
from src.ingestion.dated_references import DatedGraph
from src.rag.calculator import Calculator
from src.rag.l4 import L4Gate
from src.rag.query_router import Facts
from src.rag.semantic import Thresholds, aggregate_nli_scores, classify_scores, softmax3
from src.rag.verifier import Citation, Claim
from src.training import retriever_mining as mining
from src.training.sft_validation_d31 import cached
from src.training.teacher_pilot import SPEC, digest, extract_sources, freeze, read
from src.utils.check_holdout import CONFIG, is_heldout
from src.utils.freeze_splits import verify_inputs
from src.utils.full_generation_d25 import context_entries

ROOT = Path("outputs/day31")
SEEDS = Path("configs/sft_pilot_d31.tsv")
DAY = date(2026, 12, 22)
SEED = 20261222
VERSION = "d31-v1"
GRAPH = Path("data/processed/backlog/reference_graph.json")
SYSTEM = """Bạn hỗ trợ tra cứu lao động, việc làm và bảo hiểm Việt Nam.
Dùng ngày sự kiện nếu có, nếu không dùng ngày hỏi. Chỉ dùng trích đoạn có hiệu lực và dữ kiện đã cho.
Dòng đầu chỉ ghi một mã hành động.
answer khi đủ căn cứ, clarify khi cần hỏi lại dữ kiện cá nhân, abstain khi thiếu nguồn đúng thời điểm,
out_of_scope khi ngoài lĩnh vực, escalate khi cần người có chuyên môn phân xử chứng cứ.
Với calculate, chỉ trình bày kết quả và công thức từ công cụ tính đã cung cấp.
Dòng tiếp theo trả lời bằng tiếng Việt, đủ điều kiện liên quan, tối đa 65 từ."""
ACTIONS = {
    "one": "answer",
    "two": "answer",
    "both": "answer",
    "partial": "clarify",
    "missing": "abstain",
    "inactive": "abstain",
    "outside": "out_of_scope",
    "dispute": "escalate",
    "rule": "calculate",
}
LEAVE = [
    (
        "normal",
        4,
        "Công việc của tôi thuộc điều kiện bình thường, đã đủ 4 năm ở cùng công ty. Với 12 tháng được tính năm nay tôi có bao nhiêu ngày phép năm?",
    ),
    (
        "hazardous",
        10,
        "Làm nghề nặng nhọc, độc hại, nguy hiểm, tôi đã đủ 10 năm cho một chủ sử dụng. Tính số ngày nghỉ hằng năm cho đủ 12 tháng được tính.",
    ),
    (
        "especially_hazardous",
        15,
        "Tính phép năm cho công việc đặc biệt nặng nhọc, độc hại, nguy hiểm, có đủ 12 tháng được tính và tròn 15 năm làm cho cùng doanh nghiệp.",
    ),
    (
        "minor_or_disabled",
        5,
        "Tôi là người lao động khuyết tật làm việc trong điều kiện bình thường, vừa đủ 5 năm với cùng đơn vị. Cả 12 tháng đều được tính, phép năm là bao nhiêu ngày?",
    ),
]


def check(value, message):
    if not value:
        raise ValueError(message)


def environment():
    snap = verify_inputs()
    d30 = read(Path("docs/generator_gate_d30.json"))
    d26 = read(Path("docs/teacher_pilot.json"))
    check(
        d30["frozen_selection"]["dev_sha256"] == snap["splits"]["dev"]["sha256"]
        and d30["lock"]["outputs_sha256"]
        == "a2e463d42fcd1c23a8f1fc7cfd3afdff55fb3b07ab63cb2c1f7cfedfce91eace"
        and d30["review"]["fresh"] == 213
        and not d26["full_generation"],
        "Revisit pilot decision",
    )
    checked(GRAPH, GRAPH_HASH)
    chunks = {
        r["chunk_id"]: r
        for r in map(json.loads, checked(CORPUS, snap["source"]["corpus_sha256"]).splitlines())
    }
    gate = L4Gate(DatedGraph.load(GRAPH))
    return chunks, gate, Calculator(chunks, gate=gate)


def inputs():
    groups = mining.table(SEEDS)
    keys = [g[k] for g in groups for k in ("first", "second")]
    old = {g[k] for g in mining.table(mining.SCENARIOS) for k in ("first", "second")}
    check(
        len(groups) == 26 and len(set(keys)) == 52 and not old.intersection(keys),
        "Expected 26 new source pairs",
    )
    check(all(all(s and s.strip() for s in g.values()) for g in groups), "Missing synthetic field")
    sources = extract_sources({"as_of": DAY.isoformat()}, set(keys))
    return groups, sources


def make_cases(groups, sources, calc):
    cases = []
    rng = random.Random(SEED)
    for i, g in enumerate(groups):
        a, b = [sources[g[key]]["chunk_id"] for key in ("first", "second")]

        def add(kind, question, response, context, claims=(), when=DAY):
            ordered = list(context)
            rng.shuffle(ordered)
            cases.append(
                dict(
                    group=f"d31-{i+1:02}",
                    topic=g["topic"],
                    kind=kind,
                    query_text=question,
                    text=response,
                    context=ordered,
                    claims=list(claims),
                    applicable_date=when.isoformat(),
                )
            )

        one, two = (a, g["a1"]), (b, g["a2"])
        add("one", g["q1"], g["a1"], [a, b], [one])
        add("two", g["q2"], g["a2"], [a, b], [two])
        add("both", g["both"], g["a1"] + " " + g["a2"], [a, b], [one, two])
        add("partial", g["partial"], g["ask"], [a, b])
        tag = g["first"][0]
        if tag == "L":
            add("missing", g["unsupported"], g["stop"], [a, b])
        else:
            when = date(2025, 6, 30) if tag == "S" else date(2025, 12, 31)
            add(
                "inactive",
                f"Ngày {when:%d/%m/%Y}. " + g["unsupported"],
                g["stop"],
                [a, b],
                when=when,
            )
        add("dispute" if i % 2 == 0 else "outside", g["other"], g["redirect"], [])
    for category, years, query in LEAVE:
        facts = dict(credited_months=12, category=category, completed_years=years)
        result = calc.calculate("annual_leave", Facts(**facts), DAY)
        cases.append(
            dict(
                group="d31-leave",
                topic="leave",
                kind="rule",
                query_text=query,
                applicable_date=DAY.isoformat(),
                context=[c.chunk_id for c in result.basis],
                claims=[],
                facts=facts,
                tool=tool_output(result),
                text=calculation_text(result),
            )
        )
    check(len({mining.key(x["query_text"]) for x in cases}) == len(cases), "Duplicate question")
    return cases


def tool_output(result):
    return {k: getattr(result, k) for k in ("rule_id", "rule_version", "formula", "result", "unit")}


def calculation_text(result):
    return result.explanation.split("\n")[0] + " " + result.formula + ". " + result.notes[0]


def chat(case, chunks):
    # Deliberately stale contexts are rendered as of collection, checked at event time.
    context = context_entries(case["context"], chunks, DAY)
    payload = dict(ngay_hoi=DAY.isoformat(), cau_hoi=case["query_text"], can_cu=context)
    if "tool" in case:
        payload["calculator"] = case["tool"]
    return [
        dict(role="system", content=SYSTEM),
        dict(role="user", content=json.dumps(payload, ensure_ascii=False, sort_keys=True)),
        dict(role="assistant", content=ACTIONS[case["kind"]] + "\n" + case["text"]),
    ]


def score_inputs(cases, chunks):
    pairs = sorted(
        {(chunks[cid]["verbatim_text"], text) for c in cases for cid, text in c["claims"]}
    )
    questions = [c["query_text"] for c in cases] + mining.questions(mining.table(mining.SEEDS))
    return pairs, questions


def score(cases, chunks):
    # Preserve the original 124-example run. Only score new examples on GPU.
    first = [c for c in cases if c["group"] <= "d31-20" or c["kind"] == "rule"]
    extra = [c for c in cases if c["group"] > "d31-20" and c["kind"] != "rule"]
    meta = []
    scores = {}
    embedding = {}
    for i, cohort in enumerate((first, extra)):
        pairs, qs = score_inputs(cohort, chunks)
        if i:
            qs = qs[: len(cohort)]
        raw, nli = cached(ROOT, "nli", pairs)
        scores.update(
            {p: aggregate_nli_scores([softmax3(row)]) for p, row in zip(pairs, raw, strict=True)}
        )
        raw, bge = cached(ROOT, "bge", qs)
        embedding.update(zip(qs, raw, strict=True))
        meta.extend([nli, bge])
    _, questions = score_inputs(cases, chunks)
    vectors = mining.valid_vectors([embedding[q] for q in questions], len(questions))
    flags = [
        dict(
            sample_id=c["group"] + "-" + str(i),
            query_text=c["query_text"],
            source_version_ids=[chunks[k]["version_id"] for k in c["context"]],
        )
        for i, c in enumerate(cases)
    ]
    direct = mining.screen(flags, questions, vectors)
    for f, d in zip(flags, direct, strict=True):
        f["direct_flags"] = sorted(d)
        check(d.issubset(f["duplicate_flags"]), "Inconsistent exclusion")
    return scores, flags, meta


def validate(case, messages, chunks, calc, roots, scores, thresholds, count):
    action = ACTIONS[case["kind"]]
    text = case["text"]
    expected = chat(case, chunks)
    check(
        messages == expected and not any("<|" in m["content"] for m in messages),
        "Unexpected ChatML",
    )
    prompt = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
    generated = count(messages[-1]["content"]) + 1
    sizes = dict(total=count(prompt), completion=generated)
    retrieved = {k: chunks[k] for k in case["context"]}
    when = date.fromisoformat(case["applicable_date"])
    ids = [r["version_id"] for r in retrieved.values()]
    check(not any(is_heldout(v, roots) for v in ids), "Held-out context")
    verifier = calc.verifier
    reasons = [verifier._temporal(r, when) for r in retrieved.values()]
    historical = case["kind"] == "inactive"
    check(
        bool(ids) == (case["kind"] not in {"outside", "dispute"}),
        "Unexpected empty or extra context",
    )
    if historical:
        check(when < DAY and when.strftime("%d/%m/%Y") in case["query_text"], "Event date mismatch")
    else:
        check(when == DAY, "Unexpected event date")
    dates = (
        (bool(reasons) and all(r == "inactive_version" for r in reasons))
        if historical
        else not any(reasons)
    )
    shape = (
        text.strip() == text
        and 0 < len(text.split()) <= 65
        and "\n" not in text
        and (action != "clarify" or text.endswith("?"))
    )
    gates = dict(
        chatml=shape,
        budget=generated <= 192 and sizes["total"] <= 4096,
        temporal=dates if ids else None,
    )
    citations = []
    details = []
    if action == "answer":
        claims = case["claims"]
        check(
            len(claims) == (2 if case["kind"] == "both" else 1)
            and len({cid for cid, _ in claims}) == len(claims)
            and " ".join(t for _, t in claims) == text,
            "Missing or unbound claim",
        )
        for cid, hyp in claims:
            row = chunks[cid]
            vid = row["version_id"]
            cite = Citation(
                chunk_id=cid, doc_number=row["doc_number"], quote=row["verbatim_text"].strip()
            )
            claim = Claim(
                claim_id=cid, claim_text=hyp, evidence_version_ids=(vid,), citations=(cite,)
            )
            prob = scores[row["verbatim_text"], hyp]
            semantic = classify_scores(prob, thresholds)
            result = verifier.check(
                claim,
                retrieved,
                when,
                question=case["query_text"],
                judge=lambda *_args, v=semantic: v,
            )
            details.append(
                dict(
                    claim=hyp,
                    version_id=vid,
                    chunk_id=cid,
                    scores=prob,
                    verdict=result.verdict,
                    reason=result.reason_code,
                    level=result.level,
                )
            )
            citations.append(vid)
        gates.update(
            citation=all(r["level"] != "L1" for r in details),
            nli=all(r["verdict"] == "supported" for r in details),
        )
    elif action == "calculate":
        answer = calc.calculate("annual_leave", Facts(**case["facts"]), when, query_date=DAY)
        citations = list(answer.legal_basis_ids)
        gates.update(
            citation=set(retrieved) == {c.chunk_id for c in answer.basis},
            calculator=case["tool"] == tool_output(answer) and text == calculation_text(answer),
        )
    else:
        check(not case["claims"] and "tool" not in case, "Unexpected claim in stop response")
    graph = None
    if citations:
        result = calc.gate.review_evidence(
            citations,
            {r["version_id"]: r["verbatim_text"] for r in retrieved.values()},
            when,
            question=case["query_text"],
            claim_text=text,
            target_text=lambda v: " ".join(r["verbatim_text"] for r in calc.by_version.get(v, ())),
        )
        graph = dict(
            reason=result.reason_code,
            edges=result.edges_checked,
            obligations=len(result.conditions),
        )
        gates["graph"] = result.ok
    return gates, dict(token_counts=sizes, claims=details, graph=graph, cited_version_ids=citations)


def records(cases, chunks, calc, scores, flags, config, count):
    thresholds = Thresholds(**config["nli_thresholds"])
    roots = read(CONFIG)["heldout_provisions"]
    rows = []
    for c, flag in zip(cases, flags, strict=True):
        messages = chat(c, chunks)
        gates, info = validate(c, messages, chunks, calc, roots, scores, thresholds, count)
        gates["duplicate_screen"] = not flag["duplicate_flags"]
        errors = sorted(k for k, v in gates.items() if v is False)
        sources = [
            {
                k: chunks[cid][k]
                for k in (
                    "version_id",
                    "chunk_id",
                    "content_hash",
                    "source_url",
                    "valid_from",
                    "valid_to",
                    "last_verified_at",
                )
            }
            for cid in c["context"]
        ]
        rows.append(
            dict(
                sample_id=digest(messages)[:20],
                messages=messages,
                scenario_group_id=flag["scenario_group_id"],
                paraphrase_family_id=flag["paraphrase_family_id"],
                template_group=c["group"],
                topic=c["topic"],
                kind=c["kind"],
                expected_action=ACTIONS[c["kind"]],
                difficulty="single"
                if c["kind"] in ("one", "two")
                else "multi"
                if c["kind"] == "both"
                else c["kind"],
                applicable_date=c["applicable_date"],
                sources=sources,
                source_version_ids=[s["version_id"] for s in sources],
                calculator_inputs=c.get("facts"),
                duplicate_flags=flag["duplicate_flags"],
                direct_flags=flag["direct_flags"],
                validation_scores=gates,
                **info,
                **config,
                failures=errors,
                review_status="pending_human",
                training_allowed=False,
                disposition="quarantine" if errors else "await_review",
            )
        )
    return rows


def summary(rows, config, meta):
    check(len(rows) == 160 and len({x["sample_id"] for x in rows}) == len(rows), "Incomplete pilot")
    check(
        all(x["review_status"] == "pending_human" and x["training_allowed"] is False for x in rows),
        "Unexpected release",
    )
    names = sorted({k for r in rows for k in r["validation_scores"]})

    def rate(values):
        eligible = [v for v in values if v is not None]
        ok = sum(eligible)
        return dict(passed=ok, n=len(eligible), rate=ok / len(eligible) if eligible else None)

    gates = {k: rate(r["validation_scores"].get(k) for r in rows) for k in names}
    available = [r for r in rows if not r["failures"]]
    claims = {digest(c): c for r in rows for c in r["claims"]}
    check(len(claims) == 52, "Claim count changed")
    return dict(
        day="D31",
        version=VERSION,
        n=len(rows),
        pilot_sha256=digest(rows),
        config=config,
        disposition=dict(Counter(r["disposition"] for r in rows)),
        counts={
            k: dict(Counter(r[k] for r in rows))
            for k in ("topic", "kind", "expected_action", "difficulty")
        },
        by_action={
            a: rate(not r["failures"] for r in rows if r["expected_action"] == a)
            for a in sorted(set(ACTIONS.values()))
        },
        gates=gates,
        all_automatic=rate(not r["failures"] for r in rows),
        before_duplicate_screen=rate(not (set(r["failures"]) - {"duplicate_screen"}) for r in rows),
        screening=dict(
            direct=sum(bool(r["direct_flags"]) for r in rows),
            indirect=sum(bool(r["duplicate_flags"]) and not r["direct_flags"] for r in rows),
            direct_signals=dict(Counter(s for r in rows for s in r["direct_flags"])),
            groups=len({r["scenario_group_id"] for r in rows}),
            await_review_groups=len({r["scenario_group_id"] for r in available}),
        ),
        claim_verdicts=dict(Counter(c["verdict"] for c in claims.values())),
        graph_reasons=dict(Counter(r["graph"]["reason"] for r in rows if r["graph"])),
        max_tokens={k: max(r["token_counts"][k] for r in rows) for k in ("total", "completion")},
        validation_runs=meta,
        cu_used=0,
        teacher_minimum=read(SPEC)["minimum"],
        teacher_qualified=False,
        human_approved=0,
        full_generation=False,
        training_allowed=False,
        decision="hold_for_review",
    )


def save_rows(path, rows):
    raw = b"".join(
        (json.dumps(r, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()
        for r in rows
    )
    if path.exists():
        check(path.read_bytes() == raw, "Changed pilot JSONL")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(raw)
    return sha256(raw).hexdigest()


def review_packet(rows):
    """A local reading copy, never a source of training approvals."""
    lines = [
        "# Ngày 31 · Phiếu đối chiếu",
        "",
        "Mọi mẫu đều là dự thảo. Đối chiếu câu hỏi, thời điểm, từng ý, điều kiện, tính tự nhiên và mã hành động. Kiểm tra riêng phép tính, nguồn bổ sung và câu gần trùng. Không dùng phiếu này để tự động duyệt.",
        "",
    ]
    for i, r in enumerate(
        sorted(rows, key=lambda r: (r["disposition"], r["kind"], r["sample_id"])), 1
    ):
        request = json.loads(r["messages"][1]["content"])
        lines.extend(
            [
                f'## {i}. {r["sample_id"]} · {r["disposition"]}',
                "",
                request["cau_hoi"],
                "",
                "~~~",
                r["messages"][2]["content"],
                "~~~",
                "",
            ]
        )
        for passage, source in zip(request["can_cu"], r["sources"], strict=True):
            lines.extend(
                [
                    f'[{source["version_id"]}]({source["source_url"]}) · {source["valid_from"]} → {source["valid_to"] or "…"}',
                    "",
                    "> " + " ".join(passage["trich_dan"].split()),
                    "",
                ]
            )
        if "calculator" in request:
            lines.extend([request["calculator"]["formula"], ""])
        lines.extend(
            [
                "~~~",
                json.dumps(
                    {
                        k: r[k]
                        for k in (
                            "failures",
                            "direct_flags",
                            "duplicate_flags",
                            "graph",
                            "scenario_group_id",
                        )
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                "~~~",
                "",
            ]
        )
    path = ROOT / "review.md"
    raw = "\n".join(lines).encode()
    if path.exists():
        check(path.read_bytes() == raw, "Changed review packet")
    else:
        with path.open("xb") as f:
            f.write(raw)


def run():
    from tokenizers import Tokenizer

    chunks, _, calc = environment()
    groups, sources = inputs()
    cases = make_cases(groups, sources, calc)
    tok = Tokenizer.from_buffer(
        checked(Path("outputs/day10/qwen/tokenizer.json"), TOKENIZERS["qwen"][2])
    )
    tok.no_padding()
    tok.no_truncation()

    def count(text):
        return len(tok.encode(text, add_special_tokens=False).ids)

    roots = read(CONFIG)["heldout_provisions"]
    for c in cases:
        chat(c, chunks)
        check(
            not any(is_heldout(chunks[k]["version_id"], roots) for k in c["context"]),
            "Held-out context",
        )
    config = dict(
        teacher_model_revision=None,
        author="Codex",
        generation_config=dict(
            method="authored_pairs_and_d24_rule",
            templates_sha256=digest(groups),
            system_sha256=digest(SYSTEM),
            shuffle_context=True,
        ),
        seed=SEED,
        prompt_version=VERSION,
        generated_on=DAY.isoformat(),
        nli_thresholds=read(Path("docs/verifier_d24.json"))["nli"]["thresholds"],
        corpus_sha256=read(CONFIG)["corpus_sha256"],
        graph_sha256=GRAPH_HASH,
    )
    freeze(ROOT / "inputs.json", dict(config=config, cases_sha256=digest(cases)))
    scores, flags, meta = score(cases, chunks)
    rows = records(cases, chunks, calc, scores, flags, config, count)
    report = summary(rows, config, meta)
    report["jsonl_sha256"] = save_rows(ROOT / "pilot.jsonl", rows)
    for status in ("quarantine", "await_review"):
        save_rows(ROOT / (status + ".jsonl"), [r for r in rows if r["disposition"] == status])
    freeze(ROOT / "report.json", report)
    review_packet(rows)
    return report


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
