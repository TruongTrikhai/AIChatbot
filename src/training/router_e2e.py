"""Pre-D34. Slot router + E6-best retrieval + action-constrained generator on Dev.

Only the question and its date reach inference. Dates come from the router, not from labels.
Rankings and answers from D30 are reused when the date and prompt are identical; everything
else is recomputed. Labels are read by `packet` and `report` after the outputs are frozen.
"""

import argparse
from collections import Counter
from datetime import date
import json
import os
from pathlib import Path
import subprocess

import numpy as np

from src.ingestion.manifest import load_legal_manifest
from src.rag import bm25, dense
from src.rag.query_router import QueryRouter
from src.rag.baseline import clarification, abstain_reply, out_of_scope_reply, ESCALATE_REPLY
from src.training import action_baseline as d34, dev_generate as gen
from src.training import router_checklist as checklist, router_fresh, router_llm
from src.training.retrieval_controls import pack, span
from src.training.sft_validation_d31 import cached
from src.training.teacher_pilot import freeze, read
from src.utils import ablation_dev as dev, full_generation_d25 as d25, generator_gate_d30 as gate

ROOT = router_llm.ROOT / "e2e"
BEST = read(Path("configs/best_retriever_d30.json"))
GRAMMAR = 'root ::= "answer\\n" [^\\n] [^\\x00]*'


def checklist_plans(rows, version):
    """Same first reader, then the closed list of legal dependencies."""
    _, slots = checklist.stored_slots()["dev"]
    folder, offset = checklist.ROOT / version / "develop", len(router_llm.source("fresh"))
    manifest, router = load_legal_manifest(), QueryRouter()
    result = []
    for i, (row, slot) in enumerate(zip(rows, slots, strict=True)):
        want = json.loads((folder / f"{offset + i:03}.json").read_bytes())["text"]
        rule = router.route(row["query_text"], date.fromisoformat(row["query_date"]))
        action, day, missing = checklist.route(
            slot, want, row["query_text"], row["query_date"], manifest, rule
        )
        slot = slot | dict(thieu="khong", want=want)
        if action == "clarify":
            slot["hoi"] = checklist.ask(missing)
        if action == "abstain":
            # Private documents have no day filter, unlike dates outside coverage.
            slot["loai"] = "tai_lieu_rieng" if want == "tai_lieu" else slot["loai"]
        result.append(dict(action=action, day=str(day) if day else None, slots=slot))
    return result


def plans(rows, version):
    folder = router_llm.ROOT / version / "develop"
    offset = len(router_llm.source("fresh"))
    manifest = load_legal_manifest()
    router, result = QueryRouter(), []
    for i, row in enumerate(rows):
        raw = json.loads((folder / f"{offset + i:03}.json").read_bytes())
        slots = dict(zip(router_llm.KEYS, raw["text"].split("|"), strict=True))
        rule = router.route(row["query_text"], date.fromisoformat(row["query_date"]))
        action, day = router_llm.combine(
            slots, row["query_text"], row["query_date"], manifest, rule
        )
        if action == "clarify" and slots["thieu"] == "khong" and rule.action == "clarify":
            slots["hoi"] = clarification(rule.missing_facts)
        result.append(dict(action=action, day=str(day) if day else None, slots=slots))
    return result


def rerank(pairs):
    from src.utils.check_reranker import validate

    path = ROOT / f"rerank-{gen.fingerprint(pairs)[:16]}.json"
    if not path.exists():
        env = {**os.environ, "HF_HUB_OFFLINE": "1"}
        env.pop("PYTHONPATH", None)
        proc = subprocess.run(
            ["outputs/day12/cuda/Scripts/python.exe", "-m", "src.rag.reranker"],
            input=json.dumps(pairs).encode(),
            stdout=subprocess.PIPE,
            check=True,
            timeout=600,
            env=env,
        )
        freeze(path, json.loads(proc.stdout))
    return validate(read(path), pairs)


