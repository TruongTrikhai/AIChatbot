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

from src.rag import answer_context
from src.rag.answer_writer import renderer
from src.training import colab_run, dev_generate as gen, router_e2e as e2e
from src.training import router_checklist as checklist, router_llm as base
from src.training.teacher_pilot import freeze as save, read

ROOT = base.ROOT / "answer"
CASES = Path("configs/answer_fresh.tsv")
LOCK = "cacc7cff28cca60fd74e2d046c6b22b1750c258e2b91d3d168c0c5c9c27f1183"
# A second file, locked before any larger model was tried.
FINAL = Path("configs/answer_confirm.tsv")
FINAL_LOCK = "d822b1e7451a3e0c79657ff19e9bfc3b5b1c25f7660392526ba8e2b1f3b96e4d"
ADOPT = "more complete answers than the current step, exact paired p < 0.05, no more wrong answers"
MAX_NEW = 420
# As scored. `answer_refine` later changed the exceptions line and the length for production.
BUDGET, WHOLE = 1800, 450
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

# Larger generators, tried on Dev and on the locked questions that were already used.
TRIALS = {
    "qwen2.5-14b": dict(
        q25_direct=("direct", {}),
        q25_quote=("quote", {}),
    ),
    "qwen3-14b": dict(
        q3_direct=("direct", dict(context=8192, parallel=4, thinking=False)),
        q3_think=("direct", dict(context=8192, parallel=4, thinking=True, max_new=3000)),
    ),
}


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


def request(records, arm, folder, **model):
    system, grammar = ARMS[arm]
    return colab_run.request(
        records, folder, render=renderer(system), system=system, grammar=grammar,
        retrieval="whole-clauses", **(dict(max_new=MAX_NEW) | model),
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


def trial(larger):
    """One larger model on the 89 Dev and 42 used questions, with unchanged evidence."""
    records = dev_records() + read(ROOT / "confirm" / "records.json")["new"]
    sets = [
        request(records, arm, ROOT / "trial" / name, larger=larger, **options)
        for name, (arm, options) in TRIALS[larger].items()
    ]
    colab_run.run(sets, ROOT / ("colab_" + larger), minutes=90)


def load(path=CASES, lock=LOCK):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != lock:
        raise ValueError("Locked questions changed")
    return list(csv.DictReader(raw.decode("utf8").splitlines(), delimiter="\t"))


def fingerprint(arm):
    parts = [ARMS[arm][0], str(ARMS[arm][1]), str((BUDGET, WHOLE, MAX_NEW))]
    parts += [inspect.getsource(f) for f in (renderer, contexts, split)]
    # The module moved to src/rag after the freeze. Only this import line changed.
    parts.append(Path(answer_context.__file__).read_text("utf8").replace(
        "from src.rag.evidence import _active as active",
        "from src.utils.full_generation_d25 import active",
    ))
    return sha256("\n".join(parts).encode()).hexdigest()


def freeze(arm):
    save(ROOT / "frozen.json", dict(arm=arm, answer=fingerprint(arm)))
    print(fingerprint(arm))


def _locked(questions, folder):
    """Evidence for the old and the new step on the same questions, passages and date."""
    from src.rag.vector_store import VectorStore
    from src.training.router_fresh import AS_OF
    from src.utils import full_generation_d25 as d25

    rows = [
        dict(sample_id=f"answer-{i:02}", query_text=r["question"], query_date=str(AS_OF),
             applicable_date=str(AS_OF))
        for i, r in enumerate(questions)
    ]
    e2e.ROOT = folder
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
    return records, old


def confirm(arm):
    """Old and new answer steps on the first locked file."""
    if read(ROOT / "frozen.json") != dict(arm=arm, answer=fingerprint(arm)):
        raise ValueError("Answer step changed after freeze")
    folder = ROOT / "confirm"
    records, old = _locked(load(), folder)
    colab_run.run([old, request(records["new"], arm, folder / "new")], ROOT / "colab_confirm")


def _choice(name):
    """A larger-model arm, with everything that decides its answers."""
    larger = next(k for k, arms in TRIALS.items() if name in arms)
    arm, options = TRIALS[larger][name]
    frozen = dict(name=name, answer=fingerprint(arm), options=options, model=colab_run.LARGER[larger],
                  adopt=ADOPT)
    return larger, arm, options, frozen


def freeze_final(name):
    if (ROOT / "final" / "records.json").exists():
        raise ValueError("The locked file was already used")
    (ROOT / "final").mkdir(parents=True, exist_ok=True)
    save(ROOT / "final" / "frozen.json", _choice(name)[-1])


def final(name, gpu=None):
    """The chosen larger model and the current step on the second locked file, once."""
    larger, arm, options, frozen = _choice(name)
    folder = ROOT / "final"
    if read(folder / "frozen.json") != frozen:
        raise ValueError("Answer step changed after freeze")
    records, old = _locked(load(FINAL, FINAL_LOCK), folder)
    # One model per session.
    new = request(records["new"], arm, folder / "new", larger=larger, gpu=gpu, **options)
    colab_run.run([new], ROOT / "colab_final_new", minutes=90)
    colab_run.run([old], ROOT / "colab_final_old")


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


def _final_result():
    """The second locked file, and the same answers behind the model router in `Baseline`."""
    from collections import Counter
    from math import comb

    from src.training.router_fresh import wilson

    folder = ROOT / "final"
    marks, frozen = read(folder / "marks.json")["marks"], read(folder / "frozen.json")
    result = dict(questions=FINAL_LOCK, answer_step=frozen["answer"], model=frozen["model"]["model"], adopt=ADOPT)
    for arm, each in marks.items():
        good = sum(m == "A" for m in each.values())
        result[arm] = dict(
            correct=good, n=len(each), ci95=wilson(good, len(each)), marks=dict(Counter(each.values()))
        )
    pairs = Counter((marks["old"][q] == "A", marks["new"][q] == "A") for q in marks["old"])
    gained, lost = pairs[False, True], pairs[True, False]
    n = gained + lost
    result |= dict(
        only_new_correct=gained, only_old_correct=lost,
        exact_p=round(min(1, 2 * sum(comb(n, k) for k in range(min(gained, lost) + 1)) / 2**n), 4),
    )
    # The questions had already been used when the router read them.
    chain = read(folder / "chain.json")
    result["with_router"] = dict(
        actions=dict(Counter(r["action"] for r in chain)),
        **{arm: dict(Counter(marks[arm][f"q{i}"] for i, r in enumerate(chain) if r["action"] == "answer"))
           for arm in marks},
    )
    return result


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
    result["trial_used_questions"] = {
        arm: dict(Counter(each.values())) for arm, each in read(ROOT / "trial" / "marks.json")["marks"].items()
    }
    result["final"] = _final_result()
    Path("docs/answers_pre_d34.json").write_text(json.dumps(result, indent=1) + "\n", "utf8")
    print({a: v["success"] for a, v in result["dev"].items()}, result["confirm"], result["final"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=(
        "develop", "freeze", "confirm", "packet", "report", "trial", "freeze_final", "final"))
    cli.add_argument("--arm", choices=tuple(ARMS), default="direct")
    cli.add_argument("--larger", choices=tuple(TRIALS))
    cli.add_argument("--name", choices=[n for arms in TRIALS.values() for n in arms])
    cli.add_argument("--gpu", choices=("T4", "L4", "G4", "A100"), help="default: by model size")
    args = cli.parse_args()
    given = dict(packet=(), report=(), trial=(args.larger,), freeze_final=(args.name,), final=(args.name, args.gpu))
    globals()[args.step](*given.get(args.step, (args.arm,)))
