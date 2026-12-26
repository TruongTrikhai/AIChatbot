"""Pre-D34. Stop the 14B answer step from adding exceptions, and escalate less often.

The first prompt asks for conditions and exceptions, and about half of the faulty answers on
the last locked file add one that does not apply. `develop` compares two prompts on 48 of
the 100 questions that were already used, and `widen` shows the chosen one more law. configs/refine_fresh.tsv is locked before `freeze` and
scored once, for the prompt and for the router.
"""

import argparse
from collections import Counter
import csv
from hashlib import sha256
import inspect
import json
from math import comb
from pathlib import Path
import random

from src.rag import answer_writer as writer, model_router, router_checklist, router_slots
from src.training import answer_content as content, colab_run
from src.training.router_fresh import AS_OF, wilson
from src.training.teacher_pilot import freeze as save, read

ROOT = content.ROOT / "refine"
CASES = Path("configs/refine_fresh.tsv")
LOCK = "a81f07119cb86ac36a8cf954c04f29f1654a08a6f38ec8dc9a531fa8a2541f13"
# Set before the locked file was scored. With 60 questions a small gain cannot be significant.
ADOPT = dict(
    prompt="no fewer complete answers, and fewer that are wrong or add an unsupported claim",
    router="more correct actions, and no more missed escalations or private documents",
)
OLD = "- Trả lời thẳng câu hỏi trước: có hay không, bao nhiêu, ai, bao lâu. Sau đó nêu điều kiện và ngoại lệ có trong trích đoạn.\n"
PLAIN = """- Trả lời thẳng câu hỏi trước: có hay không, bao nhiêu, ai, bao lâu.
- Chỉ nêu thêm điều kiện hoặc ngoại lệ khi trích đoạn ghi rõ, thuộc đúng khoản, điểm đang áp dụng và có thể làm đổi câu trả lời cho chính người hỏi. Nếu không có thì dừng, không viết mục "Ngoại lệ".
"""
CHECK = PLAIN + "- Trước khi viết, đối chiếu từng ý với trích đoạn: ý đó nằm ở khoản, điểm nào và khoản đó có nói về người hỏi không. Bỏ mọi ý không chỉ ra được.\n"
MODEL = dict(larger="qwen3-14b", context=8192, parallel=4, thinking=True, max_new=writer.MAX_NEW)
# Tokens of law shown, and the longest article shown whole. On Dev, "wide" shows complete evidence
# for 84 of the 93 questions that need it, and "narrow" for 77.
SIZES = {"narrow": (content.BUDGET, content.WHOLE), "wide": (3600, 900)}
PROMPTS = {"plain": content.DIRECT.replace(OLD, PLAIN), "check": content.DIRECT.replace(OLD, CHECK)}


def request(records, system, folder, gpu=None, **changes):
    return colab_run.request(
        records, folder, render=writer.renderer(system), system=system,
        retrieval="whole-clauses", gpu=gpu, **(MODEL | changes),
    )


def used(good=32, seed=20261227):
    """Every used question the first prompt failed, and a sample of those it answered.

    Returns (file, number) and the unchanged evidence of each question.
    """
    marks = {
        "confirm": read(content.ROOT / "trial" / "marks.json")["marks"]["q3_think"],
        "final": read(content.ROOT / "final" / "marks.json")["marks"]["new"],
    }
    keys = [(f, i) for f, each in marks.items() for i in range(len(each))]
    right = [k for k in keys if marks[k[0]][f"q{k[1]}"] == "A"]
    kept = set(random.Random(seed).sample(right, good))
    records = {f: read(content.ROOT / f / "records.json")["new"] for f in marks}
    return [(k, records[k[0]][k[1]]) for k in keys if k in kept or k not in right]


def develop(gpu=None):
    records = [r for _, r in used()]
    colab_run.run(
        [request(records, text, ROOT / "used" / name, gpu) for name, text in PROMPTS.items()],
        ROOT / "colab_used", minutes=60,
    )