def retrieve(todo, store, rest=False):
    """The frozen E6-best configuration, with the router's date instead of the label.

    `rest` appends the reranked passages that did not fit, for `answer_context`.
    """
    from src.rag.expansion import Expander
    from src.rag.vector_store import Hit

    chunks = store.chunks
    queries = sorted({q for r in todo for q in dev.forms(r)})
    raw, _ = cached(ROOT, "bge", queries, day="D32")
    vectors = dict(zip(queries, np.asarray(raw, dtype=np.float32), strict=True))
    ordered = list(chunks.values())
    _, matrix, _ = dense.load(ordered, dense.WORK / "local")
    spans = np.array([span(c) for c in ordered])
    pools = {}
    for r in todo:
        day = dev.day(r)
        eligible = (spans[:, 0] <= day.toordinal()) & (day.toordinal() < spans[:, 1])
        lexical, semantic = [], []
        for q in dev.forms(r):
            lexical.append(bm25.search(q, day, BEST["bm25"], BEST["depth_per_list"]))
            scores = np.where(eligible, matrix @ vectors[q], -np.inf)
            order = np.argsort(-scores, kind="stable")[: BEST["depth_per_list"]]
            semantic.append(
                [(ordered[i]["chunk_id"], ordered[i]["version_id"], float(scores[i])) for i in order]
            )
        merged = dev.combine(lexical + semantic, BEST["depth_per_list"], BEST["rrf_k"])
        pools[r["sample_id"]] = merged[: BEST["rerank_pool"]]
    pairs = [(r["query_text"], chunks[c]["embedding_text"]) for r in todo for c in pools[r["sample_id"]]]
    values = iter(rerank(pairs))
    expander = Expander.local(store)
    result = {}
    for r in todo:
        sid = r["sample_id"]
        score = {c: next(values) for c in pools[sid]}
        seed = sorted(pools[sid], key=lambda c: -score[c])[: BEST["seed_k"]]
        used, _ = pack([chunks[c]["embedding_text"] for c in seed], expander.count, BEST["seed_budget"])
        extra = expander.expand(
            [Hit(chunks[c], 0, {}, {}) for c in seed[:used]],
            dev.day(r),
            parents=True,
            references=True,
            budget=BEST["expansion_budget"],
            max_hops=1,
        )
        result[sid] = seed[:used] + [c["chunk_id"] for c in extra.chunks]
        if rest:
            order = sorted(pools[sid], key=lambda c: -score[c])
            result[sid] += [c for c in order if c not in result[sid]]
    return result


def calculate(row, baseline):
    """Only the existing validated calculator may state a computed amount."""
    today = date.fromisoformat(row["query_date"])
    plan = baseline.router.route(row["query_text"], today)
    if plan.action == "calculate":
        response = baseline.run(row["query_text"], today)
        if response.action == "calculate":
            return "calculate", response.user_reply
    return "clarify", clarification(plan.missing_facts) or "Bạn vui lòng nêu đủ số liệu cần cho phép tính."


