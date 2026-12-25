"""Pre-D34 expansion waves toward the 1,500 minimum. Nothing here opens training.

open     Gemini writes refusal, escalation, clarification and no-source drafts from topic seeds.
sourced  Gemini writes questions on self-contained clauses, then the confirmed teacher answers.

Each action appears both with and without passages, so an empty context cannot
become a shortcut for refusing.
"""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from src.training import silver_batch as batch, silver_pilot100 as pilot
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read
from src.utils.split_audit import grams

BASE = Path("outputs/silver/pre_d34/v3")
SEEDS = Path("configs/silver_wave.json")
KINDS = dict(outside="outside", dispute="dispute", clarify="partial", abstain="missing")
SIZE = 10
RULES = """Soạn dữ liệu tiếng Việt cho hệ thống tra cứu pháp luật lao động, việc làm, bảo hiểm xã hội Việt Nam. Không dùng công cụ, web hay tệp. Trả duy nhất một mảng JSON, giữ đủ số thứ tự.
Mỗi mục là [số, chủ đề]. Với mỗi chủ đề soạn HAI câu hỏi khác hẳn nhau về người hỏi, sự việc và cách mở câu. Xuất [số, câu hỏi 1, lời đáp 1, câu hỏi 2, lời đáp 2].
Câu hỏi 15 đến 45 từ, giọng đời thường, độc lập, có sự việc cụ thể. Không phải câu nào cũng mở bằng "Tôi là". Không dùng tên thật, không nêu số điều luật.
Lời đáp dưới 40 từ, một đoạn, đổi cách diễn đạt giữa các mục, nói đúng vào sự việc, không nêu quy định hay con số pháp luật nào.
"""
TASKS = dict(
    outside="Câu hỏi cần kiến thức ngoài pháp luật lao động, việc làm và bảo hiểm xã hội, dù người hỏi có thể đang đi làm. Lời đáp từ chối lịch sự, gọi tên cụ thể phần nằm ngoài phạm vi và không khuyên nội dung đó.",
    dispute="Hai bên trong quan hệ lao động đưa chứng cứ mâu thuẫn và người hỏi muốn hệ thống phán ai đúng. Câu hỏi nêu rõ cả hai chứng cứ. Lời đáp không kết luận, nêu đúng loại chứng cứ trong câu hỏi cần người có chuyên môn đối chiếu.",
    clarify="Người hỏi muốn biết quyền lợi hay nghĩa vụ của chính mình nhưng quên nêu đúng một dữ kiện thực tế làm thay đổi kết luận. Dữ kiện đó phải là điều họ tự biết, như loại hợp đồng, thời gian làm việc, ngày sự việc, ai là bên quyết định. Lời đáp chỉ là một câu hỏi lại về dữ kiện đó, kết thúc bằng dấu hỏi. Không hỏi điều đã có trong câu hỏi, không yêu cầu họ tự phân loại pháp lý.",
    abstain="Câu hỏi về một quy định chung, đã đủ rõ và không phụ thuộc dữ kiện riêng của người hỏi. Lời đáp nói chưa có căn cứ được cung cấp để trả lời đúng nội dung được hỏi, gọi tên nội dung đó, không đoán và không hỏi lại.",
)


def parse(rows, count):
    check(len(rows) == count, "Missing topic")
    result = []
    for i, row in enumerate(rows):
        check(
            isinstance(row, list)
            and len(row) == 5
            and row[0] == i
            and all(
                isinstance(v, str) and v.strip() and "\n" not in v and "<|" not in v
                for v in row[1:]
            ),
            "Draft format",
        )
        result.append([v.strip() for v in row[1:]])
    return result


def nearest(question, side, clauses):
    """Closest clause on the same side by shared character grams, as a realistic distractor."""
    target = grams(question)

    def affinity(item):
        return len(target & item[1]) / len(target | item[1]), item[0]

    return max((c for c in clauses if c[2] == side), key=affinity)[0]


def attach(kind, topics, drafts, clauses):
    """The second question of every topic gets passages. Topics never cross the split."""
    cases = []
    for topic, (q1, a1, q2, a2) in zip(topics, drafts, strict=True):
        group = f"wave-{kind}-{digest(topic)[:12]}"
        side = batch.prev.side(group)
        for n, (q, a) in enumerate(((q1, a1), (q2, a2))):
            cases.append(
                dict(
                    context=[nearest(q, side, clauses)] if n else [],
                    query_text=q,
                    text=a,
                    kind=KINDS[kind],
                    applicable_date=batch.d.DAY.isoformat(),
                    topic=topic,
                    split=side,
                    group=group,
                    claims=[],
                )
            )
    return cases