def passages(asked, folder, store, size):
    """The unchanged ranking, cut at another length."""
    from src.rag.expansion import Expander
    from src.training import router_e2e as e2e

    rows = [
        dict(sample_id=f"refine-{i:02}", query_text=q, query_date=str(AS_OF), applicable_date=str(AS_OF))
        for i, q in enumerate(asked)
    ]
    e2e.ROOT = folder
    ranked = e2e.retrieve(rows, store, rest=True)
    library, count = content.answer_context.Library(store.chunks), Expander.local(store).count
    records = []
    for r in rows:
        ids = library.select(ranked[r["sample_id"]], r["query_text"], AS_OF, count, *SIZES[size])
        records.append(dict(ngay_hoi=str(AS_OF), cau_hoi=r["query_text"], can_cu=library.render(ids), ids=ids))
    return records


def widen(name, gpu=None):
    """The chosen prompt on the same 48 questions with more law shown."""
    from src.rag.vector_store import VectorStore

    path = ROOT / "used" / "wide.json"
    if not path.exists():
        with VectorStore() as store:
            each = {
                f: passages([r["cau_hoi"] for r in read(content.ROOT / f / "records.json")["new"]],
                            content.ROOT / f, store, "wide")
                for f in ("confirm", "final")
            }
        save(path, [each[f][i] for (f, i), _ in used()])
    colab_run.run(
        [request(read(path), PROMPTS[name], ROOT / "used" / (name + "_wide"), gpu)],
        ROOT / "colab_wide", minutes=40,
    )


def load():
    raw = CASES.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != LOCK:
        raise ValueError("Locked questions changed")
    return list(csv.DictReader(raw.decode("utf8").splitlines(), delimiter="\t"))


def _frozen(name, size):
    router = [Path(m.__file__).read_text("utf8") for m in (model_router, router_slots, router_checklist)]
    steps = "\n".join(inspect.getsource(f) for f in (content.contexts, passages, writer.renderer))
    steps += Path(content.answer_context.__file__).read_text("utf8")
    return dict(
        prompt=name, size=[size, *SIZES[size]], adopt=ADOPT, model=MODEL, questions=LOCK,
        text=sha256(PROMPTS[name].encode()).hexdigest(), evidence=sha256(steps.encode()).hexdigest(),
        router=sha256("\n".join(router).encode()).hexdigest(),
    )


def freeze(name, size):
    if (ROOT / "fresh" / "old").exists():
        raise ValueError("The locked file was already used")
    (ROOT / "fresh").mkdir(parents=True, exist_ok=True)
    save(ROOT / "fresh" / "frozen.json", _frozen(name, size))


def evidence(size="narrow"):
    """Passages for the locked questions that need an answer. They do not depend on the prompt."""
    from src.rag.vector_store import VectorStore

    folder = ROOT / "fresh"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("records.json" if size == "narrow" else f"records_{size}.json")
    if not path.exists():
        with VectorStore() as store:
            asked = [r["question"] for r in load() if r["action"] == "answer"]
            save(path, passages(asked, folder, store, size))
    return read(path)


def final(name, size, gpu=None):
    """The current and the new answer step on the same model, and the router's replies to all rows."""
    folder = ROOT / "fresh"
    if read(folder / "frozen.json") != _frozen(name, size):
        raise ValueError("Answer step or router changed after freeze")
    colab_run.run(
        [
            request(evidence(), content.DIRECT, folder / "old", gpu),
            request(evidence(size), PROMPTS[name], folder / "new", gpu),
        ],
        ROOT / "colab_fresh", minutes=75,
    )
    route = [dict(question=r["question"], date=str(AS_OF)) for r in load()]
    colab_run.run(
        [
            colab_run.request(route, folder / kind, render=m.render, system=m.SYSTEM, max_new=n,
                              grammar=m.GRAMMAR, retrieval="none")
            for kind, m, n in (("slots", router_slots, model_router.SLOT_TOKENS),
                               ("wants", router_checklist, model_router.WANT_TOKENS))
        ],
        ROOT / "colab_fresh_router", minutes=20,
    )


def routes():
    """Actions on the locked file from the stored replies, before and after the new checks."""
    from src.rag.vector_store import VectorStore

    folder, rows = ROOT / "fresh", load()
    replies = {
        r["question"]: tuple(read(folder / kind / f"{i:03}.json")["text"] for kind in ("slots", "wants"))
        for i, r in enumerate(rows)
    }

    class Stored(model_router.ModelRouter):
        def _ask(self, question, today):
            slots, want = replies[question]
            return model_router._slots(slots), want

    with VectorStore() as store:
        days = store.change_dates
    router, current, result = Stored(None), model_router._reconcile, {}
    try:
        for name, step in (("old", lambda slots, want, *_: (slots, want)), ("new", current)):
            model_router._reconcile = step
            result[name] = [router.route(r["question"], AS_OF, change_dates=days).action for r in rows]
    finally:
        model_router._reconcile = current
    return result


