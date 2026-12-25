"""Pre-D34. Better answers from the same local model: whole clauses and a stricter request.

`develop` runs on the Dev questions the frozen router already sends to the generator.
configs/answer_fresh.tsv is locked before `freeze` and scored once.
"""

import argparse
import csv
from hashlib import sha256
import inspect
import json
from pathlib import Path
import random

from src.training import answer_context, colab_run, dev_generate as gen, router_e2e as e2e
from src.training import router_checklist as checklist, router_llm as base
from src.training.teacher_pilot import freeze as save, read

ROOT = base.ROOT / "answer"
CASES = Path("configs/answer_fresh.tsv")
LOCK = "cacc7cff28cca60fd74e2d046c6b22b1750c258e2b91d3d168c0c5c9c27f1183"
BUDGET, WHOLE = 1800, 450
MAX_NEW = 420
RULES = """Bạn trả lời câu hỏi về pháp luật lao động, bảo hiểm xã hội và việc làm Việt Nam. Chỉ dùng các trích đoạn luật được cung cấp, chúng đang có hiệu lực vào thời điểm được hỏi.
- Chọn khoản, điểm đúng với người và hoàn cảnh trong câu hỏi. Bỏ qua trích đoạn nói về đối tượng hoặc việc khác.
- Trả lời thẳng câu hỏi trước: có hay không, bao nhiêu, ai, bao lâu. Sau đó nêu điều kiện và ngoại lệ có trong trích đoạn.
- Câu hỏi có nhiều ý thì trả lời đủ từng ý.
- Giữ đúng con số, tỷ lệ, thời hạn và chữ "ít nhất", "tối đa", "không quá" như trong trích đoạn.
- Không thêm điều trích đoạn không nói. Không nêu ngày hiệu lực nếu không được hỏi. Ý nào không có căn cứ trong trích đoạn thì nói rõ là chưa có căn cứ.
"""
DIRECT = RULES + "Viết tiếng Việt, tối đa 90 từ, chỉ viết câu trả lời."
QUOTE = RULES + """Viết đúng hai phần:
Căn cứ: chép nguyên văn những câu trong trích đoạn quyết định câu trả lời, kèm số điều, khoản, điểm.
Trả lời: câu trả lời bằng tiếng Việt, tối đa 90 từ, chỉ dựa vào phần căn cứ vừa chép."""
ARMS = {
    "direct": (DIRECT, None),
    "quote": (QUOTE, 'root ::= "Căn cứ: " [^\\n] [^\\x00]* "\\nTrả lời: " [^\\n] [^\\x00]*'),
}


def renderer(system):
    def render(record):
        text = (
            f"Trích đoạn luật:\n{record['can_cu']}\n\n"
            f"Ngày hỏi: {record['ngay_hoi']}\nCâu hỏi: {record['cau_hoi']}"
        )
        return [dict(role="system", content=system), dict(role="user", content=text)]

    return render


def contexts(rows, ranked, store):
    """rows need query_text, query_date and applicable_date."""
    from src.rag.expansion import Expander
    from src.utils import ablation_dev as dev

    library, count = answer_context.Library(store.chunks), Expander.local(store).count
    records = []
    for r in rows:
        ids = library.select(
            ranked[r["sample_id"]], r["query_text"], dev.day(r), count, BUDGET, WHOLE
        )
        records.append(
            dict(ngay_hoi=r["query_date"], cau_hoi=r["query_text"], can_cu=library.render(ids), ids=ids)
        )
    return records


def request(records, arm, folder):
    system, grammar = ARMS[arm]
    return colab_run.request(
        records, folder, render=renderer(system), system=system, max_new=MAX_NEW,
        grammar=grammar, retrieval="whole-clauses",
    )


def split(text):
    """Shown answer and quoted basis."""
    basis, found, answer = text.partition("\nTrả lời: ")
    return (answer.strip(), basis.removeprefix("Căn cứ: ").strip()) if found else (text.strip(), "")


