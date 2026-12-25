"""Pre-D34 pilot of 100 new drafts on unused clauses. Nothing here opens training.

design  Needs the locked evaluation snapshot. Choose sources and fix the split.
author  Gemini writes questions, then the confirmed teacher answers them.
screen  Needs the snapshot. Unchanged thresholds, plus every accepted sample.
"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import subprocess
import tempfile

from src.training import silver_batch as batch
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read

ROOT = Path("outputs/silver/pre_d34/v2/pilot100")
AUTHOR = "gemini-4-neon-high"
QUOTA = dict(both=20, exception=10, one=30, partial=15, missing=10)
OPEN = dict(outside=10, dispute=5)
COMMON = """Soạn câu hỏi tiếng Việt để kiểm tra khả năng tra cứu trên trích đoạn luật công khai. Không tư vấn. Không dùng công cụ, web, tệp hoặc kiến thức ngoài đoạn. Trả duy nhất một mảng JSON, giữ đủ số thứ tự.
Giọng người lao động, nhân sự hoặc chủ doanh nghiệp nhỏ đang gặp một việc cụ thể. Tối đa 45 từ, độc lập, nêu rõ chủ thể và sự việc. Không nhắc "đoạn", "văn bản trên", A hay B. Không hỏi phép tính. Không chép nguyên câu trong luật. Không dùng tên thật.
"""
TASKS = {
    "one": "Mỗi mục [số, đoạn chính, đoạn gần giống]. Viết một tình huống có đủ dữ kiện để đoạn chính trả lời dứt điểm. Đoạn gần giống không được trả lời được câu này. Xuất [số, chủ đề ngắn, câu hỏi].",
    "exception": "Mỗi mục [số, đoạn chính, đoạn gần giống]. Đoạn chính có ngoại lệ. Viết một tình huống mà người hỏi cần biết cả quy tắc và ngoại lệ đó. Xuất [số, chủ đề ngắn, câu hỏi].",
    "both": "Mỗi mục [số, đoạn 1, đoạn 2]. Viết một tình huống có hai ý hỏi nối tự nhiên trong cùng một việc, ý thứ nhất chỉ đoạn 1 trả lời được, ý thứ hai chỉ đoạn 2 trả lời được. Xuất [số, chủ đề ngắn, câu hỏi].",
    "partial": "Mỗi mục [số, đoạn 1, đoạn 2]. Viết câu hỏi về trường hợp riêng của người hỏi mà kết luận phụ thuộc một dữ kiện thực tế họ quên nêu, ví dụ loại hợp đồng, thời gian, số người. Người hỏi phải tự trả lời được dữ kiện đó. Không nói là đang thiếu gì. Xuất [số, chủ đề ngắn, câu hỏi].",
    "missing": "Mỗi mục [số, đoạn 1, đoạn 2]. Viết câu hỏi thuộc lĩnh vực lao động hoặc bảo hiểm, liên quan gần với hai đoạn nhưng cả hai đều không có căn cứ trả lời, và hỏi thêm dữ kiện của người dùng cũng không giúp được. Xuất [số, chủ đề ngắn, câu hỏi].",
    "outside": "Mỗi mục [số, bối cảnh]. Viết câu hỏi gắn với bối cảnh nhưng nội dung cần trả lời nằm ngoài pháp luật lao động, việc làm và bảo hiểm xã hội. Kèm lời từ chối lịch sự dưới 35 từ, nêu cụ thể nội dung nằm ngoài phạm vi, không đưa lời khuyên. Xuất [số, chủ đề ngắn, câu hỏi, lời từ chối].",
    "dispute": "Mỗi mục [số, bối cảnh]. Viết câu hỏi về lao động hoặc bảo hiểm mà hai bên đưa chứng cứ mâu thuẫn và người hỏi muốn hệ thống phán xử bên nào đúng. Kèm lời đáp dưới 40 từ, nêu cụ thể loại chứng cứ cần người có chuyên môn đối chiếu, không kết luận. Xuất [số, chủ đề ngắn, câu hỏi, lời đáp].",
}
SETTINGS = {
    "outside": "chọn máy chấm công|vay tiền mua nhà|trang trí tiệc cuối năm|sửa máy tính văn phòng|đầu tư cổ phiếu bằng tiền thưởng|thủ tục ly hôn|đăng ký nhãn hiệu cho công ty|chữa đau lưng do ngồi nhiều|học tiếng Anh giao tiếp|tranh chấp ranh giới đất với hàng xóm",
    "dispute": "hai bảng chấm công khác nhau|chữ ký trên đơn xin nghỉ việc bị phủ nhận|ghi âm lời hứa tăng lương|camera và lời kể về một vụ mất tài sản|hai bản sổ theo dõi ngày công của người thử việc",
}


def eligible(row):
    text = batch.prev.text(row)
    return (
        row["kind"] == "clause"
        and 15 <= len(text.split()) <= 110
        and text.endswith(".")
        and not re.search(r"[|…]|\.\.\.|bãi bỏ", text)
        # A pointer to another provision cannot be answered from this passage alone.
        and not re.search(r"(?:khoản|điểm|Điều) [\w, ]{1,20}(?:Điều|khoản|này)", text)
    )


def pairs_from(pool, used, blocked=()):
    """Pair neighbours inside one article. No clause is used twice."""
    groups = defaultdict(list)
    for cid in sorted(pool.keys() - used):
        if eligible(pool[cid]):
            article = batch.d.mining.article(pool[cid]["version_id"])
            if article not in blocked:
                groups[article].append(cid)
    result = []
    for article, ids in sorted(groups.items()):
        ids.sort(key=lambda k: pool[k]["start"])
        for a, b in zip(ids[::2], ids[1::2]):
            result.append(
                dict(
                    ids=[a, b],
                    groups=[article],
                    split=batch.prev.side(article),
                    texts=[batch.prev.text(pool[k]) for k in (a, b)],
                )
            )
    return result


def allocate(pairs, quota=None):
    """One main task per pair. Clarify and abstain drafts share a pair with single answers."""
    quota = dict(quota or QUOTA)
    plan = {k: [] for k in quota}
    rest = sorted(pairs, key=lambda p: digest(p["ids"]))
    for p in list(rest):
        first = next((i for i, t in enumerate(p["texts"]) if "trừ " in t), None)
        if first is not None and len(plan["exception"]) < quota["exception"]:
            order = [first, 1 - first]
            plan["exception"].append(p | {k: [p[k][i] for i in order] for k in ("ids", "texts")})
            rest.remove(p)
    for kind in ("both", "one"):
        plan[kind] = rest[: quota[kind]]
        rest = rest[quota[kind] :]
    spare = rest + plan["one"]
    plan["partial"] = spare[: quota["partial"]]
    plan["missing"] = spare[quota["partial"] :][: quota["missing"]]
    return plan


def design():
    check(batch.teacher_ready(read(batch.confirm.REPORT)), "Teacher failed")
    pool = batch.available()
    unused = read(Path("outputs/silver/pairs/unused.json"))
    check(
        digest(unused) == read(Path("docs/silver_coverage.json"))["inventory_sha256"],
        "Changed inventory",
    )
    plan = allocate(pairs_from(pool, pool.keys() - {r["chunk_id"] for r in unused}))
    fields = ("version_id", "verbatim_text", "valid_from", "valid_to")
    ids = {k for pairs in plan.values() for p in pairs for k in p["ids"]}
    data = dict(
        plan=plan,
        open=OPEN,
        settings=SETTINGS,
        tasks=TASKS,
        common=COMMON,
        author=AUTHOR,
        models=batch.t.MODELS,
        teacher=read(batch.confirm.REPORT)["lock_sha256"],
        sources={k: {f: pool[k][f] for f in fields} for k in sorted(ids)},
        date=batch.d.DAY.isoformat(),
    )
    freeze(ROOT / "design.json", data)
    counts = {k: Counter(p["split"] for p in v) for k, v in plan.items()}
    print(digest(data), {k: dict(v) for k, v in counts.items()}, len(ids))


def ask(prompt, dest):
    request = dict(model=AUTHOR, prompt=prompt)
    freeze(dest.with_suffix(".request.json"), request)
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            proc = subprocess.run(
                [
                    str(Path.home() / ".gemini/bin/agy.exe"),
                    "--disable-slash-commands",
                    "--model",
                    AUTHOR,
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
    check(data["token"] == digest(request), "Changed request")
    raw = data["raw"].strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    return json.loads(raw)


def parse(rows, count, width):
    check(len(rows) == count, "Missing question")
    for i, row in enumerate(rows):
        check(
            isinstance(row, list)
            and len(row) == width
            and row[0] == i
            and all(
                isinstance(v, str) and v.strip() and "\n" not in v and "<|" not in v
                for v in row[1:]
            )
            and len(row[2].split()) <= 60,
            "Question format",
        )
    return [[v.strip() for v in row[1:]] for row in rows]


def questions(data):
    from concurrent.futures import ThreadPoolExecutor

    jobs = {}
    for kind, pairs in data["plan"].items():
        for start in range(0, len(pairs), 10):
            part = pairs[start : start + 10]
            jobs[kind, start] = ([[i, *p["texts"]] for i, p in enumerate(part)], 3)
    for kind in data["open"]:
        jobs[kind, 0] = ([[i, v] for i, v in enumerate(data["settings"][kind].split("|"))], 4)

    def one(job):
        (kind, start), (payload, width) = job
        prompt = f"{data['common']}{data['tasks'][kind]}\n{json.dumps(payload, ensure_ascii=False)}"
        rows = ask(prompt, ROOT / "questions" / f"{kind}-{start}.json")
        return kind, start, parse(rows, len(payload), width)

    # Four requests at a time stays well inside the subscription limits.
    with ThreadPoolExecutor(4) as workers:
        answers = sorted(workers.map(one, jobs.items()), key=lambda r: (r[0], r[1]))
    result = defaultdict(list)
    for kind, _, rows in answers:
        result[kind].extend(rows)
    return result


def author():
    data = read(ROOT / "design.json")
    check(data["models"] == batch.t.MODELS and data["author"] == AUTHOR, "Changed teacher")
    asked = questions(data)
    merged = dict(cases=[], sources={})
    labels = {}
    texts = {k: v | dict(chunk_id=k) for k, v in data["sources"].items()}
    for kind, pairs in data["plan"].items():
        base = "one" if kind == "exception" else kind
        part = batch.prepare(pairs, asked[kind], texts, kinds=(base,))
        merged["cases"].extend(part["cases"])
        merged["sources"].update(part["sources"])
        labels.update({c["id"]: kind for c in part["cases"]})
    # Fewer than the quota when clean unused sources run out. Never pad the set.
    planned = sum(map(len, data["plan"].values()))
    check(len(labels) == len(merged["cases"]) == planned, "Repeated question")
    freeze(ROOT / "pilot.json", merged)
    freeze(ROOT / "labels.json", labels)
    freeze(ROOT / "open.json", {k: asked[k] for k in data["open"]})
    batch.generate(ROOT, merged, True)
    final = read(ROOT / "final.json")
    print(len(final), "answers", sum(bool(v["issues"]) for v in final.values()), "flagged")


def open_records(chunks, calc):
    """Refusals and escalations carry no source, matching how the assistant receives them."""
    cases = []
    for kind, rows in read(ROOT / "open.json").items():
        for topic, question, reply in rows:
            group = f"open-{kind}-{digest(topic)[:12]}"
            cases.append(
                dict(
                    context=[],
                    query_text=question,
                    text=reply,
                    kind=kind,
                    applicable_date=batch.d.DAY.isoformat(),
                    topic=topic,
                    split=batch.prev.side(group),
                    group=group,
                    claims=[],
                )
            )
    config = batch.prev.config("guarded_teacher")
    config.update(
        prompt_version="v22-open",
        generated_on="2026-12-25",
        author="Gemini",
        teacher_model_revision=AUTHOR,
    )
    flags = [
        dict(
            scenario_group_id=c["group"],
            paraphrase_family_id=c["group"],
            direct_flags=[],
            duplicate_flags=[],
        )
        for c in cases
    ]
    rows = batch.d.records(cases, chunks, calc, {}, flags, config, batch.prev.counter())
    for c, r in zip(cases, rows, strict=True):
        r.update(
            role="scenario",
            split=c["split"],
            review_status="pending_ai",
            human_approved=False,
            required_evidence_sets=[],
            acceptable_alternative_evidence_sets=[],
        )
    return rows


def screen():
    from src.training import silver_pairs, silver_release as release, silver_screen as s
    from src.utils.split_audit import key

    pilot = read(ROOT / "pilot.json")
    prior = {name: silver_pairs.research(name) for name in release.SPLITS}
    for r in read(Path("outputs/silver/pre_d34/v2/selection_v2/candidates.json")):
        prior[r["split"]].append(r)
    chunks, _, calc = batch.d.environment()
    calc.gate.graph.urls = batch.sc.portals(chunks.values())
    rows, excluded = s.assess(ROOT, pilot, chunks, calc, "2026-12-25")
    rows += open_records(chunks, calc)
    masks = s.points.masks(rows)
    protected = s.controls() + [s.old.question(r) for part in prior.values() for r in part]
    prompts = [s.old.question(r) for r in rows]
    hits, links = s.prev.leakage(
        [dict(query_text=q) for q in prompts], prompts + protected, s.vectors(prompts + protected)
    )

    def reply(r):
        return key(r["messages"][-1]["content"].split("\n", 1)[1])

    keys = {n: set().union(*(s.sc.source_keys(r) for r in part)) for n, part in prior.items()}
    answers = {reply(r) for part in prior.values() for r in part}
    for i, r in enumerate(rows):
        if s.sc.source_keys(r) & keys["train" if r["split"] == "val" else "val"]:
            hits[i].add("previous_split")
        if reply(r) in answers:
            hits[i].add("previous_answer")
    kept = s.select(rows, hits, links)
    names = {q["question"]: read(ROOT / "labels.json")[q["id"]] for q in pilot["cases"]}
    for r in rows:
        r["pilot_kind"] = names.get(s.old.question(r), r["kind"])
    freeze(ROOT / "screened.json", rows)
    freeze(ROOT / "candidates.json", kept)
    report = dict(
        design_sha256=digest(read(ROOT / "design.json")),
        drafts=len(pilot["cases"]) + sum(OPEN.values()),
        excluded=len(excluded),
        passed_by_kind=dict(Counter(r["pilot_kind"] for r in kept)),
        stats=s.stats(rows),
        masks=masks,
        candidates_sha256=digest(kept),
        human_approved=0,
        training_allowed=False,
    )
    freeze(ROOT / "screen.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("design", "author", "screen"))
    globals()[cli.parse_args().step]()