def exact(better, worse):
    n = better + worse
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(better, worse) + 1)) / 2**n)


def second(folder):
    """Codex marks. It first saw one article per question and doubted added claims that come from
    others. `added` is its later reading of those claims against every passage the model was shown.
    An arm without `added` was not read again.
    """
    mine, other = (read(folder / name)["marks"] for name in ("marks.json", "marks_codex.json"))
    added, result = read(folder / "added_codex.json"), {}
    for arm, each in other.items():
        result[arm] = dict(
            marks=dict(Counter(each.values())),
            agrees_on_complete=[sum((mine[arm][q] == "A") == (m == "A") for q, m in each.items()), len(each)],
        )
        if arm in added:
            result[arm]["added"] = dict(Counter(added[arm].values()))
            result[arm]["complete_after_second_reading"] = sum(
                m == "A" or added[arm].get(q) == "supported" for q, m in each.items()
            )
    return result


def report():
    rows, got = load(), routes()
    marks = read(ROOT / "fresh" / "marks.json")["marks"]
    goal = [r["action"] for r in rows]
    asked = [i for i, a in enumerate(goal) if a == "answer"]
    result = dict(schema="pre-d34-refine-v1", reviewer="Claude (AI)", human_approved=0, questions=LOCK,
                  frozen=read(ROOT / "fresh" / "frozen.json"), used_48={}, answers={}, router={})
    for name in ("marks", "marks_wide"):
        for arm, each in read(ROOT / "used" / f"{name}.json")["marks"].items():
            result["used_48"][arm] = dict(Counter(each.values()))
    for arm, each in marks.items():
        good = sum(m == "A" for m in each.values())
        sent = [each[f"q{k}"] for k, i in enumerate(asked) if got[arm][i] == "answer"]
        result["answers"][arm] = dict(
            complete=good, n=len(each), ci95=wilson(good, len(each)), marks=dict(Counter(each.values())),
            after_router=dict(answered=len(sent), marks=dict(Counter(sent))),
        )
    for name, bad in (("complete", "WHPCQ"), ("wrong_or_unsupported", "WH")):
        old, new = ({q for q, m in marks[a].items() if m in bad} for a in ("old", "new"))
        result["answers"]["paired_" + name] = dict(
            only_old_faulty=len(old - new), only_new_faulty=len(new - old), exact_p=round(exact(len(old - new), len(new - old)), 4)
        )
    for arm, actions in got.items():
        good = sum(a == b for a, b in zip(goal, actions, strict=True))
        result["router"][arm] = dict(
            correct=good, n=len(goal), ci95=wilson(good, len(goal)),
            by_action={a: [sum(g == a == x for g, x in zip(goal, actions)), goal.count(a)] for a in sorted(set(goal))},
        )
    result["second_reviewer"] = dict(
        reviewer="Codex (AI)", refine=second(ROOT / "fresh"), larger_model=second(content.ROOT / "final")
    )
    Path("docs/refine_pre_d34.json").write_text(json.dumps(result, indent=1) + "\n", "utf8")
    print(json.dumps({k: result[k] for k in ("answers", "router")}, indent=1))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("develop", "widen", "evidence", "freeze", "final", "report"))
    cli.add_argument("--prompt", choices=tuple(PROMPTS))
    cli.add_argument("--size", choices=tuple(SIZES), default="narrow")
    cli.add_argument("--gpu", choices=("T4", "L4", "G4", "A100"), help="default: by model size")
    args = cli.parse_args()
    if args.step in ("widen", "freeze", "final") and not args.prompt:
        cli.error("--prompt is required")
    dict(
        develop=lambda: develop(args.gpu),
        widen=lambda: widen(args.prompt, args.gpu),
        evidence=lambda: evidence(args.size),
        freeze=lambda: freeze(args.prompt, args.size),
        final=lambda: final(args.prompt, args.size, args.gpu),
        report=report,
    )[args.step]()