def dev_records():
    from src.rag.vector_store import VectorStore
    from src.utils import ablation_dev as dev, full_generation_d25 as d25

    path = ROOT / "dev_records.json"
    if path.exists():
        return read(path)
    rows = d25.load_dev_rows()
    plans = read(checklist.ROOT / "e2e" / "outputs.json")["plans"]
    known = read(dev.ROOT / "rankings.json")
    answered = [
        r | dict(applicable_date=p["day"], index=i)
        for i, (r, p) in enumerate(zip(rows, plans, strict=True))
        if p["action"] == "answer"
    ]
    e2e.ROOT = checklist.ROOT / "e2e"
    with VectorStore() as store:
        todo = [
            r for r in answered
            if r["sample_id"] not in known["both"]
            or rows[r["index"]]["applicable_date"] != r["applicable_date"]
        ]
        ranked = {
            s: known["both"][s] + [c for c in known["E4"][s][:25] if c not in known["both"][s]]
            for s in known["both"]
        } | (e2e.retrieve(todo, store, rest=True) if todo else {})
        records = contexts(answered, ranked, store)
    ROOT.mkdir(parents=True, exist_ok=True)
    save(path, [r | dict(index=a["index"]) for r, a in zip(records, answered, strict=True)])
    return read(path)


def develop(_):
    """Every arm in one Colab session, so that the arms share one backend."""
    records = dev_records()
    colab_run.run([request(records, a, ROOT / "dev_colab" / a) for a in ARMS], ROOT / "colab_dev")


def load():
    raw = CASES.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != LOCK:
        raise ValueError("Locked questions changed")
    return list(csv.DictReader(raw.decode("utf8").splitlines(), delimiter="\t"))


def fingerprint(arm):
    parts = [ARMS[arm][0], str(ARMS[arm][1]), str((BUDGET, WHOLE, MAX_NEW))]
    parts += [inspect.getsource(f) for f in (renderer, contexts, split)]
    parts.append(Path(answer_context.__file__).read_text("utf8"))
    return sha256("\n".join(parts).encode()).hexdigest()


def freeze(arm):
    save(ROOT / "frozen.json", dict(arm=arm, answer=fingerprint(arm)))
    print(fingerprint(arm))


def confirm(arm):
    """Old and new answer steps on the same locked questions, reranked passages and date."""
    from src.rag.vector_store import VectorStore
    from src.training.router_fresh import AS_OF
    from src.utils import full_generation_d25 as d25

    if read(ROOT / "frozen.json") != dict(arm=arm, answer=fingerprint(arm)):
        raise ValueError("Answer step changed after freeze")
    rows = [
        dict(sample_id=f"answer-{i:02}", query_text=r["question"], query_date=str(AS_OF),
             applicable_date=str(AS_OF))
        for i, r in enumerate(load())
    ]
    e2e.ROOT = folder = ROOT / "confirm"
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / "records.json").exists():
        with VectorStore() as store:
            before, ranked = e2e.retrieve(rows, store), e2e.retrieve(rows, store, rest=True)
            old = [
                dict(ngay_hoi=r["query_date"], cau_hoi=r["query_text"],
                     can_cu=d25.context_entries(before[r["sample_id"]], store.chunks, AS_OF))
                for r in rows
            ]
            save(folder / "records.json", dict(old=old, new=contexts(rows, ranked, store)))
    records = read(folder / "records.json")
    old = colab_run.request(
        records["old"], folder / "old", render=gen.messages, system=gen.SYSTEM,
        max_new=gen.MAX_NEW, grammar=e2e.GRAMMAR, retrieval="E6-best-router",
    )
    colab_run.run([old, request(records["new"], arm, folder / "new")], ROOT / "colab_confirm")