def run(version):
    from src.rag.baseline import Baseline
    from src.rag.expansion import Expander
    from src.rag.vector_store import VectorStore

    rows = d25.load_dev_rows()
    decided = checklist_plans(rows, version) if version.startswith("w") else plans(rows, version)
    known = read(dev.ROOT / "rankings.json")["both"]
    _, packed, indices, raw = d34.inputs()
    changed = read(d34.ROOT / "changed.json")
    earlier = {}
    for i, record in enumerate(packed):
        pred = changed.get(str(i), raw[i])
        if pred["text"].partition("\n")[0].strip() == "answer":
            earlier[gen.fingerprint(record)] = pred["text"]
    outputs, records = [None] * len(rows), {}
    with VectorStore() as store:
        answered = [
            r | dict(applicable_date=p["day"])
            for r, p in zip(rows, decided, strict=True)
            if p["action"] == "answer"
        ]
        before = {r["sample_id"]: r["applicable_date"] for r in rows}
        todo = [
            r
            for r in answered
            if r["sample_id"] not in known or before[r["sample_id"]] != r["applicable_date"]
        ]
        ranks = known | (retrieve(todo, store) if todo else {})
        by_id = {r["sample_id"]: r for r in answered}
        baseline = Baseline(store, Expander.local(store), None)
        for i, (row, p) in enumerate(zip(rows, decided, strict=True)):
            action = p["action"]
            if action == "answer":
                day = dev.day(by_id[row["sample_id"]])
                context = d25.context_entries(ranks[row["sample_id"]], store.chunks, day)
                records[i] = dict(
                    ngay_hoi=row["query_date"], cau_hoi=row["query_text"], can_cu=context
                )
                continue
            if action == "calculate":
                action, body = calculate(row, baseline)
            elif action == "clarify":
                body = f"Để trả lời đúng, tôi cần biết thêm: {p['slots']['thieu']}. Bạn bổ sung giúp nhé?"
                if p["slots"]["thieu"].strip() in ("khong", "không"):
                    body = p["slots"].get("hoi") or "Sự việc xảy ra vào ngày, tháng, năm nào?"
            elif action == "out_of_scope":
                body = out_of_scope_reply(())
            elif action == "escalate":
                body = ESCALATE_REPLY
            else:
                private = p["slots"]["loai"] == "tai_lieu_rieng"
                body = abstain_reply("insufficient_evidence" if private else "out_of_temporal_coverage")
            outputs[i] = dict(action=action, text=action + "\n" + body, truncated=False)
    fresh = [i for i, r in records.items() if gen.fingerprint(r) not in earlier]
    print(len(todo), "retrieved,", len(fresh), "of", len(records), "answers to generate", flush=True)
    config = gen.protocol(context=4096, batch=6, retrieval="E6-best-router") | dict(grammar=GRAMMAR)
    folder = Path("outputs/day11")
    files = [folder / f"qwen2.5-7b-instruct-q4_k_m-0000{i}-of-00002.gguf" for i in (1, 2)]
    target = ROOT / "run"
    if fresh:
        gen.run_local(
            [records[i] for i in fresh], target, folder, files, gen.HASHES, config, gen.messages
        )
    made = {i: read(target / f"{k:03}.json") for k, i in enumerate(fresh)}
    for i, record in records.items():
        text = made[i]["text"] if i in made else earlier[gen.fingerprint(record)]
        cut = made[i]["truncated"] if i in made else False
        outputs[i] = dict(action="answer", text=text, truncated=cut, reused=i not in made)
    freeze(ROOT / "records.json", {str(i): r for i, r in records.items()})
    freeze(ROOT / "outputs.json", dict(plans=decided, outputs=outputs))


def packet():
    """Rows whose text has no existing content mark for the same question and output."""
    rows = d25.load_dev_rows()
    outputs = read(ROOT / "outputs.json")["outputs"]
    _, _, indices, raw = d34.inputs()
    fresh_marks = read(d34.ROOT / "marks.json")["marks"]
    changed = read(d34.ROOT / "changed.json")
    marks, pending = {}, []
    for i, (row, out) in enumerate(zip(rows, outputs, strict=True)):
        for arm in gate.ARMS:
            k = indices[arm][i]
            prior = changed.get(str(k), raw[k])["text"]
            if prior == out["text"]:
                old = read(gate.OUT / f"{arm}_final_review.json")["marks"]
                marks[i] = fresh_marks.get(str(k)) or old[row["sample_id"]]["mark"]
        if i not in marks:
            pending.append(
                dict(
                    index=i,
                    query=row["query_text"],
                    expected=row["expected_action"],
                    missing=row["required_missing_facts"],
                    reference=row["reference_answer"],
                    output=out["text"],
                )
            )
    freeze(ROOT / "packet.json", dict(inherited=marks, pending=pending))
    print(len(marks), "inherited,", len(pending), "to grade")