def open_drafts():
    root = BASE / "open"
    (root / "requests").mkdir(parents=True, exist_ok=True)
    seeds = read(SEEDS)
    pool = batch.available()
    clauses = [
        (k, grams(batch.prev.text(r)), batch.prev.side(batch.d.mining.article(r["version_id"])))
        for k, r in sorted(pool.items())
        if pilot.eligible(r)
    ]
    jobs = [(k, i, v[i : i + SIZE]) for k, v in seeds.items() for i in range(0, len(v), SIZE)]

    def one(job):
        kind, start, topics = job
        payload = json.dumps([[i, t] for i, t in enumerate(topics)], ensure_ascii=False)
        rows = pilot.ask(
            f"{RULES}{TASKS[kind]}\n{payload}", root / "requests" / f"{kind}-{start}.json"
        )
        return attach(kind, topics, parse(rows, len(topics)), clauses)

    with ThreadPoolExecutor(4) as workers:
        cases = [c for part in workers.map(one, jobs) for c in part]
    freeze(root / "cases.json", cases)
    print(len(cases), Counter((c["kind"], bool(c["context"]), c["split"]) for c in cases))


SOURCED = dict(
    one=pilot.TASKS["one"]
    + " Câu hỏi phải nêu đủ đối tượng và phạm vi để người đọc biết đang hỏi về quy định nào.",
    partial=pilot.TASKS["partial"]
    + " Chỉ thiếu đúng một dữ kiện và biết dữ kiện đó là đủ kết luận. Không chọn dữ kiện là tiêu chuẩn kỹ thuật, thẩm quyền cơ quan hay kết luận pháp lý.",
    missing=pilot.TASKS["missing"]
    + " Hỏi về một chi tiết cụ thể của đúng sự việc trong đoạn, tránh câu chung chung về mức phạt, hồ sơ hay thời hạn.",
)


def pick(pool, usage, count):
    """Neighbouring clauses inside one article, least used first, spread over documents."""
    groups = defaultdict(list)
    for cid, r in sorted(pool.items()):
        if pilot.eligible(r):
            groups[batch.d.mining.article(r["version_id"])].append(cid)
    pairs = []
    for article, ids in sorted(groups.items()):
        ids.sort(key=lambda k: pool[k]["start"])
        for a, b in zip(ids[::2], ids[1::2]):
            pairs.append(
                dict(
                    ids=[a, b],
                    groups=[article],
                    split=batch.prev.side(article),
                    texts=[batch.prev.text(pool[k]) for k in (a, b)],
                )
            )
    seen = Counter()
    chosen = []
    while pairs and len(chosen) < count:
        best = min(
            pairs,
            key=lambda p: (
                seen[pool[p["ids"][0]]["doc_number"]]
                + sum(usage[pool[k]["version_id"]] for k in p["ids"]),
                digest(p["ids"]),
            ),
        )
        pairs.remove(best)
        seen[pool[best["ids"][0]]["doc_number"]] += 1
        chosen.append(best)
    return chosen


def sourced(name="s1", count=60, skip=0):
    from src.training import silver_merge

    root = BASE / name
    (root / "questions").mkdir(parents=True, exist_ok=True)
    path = root / "design.json"
    if not path.exists():
        pool = batch.available()
        usage = Counter(
            s["version_id"]
            for side in ("train", "val")
            for r in silver_merge.research(side)
            for s in r["sources"]
        )
        pairs = pick(pool, usage, skip + count)[skip:]
        fields = ("version_id", "verbatim_text", "valid_from", "valid_to")
        ids = sorted({k for p in pairs for k in p["ids"]})
        freeze(
            path,
            dict(
                pairs=pairs,
                tasks=SOURCED,
                models=batch.t.MODELS,
                sources={k: {f: pool[k][f] for f in fields} for k in ids},
            ),
        )
    plan = read(path)
    check(plan["models"] == batch.t.MODELS and plan["tasks"] == SOURCED, "Changed protocol")
    jobs = [(k, i) for k in SOURCED for i in range(0, len(plan["pairs"]), SIZE)]

    def one(job):
        kind, start = job
        part = plan["pairs"][start : start + SIZE]
        payload = json.dumps([[i, *p["texts"]] for i, p in enumerate(part)], ensure_ascii=False)
        rows = pilot.ask(
            f"{pilot.COMMON}{SOURCED[kind]}\n{payload}",
            root / "questions" / f"{kind}-{start}.json",
        )
        return kind, pilot.parse(rows, len(part), 3)

    asked = defaultdict(list)
    with ThreadPoolExecutor(4) as workers:
        for kind, rows in workers.map(one, jobs):
            asked[kind].extend(rows)
    texts = {k: v | dict(chunk_id=k) for k, v in plan["sources"].items()}
    merged = dict(cases=[], sources={})
    for kind in SOURCED:
        part = batch.prepare(plan["pairs"], asked[kind], texts, kinds=(kind,))
        merged["cases"].extend(part["cases"])
        merged["sources"].update(part["sources"])
    check(len({c["id"] for c in merged["cases"]}) == len(merged["cases"]), "Repeated question")
    freeze(root / "pilot.json", merged)
    batch.generate(root, merged, True)
    final = read(root / "final.json")
    print(len(final), "answers", sum(bool(v["issues"]) for v in final.values()), "flagged")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("open", "sourced"))
    cli.add_argument("--name", default="s1")
    cli.add_argument("--count", type=int, default=60)
    cli.add_argument("--skip", type=int, default=0)
    args = cli.parse_args()
    if args.step == "open":
        open_drafts()
    else:
        sourced(args.name, args.count, args.skip)