def shuffled(pairs, seed=20261226):
    """Answers for grading, without the name of the step that wrote them."""
    order = random.Random(seed)
    for i, texts in enumerate(pairs):
        names = list(texts)
        order.shuffle(names)
        yield i, names, [texts[n] for n in names]


def answers(folder, n):
    """Answer text without the action line or the quoted basis, and whether it was cut off."""
    made = [read(folder / f"{i:03}.json") for i in range(n)]
    return [(split(p["text"].removeprefix("answer\n"))[0], p["truncated"]) for p in made]


def packet():
    """Locked answers for grading, without arm names."""
    folder, rows = ROOT / "confirm", load()
    texts = {n: answers(folder / n, len(rows)) for n in ("old", "new")}
    key = {}
    for i, names, pair in shuffled([{n: texts[n][k] for n in texts} for k in range(len(rows))]):
        key[str(i)] = names
        print(f"#{i} {rows[i]['question']}\n R: {rows[i]['reference']}")
        for label, (text, cut) in zip("ab", pair, strict=True):
            print(f" {label}{'(CUT)' if cut else ''}: {' '.join(text.split())}")
    save(folder / "key.json", key)


def report():
    """Dev pipeline and locked comparison. Dev was used to choose the arm.

    The new Dev answers were graded in a later session with a slightly looser standard.
    `before_same_standard` applies that standard to the earlier answers.
    """
    from collections import Counter

    from src.training.router_fresh import wilson
    from src.utils import full_generation_d25 as d25

    rows, records = d25.load_dev_rows(), dev_records()
    earlier = checklist.ROOT / "e2e"
    outputs = read(earlier / "outputs.json")["outputs"]
    marks = read(earlier / "packet.json")["inherited"] | read(earlier / "marks.json")["marks"]
    graded = read(ROOT / "dev" / "marks.json")["marks"]
    result = dict(schema="pre-d34-answer-v1", reviewer="Claude (AI)", human_approved=0, dev={})
    lenient = {str(records[k]["index"]): "A" for k in read(ROOT / "dev" / "regrade.json")["now_accepted"]}
    for arm in ("before", "before_same_standard", *ARMS):
        current = marks | (lenient if arm == "before_same_standard" else {})
        if arm in ARMS:
            current |= {str(r["index"]): graded[arm][str(k)] for k, r in enumerate(records)}
        hits, total = Counter(), Counter()
        for i, (row, out) in enumerate(zip(rows, outputs, strict=True)):
            goal = row["expected_action"]
            total[goal] += 1
            hits[goal] += out["action"] == goal and d25.flags(current[str(i)])["correct"]
        done = sum(hits.values())
        result["dev"][arm] = dict(
            success=done, n=len(rows), ci95=wilson(done, len(rows)),
            by_action={a: [hits[a], total[a]] for a in total},
        )
    locked = read(ROOT / "confirm" / "marks.json")["marks"]
    result["confirm"] = dict(questions=LOCK, answer_step=read(ROOT / "frozen.json")["answer"])
    for arm, each in locked.items():
        good = sum(m == "A" for m in each.values())
        result["confirm"][arm] = dict(
            correct=good, n=len(each), ci95=wilson(good, len(each)), marks=dict(Counter(each.values()))
        )
    pairs = Counter((locked["old"][i] == "A", locked["new"][i] == "A") for i in locked["old"])
    result["confirm"]["only_new_correct"] = pairs[False, True]
    result["confirm"]["only_old_correct"] = pairs[True, False]
    Path("docs/answers_pre_d34.json").write_text(json.dumps(result, indent=1) + "\n", "utf8")
    print({a: v["success"] for a, v in result["dev"].items()}, result["confirm"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("develop", "freeze", "confirm", "packet", "report"))
    cli.add_argument("--arm", choices=tuple(ARMS), default="direct")
    args = cli.parse_args()
    arguments = () if args.step in ("packet", "report") else (args.arm,)
    globals()[args.step](*arguments)
