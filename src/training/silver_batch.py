"""Generate evidence-grounded research drafts on previously unused article groups."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

from src.training import sft_readiness as old, teacher_confirm as confirm
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import read, freeze, digest
from src.utils.split_audit import key, grams

d, prev, sc, t, rev = old.d, old.prev, old.sc, confirm.t, confirm.rev
ROOT = Path("outputs/silver/batches")
PROMPT = """Soạn câu hỏi đọc hiểu tiếng Việt trên các đoạn luật công khai. Không tư vấn. Không dùng công cụ, web, tệp hoặc dữ liệu ngoài. Mỗi mục [số, đoạn đầu, đoạn sau]. Trả duy nhất mảng JSON gồm các hàng [số, chủ đề ngắn, câu 1, câu 2, câu 3, câu 4, câu 5]. Không trả lời. Giữ thứ tự.
1. Một tình huống giả lập đời thường có đủ dữ kiện, chỉ cần đoạn đầu.
2. Hỏi một quy tắc cụ thể chỉ trong đoạn sau, đổi góc nhìn.
3. Một tình huống có hai ý thực sự cần cả hai đoạn, có thể là đối chiếu hai chủ thể. Không suy quan hệ nhân quả hay trộn văn bản.
4. Hỏi về một trường hợp cụ thể còn thiếu một dữ kiện thực tế mà người hỏi bổ sung được và có thể thay đổi kết luận. Không nói thẳng đang thiếu dữ kiện gì.
5. Hỏi chi tiết có liên quan nhưng cả hai đoạn đều thiếu căn cứ, ví dụ thủ tục, thời hạn, cơ quan, điều kiện. Không lặp khuôn.
Câu hỏi tự nhiên, độc lập, tối đa 40 từ, nêu rõ đối tượng. Không nhắc A, B hoặc thứ tự đoạn, không bịa số hay tên thật. Không hỏi phép tính. Nếu trích đoạn không đủ xác định chủ thể, chỉ hỏi về nội dung được ghi rõ."""
KINDS = ("one", "two", "both", "partial", "missing")


def teacher_ready(report):
    minimum = read(Path("configs/teacher_pilot.json"))["minimum"]
    return (
        report["meets_thresholds"] is True
        and report["final"]["threshold"] == minimum
        and all(
            set(scores) == set(minimum)
            and all(
                scores[k]["passed"] is True
                and scores[k]["n"] > 0
                and scores[k]["correct"] / scores[k]["n"] >= v
                for k, v in minimum.items()
            )
            and scores["overall"]["n"] == 100
            for scores in (report["final"]["metrics"], report["conservative"])
        )
    )


def available():
    chunks, _, _ = d.environment()
    holds, parts = sc.prior()
    seen = {c["group"] for c in sc.build(chunks, holds, parts)}
    dev = old.articles(v for r in old.load_dev() for v in old.dev_versions(r))
    confirm_groups = old.articles(s["version_id"] for s in confirm.protocol()["sources"].values())
    banned = (
        holds
        | seen
        | dev
        | old.teacher_articles()
        | confirm_groups
        | {r["group"] for r in read(old.ROOT / "design.json")["rows"]}
    )
    return {
        r["chunk_id"]: r
        for v, r in prev.pool(chunks).items()
        if d.mining.article(v) not in banned
        and not r["transitional_rules"]
        and t.previous.active(r, d.DAY)
        and not d.is_heldout(v, read(d.CONFIG)["heldout_provisions"])
    }


def design():
    check(teacher_ready(read(confirm.REPORT)), "Teacher failed")
    sources = available()
    pool = {
        k: r
        for k, r in sources.items()
        if r["kind"] == "clause"
        and prev.suitable(r)
        and len(prev.text(r).split()) >= 15
        and prev.text(r).endswith(".")
    }
    terms = {k: grams(prev.text(r)) for k, r in pool.items()}

    def article(k):
        return d.mining.article(pool[k]["version_id"])

    def rank(k):
        return (bool(re.search(r"điểm |khoản |Điều |Nghị định này", prev.text(pool[k]))), digest(k))

    pairs = []
    used = set()
    for cross in (True, False):
        for a in sorted(pool, key=rank):
            if a in used:
                continue
            options = [
                b
                for b in pool
                if b != a
                and b not in used
                and (
                    (
                        pool[a]["doc_number"] != pool[b]["doc_number"]
                        and prev.side(article(a)) == prev.side(article(b))
                    )
                    if cross
                    else article(a) == article(b)
                )
            ]
            if not options:
                continue

            def affinity(b):
                return len(terms[a] & terms[b]) / len(terms[a] | terms[b])

            b = max(options, key=affinity)
            if cross and affinity(b) < 0.14:
                continue
            ids = [a, b]
            pairs.append(
                dict(
                    ids=ids,
                    groups=sorted({article(a), article(b)}),
                    split=prev.side(article(a)),
                    texts=[prev.text(pool[k]) for k in ids],
                )
            )
            used.update(ids)
            if cross and len(pairs) == 10:
                break
    pairs.sort(key=lambda p: (p["split"] != "val", digest(p)))
    val = [p for p in pairs if p["split"] == "val"]
    train = [p for p in pairs if p["split"] == "train"]
    blocks = []
    while len(train) >= 15 and len(val) >= 5:
        batch = train[:15] + val[:5]
        del train[:15], val[:5]
        blocks.append(batch)
    src = {
        k: {
            field: pool[k][field]
            for field in ("version_id", "verbatim_text", "valid_from", "valid_to")
        }
        for pair in pairs
        for k in pair["ids"]
    }
    return dict(
        blocks=blocks,
        remaining=train + val,
        question_prompt=PROMPT,
        models=t.MODELS,
        sources=src,
        protocol=read(confirm.REPORT)["lock_sha256"],
        date=d.DAY.isoformat(),
    )


def questions(folder, block, send):
    rows = []
    for start in range(0, len(block), 5):
        payload = [[i, *g["texts"]] for i, g in enumerate(block[start : start + 5])]
        prompt = PROMPT + "\n" + json.dumps(payload, ensure_ascii=False)
        request = dict(model=t.MODELS["write"], prompt=prompt)
        dest = folder / "questions" / f"{start}.json"
        freeze(dest.with_suffix(".request.json"), request)
        if send and not dest.exists():
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                proc = subprocess.run(
                    [
                        str(Path.home() / ".gemini/bin/agy.exe"),
                        "--disable-slash-commands",
                        "--model",
                        request["model"],
                        "--print-timeout",
                        "300s",
                        "--print",
                        prompt,
                    ],
                    cwd=tmp,
                    capture_output=True,
                    encoding="utf8",
                    timeout=330,
                )
            check(proc.returncode == 0, "Author unavailable")
            freeze(dest, dict(token=digest(request), raw=proc.stdout))
        data = read(dest)
        check(data["token"] == digest(request), "Changed draft request")
        result = json.loads(data["raw"].strip().removeprefix("```json").removesuffix("```").strip())
        check(len(result) == len(payload), "Missing draft question")
        for i, row in enumerate(result):
            check(
                isinstance(row, list)
                and len(row) == 7
                and row[0] == i
                and all(
                    isinstance(v, str)
                    and v.strip()
                    and "\n" not in v
                    and "<|" not in v
                    and len(v) < 450
                    for v in row[1:]
                ),
                "Question format",
            )
            rows.append(row[1:])
        print("Authored", len(rows) * 5, flush=True)
    return rows


def prepare(block, authored, chunks, kinds=KINDS):
    sources = {}
    cases = []
    for group, (topic, *questions_) in zip(block, authored, strict=True):
        for cid, text in zip(group["ids"], group["texts"], strict=True):
            r = chunks[cid]
            check(prev.text(r) == text, "Changed passage")
            sources[cid] = {
                k: r[k] for k in ("version_id", "verbatim_text", "valid_from", "valid_to")
            }
        for kind, q in zip(kinds, questions_, strict=True):
            ids = group["ids"][:: 1 if int(digest(q)[0], 16) % 2 else -1]
            prompt = [f"Ngày hỏi {d.DAY:%d/%m/%Y}"]
            for name, cid in zip("AB", ids, strict=True):
                s = sources[cid]
                prompt.append(
                    f"{name} (hiệu lực từ {s['valid_from']}, đến trước {s['valid_to'] or 'chưa xác định'}). "
                    + " ".join(s["verbatim_text"].split())
                )
            prompt.append("Câu hỏi: " + q)
            target = {"both": "AB", "partial": "Q", "missing": "X"}.get(kind)
            if not target:
                target = "AB"[ids.index(group["ids"][int(kind == "two")])]
            cases.append(
                dict(
                    id=digest(q)[:16],
                    question=q,
                    kind=kind,
                    sources=ids,
                    prompt="\n".join(prompt),
                    topic=topic,
                    split=group["split"],
                    groups=group["groups"],
                    target=target,
                )
            )
    check(len({key(c["question"]) for c in cases}) == len(cases), "Repeated question")
    return dict(cases=cases, sources=sources)


def generate(folder, p, send):
    routes = t.routes_for(p, t.collect(folder, "route", t.request_rows(p, "route"), send))
    written = t.collect(folder, "write", t.request_rows(p, "write", routes=routes), send)
    base, _ = t.shorten(
        folder, p, routes, written, t.filter_again(p, t.build(p, routes, written)), send
    )
    changes = t.collect(
        folder / "style", "write", rev.requests(p, routes, base), send, extra=rev.STYLE
    )
    subset = p | dict(cases=[c for c in p["cases"] if c["id"] in changes])
    final = rev.apply_safe(base, t.filter_again(subset, t.build(subset, routes, changes)))
    freeze(folder / "final.json", final)
    return final


def run(index, send=None, export=False):
    path = ROOT / "design.json"
    plan = read(path) if send else design()
    freeze(path, plan)
    check(
        plan["question_prompt"] == PROMPT
        and plan["models"] == t.MODELS
        and teacher_ready(read(confirm.REPORT)),
        "Changed protocol",
    )
    check(not send or digest(plan) == send, "Changed inputs")
    print(digest(plan), len(plan["blocks"]), len(plan["remaining"]), flush=True)
    if export:
        return
    folder = ROOT / str(index)
    block = (plan["blocks"] + [plan["remaining"]])[index]
    authored = questions(folder, block, bool(send))
    chunks = plan["sources"]
    p = prepare(block, authored, chunks)
    freeze(folder / "pilot.json", p)
    generate(folder, p, bool(send))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--export", action="store_true")
    cli.add_argument("--send")
    cli.add_argument("--index", type=int, default=0)
    args = cli.parse_args()
    run(args.index, args.send, args.export)
