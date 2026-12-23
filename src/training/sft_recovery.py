"""Offline SFT draft preparation, leakage audit and review queues. No training release."""

from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import random
import re

from src.training import sft_pilot_d31 as d
from src.training import sft_quality_d32 as old
from src.training import teacher_staged as staged
from src.training.sft_validation_d31 import cached
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read
from src.utils.split_audit import key

ROOT = Path("outputs/sft_recovery")
RATING = Path("configs/sft_recovery.json")
LOOKUP_SYSTEM = d.SYSTEM.replace(
    "clarify khi cần hỏi lại dữ kiện cá nhân", "clarify khi chưa rõ người hỏi muốn trích đoạn nào"
).replace(
    "abstain khi thiếu nguồn đúng thời điểm", "abstain khi thiếu đoạn khớp hoặc đúng thời điểm"
)
MINIMUM = 1500
SEED = 20261223


def original():
    report = read(Path("docs/data_quality_d32.json"))
    data = d.checked(old.ROOT / "revised_drafts.jsonl", report["revised_sha256"])
    rows = list(map(json.loads, data.splitlines()))
    check(
        len(rows) == 160
        and all(
            r["sample_id"] == digest(r["messages"])[:20] and not r["training_allowed"] for r in rows
        ),
        "Unknown drafts",
    )
    return rows


def text(row):
    return " ".join(row["verbatim_text"].split())


def pool(chunks):
    graph = d.DatedGraph.load(d.GRAPH)
    _, body, _ = d.mining.index_sources(list(chunks.values()), graph)
    protected = set()
    for file in (
        d.SEEDS,
        staged.TABLE,
        staged.previous.TABLE,
        staged.base.SCENARIOS,
        Path("configs/teacher_check_d33.tsv"),
    ):
        for a in staged.previous.articles(staged.previous.groups(file)):
            protected.add(staged.base.DOCS[a[0]] + "_D" + a[1:])
    return {
        v: rs[0]
        for v, rs in sorted(body.items())
        if len(rs) == 1 and d.mining.article(v) not in protected
    }


def suitable(s):
    return (
        s["kind"] in ("clause", "point")
        and 8 <= len(text(s).split()) <= 65
        and text(s).endswith((".", ";"))
        and not re.search(r"[|…]|\.\.\.|^.{0,4}Đã bãi bỏ", text(s))
    )


def nli_scores(pairs):
    ordered = sorted(set(pairs))
    raw, meta = cached(ROOT, "nli", ordered, day="D32")
    return {
        p: d.aggregate_nli_scores([d.softmax3(v)]) for p, v in zip(ordered, raw, strict=True)
    }, meta


def thresholds():
    return d.Thresholds(**read(Path("docs/verifier_d24.json"))["nli"]["thresholds"])


def screen_quotes(sources):
    pairs = [(s["verbatim_text"], text(s)) for s in sources.values() if suitable(s)]
    print("NLI pairs", len(pairs), flush=True)
    scores, meta = nli_scores(pairs)
    limits = thresholds()
    print(Counter(d.classify_scores(score, limits) for score in scores.values()), flush=True)
    return scores, meta


def view(rows, name, *, folder=None):
    folder = ROOT if folder is None else folder
    bundle = dict(rows=rows, digest=digest(rows))
    freeze(folder / (name + ".json"), bundle)
    data = json.dumps(bundle, ensure_ascii=False).replace("<", "\\u003c")
    html = Path(old.__file__).with_name("review_d32.html").read_text(encoding="utf8")
    html = html.replace("review_d32.json", f"{name}_marks.json").replace("__PACKET__", data)
    html = html.replace("Ngày 32 · Rà dữ liệu SFT", f"Dự thảo · {name} · {len(rows)} mẫu")
    html = html.replace(
        ' add("h2",q.cau_hoi)',
        ' add("h2",q.cau_hoi)\n if(r.split)add("small",r.split)\n for(const t of r.comparisons||[])add("p","Đối chiếu cùng nhóm · "+t)',
    )
    if name in {"scenarios", "scenario_holds"}:
        html = html.replace(
            " if(q.calculator)",
            """ for(const c of r.claims){
  add("small","Căn cứ đề xuất · "+c.version_id)
  add("p",c.claim)
 }
 if(q.calculator)""",
        )
    (folder / (name + ".html")).write_text(html, encoding="utf8")