def report():
    rows = d25.load_dev_rows()
    data = read(ROOT / "outputs.json")
    inherited = read(ROOT / "packet.json")["inherited"]
    marks = inherited | read(ROOT / "marks.json")["marks"]
    gate.require(set(marks) == {str(i) for i in range(len(rows))}, "Missing marks")
    hits, total, action = Counter(), Counter(), 0
    dates = needed = 0
    for i, (row, out) in enumerate(zip(rows, data["outputs"], strict=True)):
        want = row["expected_action"]
        total[want] += 1
        action += out["action"] == want
        hits[want] += (
            out["action"] == want and d25.flags(marks[str(i)])["correct"] and not out["truncated"]
        )
        if want == "answer":
            needed += 1
            dates += data["plans"][i]["day"] == row["applicable_date"]
    done = sum(hits.values())
    result = dict(
        n=len(rows),
        success=done,
        ci95=router_fresh.wilson(done, len(rows)),
        action=action,
        answer_dates_matched=[dates, needed],
        by_action={a: [hits[a], total[a]] for a in total},
        reviewer=read(ROOT / "marks.json")["reviewer"],
        human_approved=0,
    )
    freeze(ROOT / "report.json", result)
    print(json.dumps(result, indent=1))


def verify():
    """Does passage-level NLI separate correct from incorrect answers? Reporting only."""
    from src.rag.semantic import aggregate_nli_scores, softmax3

    outputs = read(ROOT / "outputs.json")["outputs"]
    marks = read(ROOT / "packet.json")["inherited"] | read(ROOT / "marks.json")["marks"]
    pairs, owner = [], []
    for i, record in read(ROOT / "records.json").items():
        answer = outputs[int(i)]["text"].split("\n", 1)[1]
        for entry in record["can_cu"]:
            text = entry["trich_dan"]
            for start in range(0, len(text), 350):
                pairs.append((text[start : start + 450], answer))
                owner.append(i)
    raw, _ = cached(ROOT, "nli", pairs, day="D32")
    groups = {}
    for i, logits in zip(owner, raw, strict=True):
        groups.setdefault(i, []).append(softmax3(logits))
    score = {i: aggregate_nli_scores(v)["supported"] for i, v in groups.items()}
    good = [v for i, v in score.items() if marks[i] == "A"]
    bad = [v for i, v in score.items() if marks[i] != "A"]
    auc = sum((a > b) + 0.5 * (a == b) for a in good for b in bad) / len(good) / len(bad)
    result = dict(correct=len(good), incorrect=len(bad), auc=round(auc, 4), thresholds={})
    for t in (0.5, 0.9, 0.998168):
        result["thresholds"][str(t)] = dict(
            correct_kept=sum(v >= t for v in good), incorrect_passed=sum(v >= t for v in bad)
        )
    freeze(ROOT / "verify.json", result)
    print(json.dumps(result, indent=1))


def log_sessions():
    """Record every router and answer session in the shared compute ledger, at zero CU."""
    from datetime import datetime

    from src.utils.compute_logger import ComputeRunRecord, append_run, load_runs

    runs = load_runs()
    known, cu = {r["run_id"] for r in runs}, float(runs[-1]["cu_after"])
    for path in sorted(router_llm.ROOT.rglob("sessions.jsonl")):
        folder = path.parent
        preds = [read(p) for p in folder.glob("[0-9]*.json")]
        for line in path.read_text("utf8").splitlines():
            session = json.loads(line)
            run_id = "d34-router-" + gen.fingerprint([folder.as_posix(), session])[:16]
            if run_id in known:
                continue
            begin, end = (datetime.fromisoformat(session[k]) for k in ("start", "end"))
            seconds = (end - begin).total_seconds()
            out = sum(p["output_tokens"] for p in preds)
            append_run(
                ComputeRunRecord(
                    run_id,
                    "D34-pre",
                    "local_gpu",
                    gen.MODEL + "@" + gen.REVISION,
                    "RTX 3050 Laptop GPU",
                    session["start"],
                    session["end"],
                    round(seconds / 3600, 6),
                    sum(p["prompt_tokens"] for p in preds),
                    out,
                    round(out / seconds, 3),
                    0,
                    cu,
                    cu,
                    0,
                    folder.as_posix(),
                    "router_slots",
                )
            )
            print(run_id, round(seconds))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("run", "packet", "report", "verify", "log_sessions"))
    cli.add_argument("--version", default="v2")
    args = cli.parse_args()
    if args.version.startswith("w"):
        ROOT = checklist.ROOT / "e2e"
        ROOT.mkdir(parents=True, exist_ok=True)
    run(args.version) if args.step == "run" else globals()[args.step]()