def resolve_teacher():
    f = staged.ROOT / "fresh"
    report = read(Path("docs/teacher_staged.json"))
    p = read(f / "locked.json")
    outputs = read(f / "short/outputs.json")
    check(
        digest(p) == report["fresh"]["protocol_sha256"]
        and digest(outputs) == report["fresh"]["after_retry"]["output_sha256"],
        "Changed teacher packet",
    )
    updates = read(RATING)
    decisions = updates["teacher"]
    check(sorted(decisions) == report["fresh"]["manual_queue"], "Review coverage mismatch")
    subset = []
    items = {}
    for c in p["cases"]:
        uid = c["id"]
        if uid not in decisions:
            continue
        code, reason, *change = decisions[uid]
        row = outputs[uid]
        check(
            code == "hold"
            or code == report["blind_check"]["checks"][uid]["blind"] == staged.target(c),
            "Unresolved disagreement",
        )
        if code == "hold":
            for action, q, response in updates["probes"]:
                new = digest(q)[:16]
                subset.append(
                    c
                    | dict(
                        id=new,
                        question=q,
                        prompt=c["prompt"].rsplit("Câu hỏi: ", 1)[0] + "Câu hỏi: " + q,
                    )
                )
                outputs[new] = dict(
                    draft=dict(
                        action={"X": "abstain", "Q": "clarify"}[action], sources="", text=response
                    )
                )
        else:
            subset.append(c)
            if change:
                row["draft"] = row["draft"] | dict(text=change[0])
        items[uid] = dict(code=code, reason=reason, changed=bool(change), human_approved=False)
    check(len(subset) == 6, "Missing proposed examples")
    freeze(ROOT / "teacher_dispositions.json", items)
    staged.human_packet(dict(cases=subset, sources=p["sources"]), outputs, ROOT / "teacher.html")
    file = ROOT / "teacher.html"
    html = (
        file.read_text(encoding="utf8")
        .replace("100 phản hồi ẩn tên", "6 đề xuất sau rà")
        .replace("review_staged.json", "teacher_marks.json")
    )
    bundle = json.loads(html.split('id="packet">')[1].split("</script>")[0])
    freeze(ROOT / "teacher.json", bundle)
    file.write_text(html, encoding="utf8")
    return dict(
        dispositions=digest(items),
        packet=bundle["digest"],
        held=1,
        retained=3,
        expanded=1,
        probes=2,
    )


def counter():
    from tokenizers import Tokenizer

    tok = Tokenizer.from_buffer(
        d.checked(Path("outputs/day10/qwen/tokenizer.json"), d.TOKENIZERS["qwen"][2])
    )
    tok.no_padding()
    tok.no_truncation()
    return lambda t: len(tok.encode(t, add_special_tokens=False).ids)


def config(strategy):
    return dict(
        teacher_model_revision=None,
        author="Codex",
        generation_config=dict(
            method=strategy, system_sha256=digest(d.SYSTEM), rules_sha256=digest(read(RATING))
        ),
        seed=SEED,
        prompt_version="d32-recovery-v1",
        generated_on="2026-12-23",
        nli_thresholds=read(Path("docs/verifier_d24.json"))["nli"]["thresholds"],
        corpus_sha256=read(d.CONFIG)["corpus_sha256"],
        graph_sha256=d.GRAPH_HASH,
    )


def pilot(chunks, calc, count):
    rows = original()
    changes = read(RATING)["pilot"]
    check(
        set(changes)
        == {c["version_id"] for r in rows for c in r["claims"] if c["verdict"] != "supported"},
        "Missing NLI review",
    )
    new_scores, meta = nli_scores(
        [(calc.by_version[v][0]["verbatim_text"], t) for v, t in changes.items()]
    )
    scores = {
        (chunks[c["chunk_id"]]["verbatim_text"], c["claim"]): c["scores"]
        for r in rows
        for c in r["claims"]
    }
    scores.update(new_scores)
    cases = d.make_cases(*d.inputs(), calc)
    upgraded = []
    for r, c in zip(rows, cases, strict=True):
        c["context"] = [s["chunk_id"] for s in r["sources"]]
        c["claims"] = [(x["chunk_id"], x["claim"]) for x in r["claims"]]
        c["text"] = r["messages"][2]["content"].split("\n", 1)[1]
        check(d.chat(c, chunks) == r["messages"], "Changed pilot provenance")
        if "nli" not in r["failures"]:
            continue
        trial = [(cid, changes.get(chunks[cid]["version_id"], t)) for cid, t in c["claims"]]
        claim = " ".join(t for _, t in trial)
        if len(claim.split()) <= 65 and all(
            d.classify_scores(scores[(chunks[cid]["verbatim_text"], t)], thresholds())
            == "supported"
            for cid, t in trial
        ):
            c.update(claims=trial, text=claim)
            upgraded.append(r["sample_id"])
    revised = d.records(cases, chunks, calc, scores, rows, config("review_original_claims"), count)
    for i, (r, prior) in enumerate(zip(revised, rows, strict=True)):
        r["parent_sample_id"] = prior["sample_id"]
        r["supporting_version_ids"] = prior["supporting_version_ids"]
        if prior["supporting_version_ids"]:
            basis = r["cited_version_ids"] + r["supporting_version_ids"]
            check(set(basis) <= set(r["source_version_ids"]), "Missing supporting evidence")
            result = calc.gate.review_evidence(
                basis,
                {v: calc.by_version[v][0]["verbatim_text"] for v in basis},
                d.DAY,
                question=cases[i]["query_text"],
                claim_text=cases[i]["text"],
                target_text=lambda v: " ".join(s["verbatim_text"] for s in calc.by_version[v]),
            )
            r["graph"] = dict(
                reason=result.reason_code,
                edges=result.edges_checked,
                obligations=len(result.conditions),
            )
            r["validation_scores"]["graph"] = result.ok
            r["failures"] = sorted(k for k, v in r["validation_scores"].items() if v is False)
            r["disposition"] = "quarantine" if r["failures"] else "await_review"
        check(
            r["duplicate_flags"] == prior["duplicate_flags"]
            and not set(r["failures"]) - set(prior["failures"]),
            "Review regression",
        )
    return revised, dict(changed=len(upgraded), run=meta, old_sha256=digest(rows))


def location(row):
    path = [
        a for a in reversed(row["hierarchy_path"]) if a.startswith(("Điều ", "Khoản ", "Điểm "))
    ]
    return " ".join(a if a.startswith("Điều") else a.lower() for a in path)


def snippet(s):
    """A partial quotation, cut only at word boundaries. Never include a whole answer."""
    seq = text(s).split()[1:]
    width = min(14, max(5, len(seq) // 2))
    start = (len(seq) - width) // 2
    return " ".join(seq[start : start + width]).strip(" ,:;.")


def controls():
    questions = d.mining.questions(d.mining.table(d.mining.SEEDS))
    questions.extend(json.loads(row["messages"][1]["content"])["cau_hoi"] for row in original())
    for file in (staged.TABLE, staged.previous.TABLE, Path("configs/teacher_check_d33.tsv")):
        questions.extend(
            q
            for g in staged.previous.groups(file)
            for k, q in g.items()
            if k not in ("first", "second")
        )
    return list(dict.fromkeys(questions))


def generate(sources):
    rng = random.Random(SEED)
    groups = defaultdict(list)
    occurrences = Counter()
    for row in sources.values():
        if suitable(row):
            groups[d.mining.article(row["version_id"])].append(row)
            occurrences[key(text(row))] += 1
    templates = read(Path("configs/sft_extract.json"))
    seen = set()
    cases = []
    for article, rows in sorted(groups.items()):
        rng.shuffle(rows)
        for i, row in enumerate(rows):
            phrase = snippet(row)
            if occurrences[key(text(row))] != 1 or len(key(phrase)) < 16:
                continue
            others = [s for s in rows if s != row and key(phrase) not in key(text(s))]
            kind = "one"
            refs = [row]
            when = d.DAY
            context = [row] + others[:1]
            if others:
                if i % 7 == 1:
                    kind = "missing"
                    context = others[:2]
                    refs = []
                elif i % 7 == 2:
                    kind = "inactive"
                    when = date.fromisoformat(row["valid_from"]) - timedelta(
                        days=rng.randint(1, 365)
                    )
                    context = [row] + [s for s in others if s["valid_from"] > when.isoformat()][:1]
                    refs = []
                elif i % 7 == 3:
                    options = [
                        s
                        for s in others
                        if len(text(row).split()) + len(text(s).split()) <= 65
                        and key(snippet(s)) not in key(text(row))
                        and len(key(snippet(s))) >= 16
                        and occurrences[key(text(s))] == 1
                    ]
                    if options:
                        kind = "both"
                        refs.append(options[0])
                        context = refs + [s for s in others if s not in refs][:1]
            rng.shuffle(context)
            second = snippet(refs[1]) if kind == "both" else ""
            stem = rng.choice(templates["both" if kind == "both" else "one"])
            q = stem.format(a=phrase, b=second)
            if kind == "inactive":
                q = rng.choice(templates["when"]).format(day=when.strftime("%d/%m/%Y"), question=q)
            if key(q) in seen:
                continue
            seen.add(key(q))
            if kind == "inactive":
                answer = f"Các đoạn được cung cấp để tra “{phrase}” đều chưa có hiệu lực vào ngày {when:%d/%m/%Y}. Cần tra phiên bản áp dụng tại thời điểm đó."
            elif kind == "missing":
                answer = f"Không có đoạn nào chứa nguyên cụm “{phrase}” trong các trích đoạn được cung cấp."
            else:
                answer = " ".join(text(s) for s in refs)
            cases.append(
                dict(
                    group=article,
                    kind=kind,
                    topic=row["doc_number"],
                    query_text=q,
                    text=answer,
                    anchors=[phrase] + ([second] if second else []),
                    applicable_date=when.isoformat(),
                    context=[s["chunk_id"] for s in context],
                    claims=[(s["chunk_id"], text(s)) for s in refs],
                )
            )
    return cases


def side(group):
    return "val" if int(digest([SEED, group])[:8], 16) % 100 < 27 else "train"


def contains_phrase(phrase, passage):
    """Literal words only. A substring of a grouped amount is not that amount."""
    if not phrase or not phrase.strip():
        return False
    left = r"(?<!\w)" if phrase[0].isalnum() else ""
    right = r"(?!\w)" if phrase[-1].isalnum() else ""
    if phrase[0].isdigit():
        left += r"(?<!\d[.,/])"
    if phrase[-1].isdigit():
        right += r"(?![.,/]\d)"
    return re.search(left + re.escape(phrase) + right, passage) is not None


def common_phrase(row, others, *, replay_v1=False):
    tokens = text(row).split()[1:]
    for width in range(min(14, len(tokens) - 1), 4, -1):
        for start in range(len(tokens) - width + 1):
            phrase = " ".join(tokens[start : start + width]).strip(" ,:;.")
            if len(key(phrase)) < 22:
                continue
            for other in others:
                match = (
                    phrase in text(other)
                    if replay_v1
                    else (
                        text(row) != text(other)
                        and contains_phrase(phrase, text(row))
                        and contains_phrase(phrase, text(other))
                    )
                )
                if match and location(row) != location(other):
                    return phrase, other
    return None


def augment(cases, sources, *, replay_v1=False):
    forms = read(Path("configs/sft_lookup.json"))
    rng = random.Random(SEED + 1)
    final = []
    seen = set()
    for c in cases:
        form = forms[side(c["group"])]
        kind = c["kind"]
        a = c["anchors"][0]
        b = c["anchors"][1] if kind == "both" else ""
        stem = rng.choice(form["both" if kind == "both" else "one"])
        q = stem.format(a=a, b=b)
        if kind == "inactive":
            q = rng.choice(form["when"]).format(
                day=date.fromisoformat(c["applicable_date"]).strftime("%d/%m/%Y"), question=q
            )
        if key(q) in seen:
            continue
        seen.add(key(q))
        final.append(c | dict(query_text=q, form=stem))
    groups = defaultdict(list)
    for s in sources.values():
        if suitable(s):
            groups[d.mining.article(s["version_id"])].append(s)
    for group, rows in sorted(groups.items()):
        for i, r in enumerate(rows):
            match = common_phrase(r, rows[i + 1 :], replay_v1=replay_v1)
            if not match:
                continue
            a, other = match
            if key(a) in seen:
                continue
            seen.add(key(a))
            stem = rng.choice(forms[side(group)]["ask"])
            q = stem.format(a=a)
            if key(q) in seen:
                continue
            seen.add(key(q))
            answer = f"Cả hai đoạn đều chứa cụm này. Bạn cần {location(r)} hay {location(other)}?"
            final.append(
                dict(
                    group=group,
                    kind="partial",
                    topic=r["doc_number"],
                    query_text=q,
                    text=answer,
                    anchors=[a],
                    applicable_date=d.DAY.isoformat(),
                    form=stem,
                    context=[r["chunk_id"], other["chunk_id"]],
                    claims=[],
                )
            )
            break
    return final


def embed(cases):
    external = controls()
    phrases = [c["query_text"] for c in cases] + external
    print("BGE", len(cases), len(external), flush=True)
    vectors, meta = cached(ROOT, "bge", phrases, day="D32")
    return phrases, d.mining.valid_vectors(vectors, len(phrases)), meta


def leakage(cases, qs, vectors):
    """Apply the frozen lexical/embedding thresholds before assigning a side."""
    import numpy as np
    from src.utils.split_audit import inspect_pairs, MODEL

    n = len(cases)
    check(
        len({key(q) for q in qs[:n]}) == n
        and all(c["query_text"] == q for c, q in zip(cases, qs[:n], strict=True)),
        "Invalid alignment",
    )
    hits = defaultdict(set)
    for prefix, size in (("", 400), ("extra_", 16)):
        folder = Path("outputs/day17")
        info = read(folder / f"{prefix}encoder.json")
        v = np.load(folder / f"{prefix}vectors.npy", allow_pickle=False)
        check(
            info["model"] == MODEL and sha256(v.tobytes()).hexdigest() == info["sha256"],
            "Changed exclusion vectors",
        )
        match = (vectors[:n] @ d.mining.valid_vectors(v, size).T).max(axis=1)
        for i in np.flatnonzero(match >= 0.75):
            hits[int(i)].add("d17_cosine")
    _, pairs = inspect_pairs(cases, [dict(query_text=q) for q in qs[n:]], vectors)
    links = []
    for p in pairs:
        i, j = p["i"], p["j"]
        if j >= n:
            hits[i].update("pilot_" + v for v in p["signals"])
        else:
            links.append((i, j))
    return hits, links


def verify_lookup(case, chunks, calc, count, scores, roots, *, replay_v1=False):
    """Literal transcription only. Never pass paraphrases through the transcription lane."""
    when = date.fromisoformat(case["applicable_date"])
    src = {cid: chunks[cid] for cid in case["context"]}
    check(
        len(src) == len(case["context"]) > 0
        and all(
            d.mining.article(s["version_id"]) == case["group"]
            and not d.is_heldout(s["version_id"], roots)
            for s in src.values()
        ),
        "Unsafe or repeated context",
    )
    kind = case["kind"]
    anchors = case["anchors"]
    q = case["query_text"]
    hits = [
        [k for k, v in src.items() if (a in text(v) if replay_v1 else contains_phrase(a, text(v)))]
        for a in anchors
    ]
    check(
        all(a in q for a in anchors) and len(anchors) == (2 if kind == "both" else 1),
        "Anchor mismatch",
    )
    messages = d.chat(case, chunks)
    messages[0] = {"role": "system", "content": LOOKUP_SYSTEM}
    text_out = case["text"]
    rendered = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
    lengths = dict(total=count(rendered), completion=count(messages[-1]["content"]) + 1)
    gates = dict(
        chatml=bool(text_out)
        and len(text_out.split()) <= 65
        and all("<|" not in m["content"] for m in messages),
        budget=lengths["total"] <= 4096 and lengths["completion"] <= 192,
    )
    reasons = [calc.verifier._temporal(s, when) for s in src.values()]
    stale = kind == "inactive"
    gates["temporal"] = (
        (
            when < d.DAY
            and when.strftime("%d/%m/%Y") in q
            and all(v == "inactive_version" for v in reasons)
        )
        if stale
        else when == d.DAY and not any(reasons)
    )
    claims = []
    graph = None
    cited = []
    if kind == "partial":
        left, right = src.values()
        expected = f"Cả hai đoạn đều chứa cụm này. Bạn cần {location(left)} hay {location(right)}?"
        gates["intent"] = (
            not case["claims"]
            and len(hits[0]) == 2
            and (replay_v1 or text(left) != text(right))
            and location(left) != location(right)
            and text_out == expected
        )
    elif kind in ("missing", "inactive"):
        check(not case["claims"], "Claims in abstention")
        if stale:
            expected = f"Các đoạn được cung cấp để tra “{anchors[0]}” đều chưa có hiệu lực vào ngày {when:%d/%m/%Y}. Cần tra phiên bản áp dụng tại thời điểm đó."
            gates["intent"] = len(hits[0]) == 1 and text_out == expected
        else:
            expected = f"Không có đoạn nào chứa nguyên cụm “{anchors[0]}” trong các trích đoạn được cung cấp."
            gates["intent"] = not hits[0] and text_out == expected
    else:
        check(kind in ("one", "both"), "Unknown lookup type")
        pairs = case["claims"]
        check(
            len(pairs) == len(anchors) and len({k for k, _ in pairs}) == len(pairs), "Missing claim"
        )
        gates["intent"] = hits == [[cid] for cid, _ in pairs]
        check(" ".join(v for _, v in pairs) == text_out, "Unbound output")
        for cid, hyp in pairs:
            row = src[cid]
            quote = row["verbatim_text"].strip()
            check(hyp == " ".join(quote.split()), "Edited transcription")
            vid = row["version_id"]
            citation = d.Citation(chunk_id=cid, doc_number=row["doc_number"], quote=quote)
            claim = d.Claim(
                claim_id=cid, claim_text=quote, evidence_version_ids=(vid,), citations=(citation,)
            )
            result = calc.verifier.check(claim, src, when, question=q)
            prob = scores[row["verbatim_text"], hyp]
            cited.append(vid)
            claims.append(
                dict(
                    chunk_id=cid,
                    version_id=vid,
                    claim=hyp,
                    level=result.level,
                    verdict=result.verdict,
                    reason=result.reason_code,
                    nli_scores=prob,
                )
            )
        gates.update(
            citation=all(x["level"] != "L1" for x in claims),
            transcription=all(
                x["verdict"] == "supported" and x["reason"] == "verified_extract" for x in claims
            ),
        )
        result = calc.gate.review_evidence(
            cited,
            {s["version_id"]: s["verbatim_text"] for s in src.values()},
            when,
            question=q,
            claim_text=text_out,
            target_text=lambda v: " ".join(r["verbatim_text"] for r in calc.by_version.get(v, ())),
        )
        gates["graph"] = result.ok
        graph = dict(
            reason=result.reason_code,
            edges=result.edges_checked,
            obligations=len(result.conditions),
        )
    return dict(
        messages=messages,
        validation_scores=gates,
        claims=claims,
        graph=graph,
        token_counts=lengths,
        cited_version_ids=cited,
    )


def assemble(cases, chunks, calc, count, scores, *, replay_v1=False):
    config_obj = config("literal_lookup_or_abstain")
    config_obj["generation_config"].update(
        system_sha256=digest(LOOKUP_SYSTEM),
        forms_sha256=digest(read(Path("configs/sft_lookup.json"))),
        extract_sha256=digest(read(Path("configs/sft_extract.json"))),
        whitespace="collapse",
        snapshot_date=d.DAY.isoformat(),
    )
    roots = read(d.CONFIG)["heldout_provisions"]
    rows = []
    for case in cases:
        result = verify_lookup(case, chunks, calc, count, scores, roots, replay_v1=replay_v1)
        src = [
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
            for cid in case["context"]
        ]
        kind = case["kind"]
        rows.append(
            result
            | config_obj
            | dict(
                form=case["form"],
                sample_id=digest(result["messages"])[:20],
                template_group=case["group"],
                anchors=case["anchors"],
                kind=kind,
                topic=case["topic"],
                expected_action=d.ACTIONS[kind],
                applicable_date=case["applicable_date"],
                difficulty={"one": "single", "both": "multi"}.get(kind, kind),
                sources=src,
                source_version_ids=[s["version_id"] for s in src],
                required_evidence_sets=[result["cited_version_ids"]]
                if result["cited_version_ids"]
                else [],
                acceptable_alternative_evidence_sets=[],
                review_status="pending_human",
                training_allowed=False,
            )
        )
    check(len(set(r["sample_id"] for r in rows)) == len(rows), "Duplicate draft ID")
    return rows


def suppress(blocked, edges, rows):
    """Drop high-degree endpoints first. Never change a split or a threshold."""
    adj = defaultdict(set)
    for i, j in edges:
        if i in blocked or j in blocked:
            continue
        adj[i].add(j)
        adj[j].add(i)
    while adj:
        node = max(adj, key=lambda i: (len(adj[i]), rows[i]["sample_id"]))
        for j in adj.pop(node):
            adj[j].remove(node)
            if not adj[j]:
                del adj[j]
        blocked.add(node)


def partition(rows, cases, hits, links, vectors):
    from src.utils.split_audit import grams

    groups = [c["group"] for c in cases]
    parts = [side(k) for k in groups]
    signals = defaultdict(set)
    for i, flags in hits.items():
        signals[groups[i]].update(flags)
    # Direct neighbours of protected-suite matches are also held, regardless of side.
    for i, j in links:
        for a, b in ((i, j), (j, i)):
            if "d17_cosine" in hits.get(a, ()):
                signals[groups[b]].add("d17_neighbour")
    off = {
        i
        for i, r in enumerate(rows)
        if False in r["validation_scores"].values() or signals[groups[i]]
    }
    forms = [grams(c["query_text"]) for c in cases]
    strong = []
    cross = []
    for i, j in links:
        if parts[i] != parts[j]:
            cross.append((i, j))
        elif float(vectors[i] @ vectors[j]) >= 0.90 or 2 * len(forms[i] & forms[j]) >= 0.80 * (
            len(forms[i]) + len(forms[j])
        ):
            strong.append((i, j))
    # Also protect repeated target spans across any pair, even below the vector cutoff.
    aliases = defaultdict(list)
    for i, c in enumerate(cases):
        for anchor in set(map(key, c["anchors"])):
            aliases[("anchor", anchor)].append(i)
        aliases[("answer", key(c["text"]))].append(i)
    for ids in aliases.values():
        for a, i in enumerate(ids):
            for j in ids[a + 1 :]:
                strong.append((i, j))
    contexts = defaultdict(list)
    for i, r in enumerate(rows):
        for item in json.loads(r["messages"][1]["content"])["can_cu"]:
            contexts[key(item["trich_dan"])].append(i)
    for ids in contexts.values():
        for a, i in enumerate(ids):
            for j in ids[a + 1 :]:
                if parts[i] != parts[j]:
                    cross.append((i, j))
    before = set(off)
    suppress(off, strong, rows)
    similar = off - before
    suppress(off, cross, rows)
    conflicts = off - before - similar
    kept = {i for i in range(len(rows)) if i not in off}
    check(not any(i in kept and j in kept for i, j in cross + strong), "Overlap survived")
    families = {}

    def root(g):
        families.setdefault(g, g)
        while families[g] != g:
            families[g] = families[families[g]]
            g = families[g]
        return g

    for i, j in links:
        if i in kept and j in kept:
            left, right = root(groups[i]), root(groups[j])
            families[max(left, right)] = min(left, right)
    for i, r in enumerate(rows):
        flags = set(signals[groups[i]])
        if i in similar:
            flags.add("similar_draft")
        if i in conflicts:
            flags.add("cross_split")
        r.update(
            scenario_group_id=groups[i],
            paraphrase_family_id=root(groups[i]),
            direct_flags=sorted(hits.get(i, ())),
            duplicate_flags=sorted(flags),
        )
        r["validation_scores"]["duplicate_screen"] = not flags
        r["failures"] = sorted(k for k, v in r["validation_scores"].items() if not v)
        r["disposition"] = "quarantine" if r["failures"] else "await_review"
        check((i in kept) == (not r["failures"]), "Selection mismatch")
    return dict(
        external_direct=len(hits),
        internal_pairs=len(links),
        cross_before=sum(parts[i] != parts[j] for i, j in links),
        cross_with_context=len(set(cross)),
        protected_groups=sum(bool(v) for v in signals.values()),
        near_removed=len(similar),
        cross_removed=len(conflicts),
        within_remaining=sum(i in kept and j in kept for i, j in links),
    )


def select(rows):
    # Round-robin across documents and articles inside each task stratum.
    targets = {"one": 143, "both": 12, "partial": 29, "missing": 63, "inactive": 53}
    result = {"train": [], "val": []}
    for part, multiple in (("train", 4), ("val", 1)):
        available = Counter(
            r["kind"] for r in rows if not r["failures"] and side(r["template_group"]) == part
        )
        quotas = {k: min(target * multiple, available[k]) for k, target in targets.items()}
        check(sum(available.values()) >= 300 * multiple, "Insufficient drafts")
        while sum(quotas.values()) < 300 * multiple:
            k = max(quotas, key=lambda k: available[k] - quotas[k])
            quotas[k] += 1
        for kind, target in quotas.items():
            candidates = [
                r
                for r in rows
                if not r["failures"] and side(r["template_group"]) == part and r["kind"] == kind
            ]
            selected = result[part]
            by_article = Counter()
            by_doc = Counter()
            for _ in range(target):
                best = min(
                    candidates,
                    key=lambda r: (
                        by_article[r["template_group"]],
                        by_doc[r["topic"]],
                        r["sample_id"],
                    ),
                )
                candidates.remove(best)
                selected.append(best)
                by_article[best["template_group"]] += 1
                by_doc[best["topic"]] += 1
        random.Random(SEED).shuffle(result[part])
    return result


def identifiers(row):
    ids = old.group_keys(row)
    ids.update(("anchor", key(a)) for a in row["anchors"])
    ids.add(("answer", key(row["messages"][-1]["content"].split("\n", 1)[1])))
    ids.add(("form", key(row["form"])))
    ids.update(("version", v) for v in row["source_version_ids"])
    ids.update(("chunk", s["chunk_id"]) for s in row["sources"])
    ids.update(
        ("context", key(s["trich_dan"]))
        for s in json.loads(row["messages"][1]["content"])["can_cu"]
    )
    return ids


def split_audit(rows, parts, links, vectors):
    import numpy as np
    from src.utils.split_audit import grams

    index = {r["sample_id"]: i for i, r in enumerate(rows)}
    check(len(index) == len(rows), "Duplicate ID")
    stats = {}
    groups = {}
    indices = {}
    for name, expected in [("train", 1200), ("val", 300)]:
        subset = parts[name]
        ids = {index[r["sample_id"]] for r in subset}
        check(
            len(ids) == len(subset) == expected
            and all(
                r == rows[index[r["sample_id"]]]
                and side(r["template_group"]) == name
                and not r["failures"]
                and not r["duplicate_flags"]
                and not r["direct_flags"]
                and all(v is True for v in r["validation_scores"].values())
                and r["training_allowed"] is False
                and r["review_status"] == "pending_human"
                and r["sample_id"] == digest(r["messages"])[:20]
                for r in subset
            ),
            "Invalid draft",
        )
        indices[name] = sorted(ids)
        groups[name] = set().union(*(identifiers(r) for r in subset))
        inside = [(i, j) for i, j in links if i in ids and j in ids]
        check(
            all(
                rows[i]["paraphrase_family_id"] == rows[j]["paraphrase_family_id"]
                for i, j in inside
            ),
            "Split neighbours",
        )
        stats[name] = dict(
            n=len(ids),
            by_kind=dict(Counter(r["kind"] for r in subset)),
            by_document=dict(Counter(r["topic"] for r in subset)),
            within_flags=len(inside),
            families=len({r["paraphrase_family_id"] for r in subset}),
            articles=len({r["template_group"] for r in subset}),
        )
    check(not groups["train"].intersection(groups["val"]), "Shared split keys")
    left, right = indices["train"], indices["val"]
    mat = np.asarray(vectors, dtype=np.float64)
    peak = float((mat[left] @ mat[right].T).max())
    g = {i: grams(json.loads(rows[i]["messages"][1]["content"])["cau_hoi"]) for i in left + right}
    dice = max(2 * len(g[i] & g[j]) / (len(g[i]) + len(g[j])) for i in left for j in right)
    check(peak < 0.78 and dice < 0.45, "Cross-split match")
    return dict(
        parts=stats,
        shared_keys=0,
        cross_pairs_checked=len(left) * len(right),
        max_cosine=round(peak, 8),
        max_masked_dice=round(dice, 8),
        cross_flags=0,
    )


def strata(parts):
    groups = defaultdict(list)
    for part, subset in parts.items():
        for row in subset:
            groups[part, row["kind"], row["topic"]].append(row | dict(split=part))
    result = []
    check(len(groups) <= 150, "Review window too small")
    while len(result) < 150 and any(groups.values()):
        for k, v in sorted(groups.items()):
            if v and len(result) < 150:
                result.append(v.pop())
    check(len(result) == 150, "Insufficient review rows")
    return result


def review_pilot(rows):
    pairs = read(old.ROOT / "pairs.json")
    matches = defaultdict(set)
    for p in pairs["external"]:
        group = rows[p["i"]]["template_group"]
        matches[group].add(pairs["questions"][p["j"]])
    other = [
        r | dict(comparisons=sorted(matches[r["template_group"]]))
        for r in rows
        if r["duplicate_flags"] and "d17_cosine" not in r["duplicate_flags"]
    ]
    check(len(other) == 30 and all(r["comparisons"] for r in other), "Missing control comparisons")
    view(old.review_packet(rows), "pilot")
    view(old.review_packet(other), "unresolved")
    return len(other)


def quality(rows):
    scores = defaultdict(list)
    for row in rows:
        for k, v in row["validation_scores"].items():
            if v is not None:
                scores[k].append(v)
    return dict(
        n=len(rows),
        failure_sets=dict(Counter("+".join(r["failures"]) or "none" for r in rows)),
        gates={
            k: dict(passed=sum(v), checked=len(v), rate=round(sum(v) / len(v), 6))
            for k, v in scores.items()
        },
    )


def stress_test(rows, links, ids, limits):
    """Measure stricter screens on the chosen drafts without changing their status."""
    selected = {i for i, r in enumerate(rows) if r["sample_id"] in ids}
    check(
        len(selected) == len(ids) and all(rows[i]["training_allowed"] is False for i in selected),
        "Invalid stress test",
    )
    failed = {
        i
        for i in selected
        if any(d.classify_scores(c["nli_scores"], limits) != "supported" for c in rows[i]["claims"])
    }
    active = [(i, j) for i, j in links if i in selected and j in selected]

    def reduced(reject):
        off = set(reject)
        suppress(off, active, rows)
        keep = selected - off
        check(not any(i in keep and j in keep for i, j in active), "Stress screen mismatch")
        return keep

    strict = reduced(failed)
    counts = {}
    for part in ("train", "val"):
        indices = {i for i in selected if side(rows[i]["template_group"]) == part}
        families = Counter(rows[i]["paraphrase_family_id"] for i in indices)
        passing = indices & strict
        counts[part] = dict(
            largest_family=max(families.values()),
            retained=len(passing),
            by_kind=dict(Counter(rows[i]["kind"] for i in passing)),
        )
    return dict(
        within_flags=len(active),
        after_internal_only=len(reduced(set())),
        failed_nli_answers=len(failed),
        after_both=len(strict),
        parts=counts,
        training_allowed=False,
    ), sorted(rows[i]["sample_id"] for i in strict)


def run():
    from src.ingestion.dated_references import portals

    check(old.run() == read(Path("docs/data_quality_d32.json")), "D32 replay changed")
    teacher = resolve_teacher()
    chunks, _, calc = d.environment()
    calc.gate.graph.urls = portals(chunks.values())
    count = counter()
    revised, prior = pilot(chunks, calc, count)
    prior.update(quality(revised), other_holds=review_pilot(revised))
    sources = pool(chunks)
    # Reproduce the immutable v1 report. sft_web_review audits the full pool
    # with current checks before any of these rows are considered for reuse.
    cases = augment(generate(sources), sources, replay_v1=True)
    questions, vectors, bge = embed(cases)
    scores, nli = screen_quotes(sources)
    rows = assemble(cases, chunks, calc, count, scores, replay_v1=True)
    hits, links = leakage(cases, questions, vectors)
    screening = partition(rows, cases, hits, links, vectors)
    print("Screened", screening, flush=True)
    parts = select(rows)
    audit = split_audit(rows, parts, links, vectors)
    review = strata(parts)
    view(review, "strata")
    chosen = parts["train"] + parts["val"]
    ids = {r["sample_id"] for r in chosen}
    excluded = [r for r in rows if r["failures"]]
    reserve = [r for r in rows if not r["failures"] and r["sample_id"] not in ids]
    check(
        len(ids) == MINIMUM and len(ids) + len(excluded) + len(reserve) == len(rows),
        "Missing drafts",
    )
    check(
        all(
            r["training_allowed"] is False and r["review_status"] == "pending_human"
            for r in rows + revised
        ),
        "Unexpected approval",
    )
    files = dict(
        pilot_drafts=revised,
        draft_train=parts["train"],
        draft_val=parts["val"],
        excluded=excluded,
        reserve=reserve,
    )
    hashes = {
        name: d.save_rows(ROOT / "v1" / (name + ".jsonl"), data) for name, data in files.items()
    }
    limits = thresholds()
    diagnostic = Counter(
        d.classify_scores(c["nli_scores"], limits) for r in chosen for c in r["claims"]
    )
    report = dict(
        stage="draft_v1",
        seed=SEED,
        teacher=teacher,
        pilot=prior,
        candidates=quality(rows),
        selected=quality(chosen),
        lookup_only=True,
        excluded=len(excluded),
        reserve=len(reserve),
        screening=screening,
        control_questions=len(questions) - len(cases),
        protected_vectors=416,
        split=audit,
        review_size=len(review),
        review_sha256=digest(review),
        jsonl_sha256=hashes,
        literal_nli_diagnostic=dict(diagnostic),
        runs=[bge, nli],
        human_approved=0,
        training_allowed=False,
        hf_upload=False,
        gate_c="pilot_only",
        cu_used=0,
    )
    sensitivity, strict_ids = stress_test(rows, links, ids, limits)
    sensitivity.update(source_sha256=digest(report), ids_sha256=digest(strict_ids))
    freeze(ROOT / "v1" / "strict_ids.json", strict_ids)
    freeze(Path("docs/sft_sensitivity.json"), sensitivity)
    freeze(ROOT / "v1" / "report.json", report)
    freeze(Path("docs/sft_recovery.json"), report)
    return report


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
