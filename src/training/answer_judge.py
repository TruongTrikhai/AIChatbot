"""D36. Can a second reading catch wrong 14B answers?

`develop` runs the check in `src.rag.answer_check` on stored answers that were already graded: every one
marked wrong or unsupported, and as many marked complete. Answers on which the two AI graders
disagree are left out. These questions are used, so the result only guides development.
`mend` tried to write the stopped answers again. `freeze` fixes the code, and `final` runs it once on 174
questions by another author that the answer step has not seen: 141 the law answers, 33 that lack a fact.
"""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import random
import re

from src.rag import answer_cases, answer_check, answer_writer as writer
from src.training import answer_content as content, answer_refine as refine, colab_run
from src.training import colab_notebook as book, dev_generate as gen, router_refine as router
from src.training.router_fresh import AS_OF
from src.training.teacher_pilot import freeze as save, read

ROOT = content.ROOT.parent / "answer_check_d36"
# Set before the unseen questions were answered.
ADOPT = (
    "fewer wrong or unsupported answers reach the user, and at most one in twenty of the "
    "complete first answers is lost"
)


def graded():
    """(arm, number, shown law, question, answer, mark) for every graded 14B answer."""
    fresh, used, final = refine.ROOT / "fresh", refine.ROOT / "used", content.ROOT / "final"
    asked = [r for _, r in refine.used()]
    codex = {f: read(f / "marks_codex.json")["marks"] for f in (fresh, final)}
    for folder, arm, marks, records in (
        (fresh, "new", "marks.json", read(fresh / "records_wide.json")),
        (fresh, "old", "marks.json", read(fresh / "records.json")),
        (final, "new", "marks.json", read(final / "records.json")["new"]),
        (used, "check", "marks.json", asked),
        (used, "plain", "marks.json", asked),
        (used, "check_wide", "marks_wide.json", read(used / "wide.json")),
    ):
        mine, other = read(folder / marks)["marks"][arm], codex.get(folder, {}).get(arm)
        for i, r in enumerate(records):
            both = {mine[f"q{i}"], (other or mine)[f"q{i}"]}
            text = read(folder / arm / f"{i:03}.json")["text"].strip()
            mark = "right" if both == {"A"} else "wrong" if both <= {"W", "H"} else ""
            if mark and text:
                yield dict(arm=f"{folder.name}/{arm}", i=i, can_cu=r["can_cu"], cau_hoi=r["cau_hoi"],
                           tra_loi=text, mark=mark)


def trial(seed=20261227):
    rows = list(graded())
    wrong = [r for r in rows if r["mark"] == "wrong"]
    current = [r for r in rows if r["mark"] == "right" and r["arm"] in ("fresh/new", "used/check_wide")]
    return wrong + random.Random(seed).sample(current, len(wrong))


def develop(name, gpu):
    sets = [
        colab_run.request(
            trial(), ROOT / name / kind, render=answer_check.render, system=answer_check.SYSTEM,
            max_new=answer_check.TOKENS if think else 400, grammar=None if think else answer_check.GRAMMAR,
            retrieval="whole-clauses", larger="qwen3-14b", context=8192, parallel=4, thinking=think, gpu=gpu,
        )
        for kind, think in (("plain", False), ("think", True))
    ]
    colab_run.run(sets, ROOT / name / "colab", minutes=70)


def _checks(records, folder, gpu):
    """The adopted check: with thinking, so without a grammar."""
    return colab_run.request(
        records, folder, render=answer_check.render, system=answer_check.SYSTEM, max_new=answer_check.TOKENS,
        retrieval="whole-clauses", larger="qwen3-14b", context=8192, parallel=4, thinking=True, gpu=gpu,
    )


REPAIR = """Một người soát lại cho rằng câu trả lời trên có vấn đề.
{clause}Nhận xét: {why}

Người soát cũng có thể nhầm. Đọc lại trích đoạn, tìm khoản, điểm đúng với người và việc được hỏi, khoản riêng thắng quy tắc chung. Viết lại câu trả lời cho đúng trích đoạn, theo mọi yêu cầu ban đầu. Không nhắc tới người soát hoặc lần trả lời trước."""


def mend(name, gpu):
    """Write the stopped answers again, then check them again. Not adopted, see docs/answer_check_d36.md."""
    folder, todo = ROOT / name, []
    for i, r in enumerate(trial()):
        reply = read(folder / "think" / f"{i:03}.json")["text"]
        why, clause = answer_check.read(reply), answer_check.parsed(reply)[0]
        if why:
            ask = writer.renderer(writer.DIRECT)(dict(can_cu=r["can_cu"], ngay_hoi=str(AS_OF), cau_hoi=r["cau_hoi"]))
            clause = f"Khoản cần xem: {clause}\n"
            again = [dict(role="assistant", content=r["tra_loi"]),
                     dict(role="user", content=REPAIR.format(clause=clause, why=why))]
            todo.append(dict(r, why=why, again=ask + again))
    colab_run.run(
        [colab_run.request(todo, folder / "again", render=lambda r: r["again"], system=writer.DIRECT + REPAIR,
                           retrieval="whole-clauses", gpu=gpu, **refine.MODEL)],
        folder / "colab_again", minutes=40,
    )
    for i, r in enumerate(todo):
        r["first"], r["tra_loi"] = r["tra_loi"], read(folder / "again" / f"{i:03}.json")["text"].strip()
    colab_run.run([_checks(todo, folder / "recheck", gpu)], folder / "colab_recheck", minutes=40)
    for i, r in enumerate(todo):
        verdict = answer_check.read(read(folder / "recheck" / f"{i:03}.json")["text"])
        print("\n", r["arm"], r["cau_hoi"], "\n  1:", r["first"], "\n  why:", r["why"], "\n  2:", r["tra_loi"], "\n  ", verdict or "PASSED")


def evidence():
    """Questions new to the answer step, with the passages that `Baseline` would show."""
    from src.rag.vector_store import VectorStore

    path = ROOT / "final" / "records.json"
    if not path.exists():
        rows = [r for r in router.load(router.NEW) if r["action"] == "answer"]
        path.parent.mkdir(parents=True, exist_ok=True)
        with VectorStore() as store:
            more = refine.passages([r["question"] for r in rows], path.parent, store, "wide")
        save(path, read(router.ROOT / "split" / "final" / "records.json") + [dict(r, action="answer") for r in more])
    return read(path)


def _frozen():
    files = "\n".join(Path(m.__file__).read_text("utf8") for m in (answer_check, answer_cases, writer))
    return dict(code=sha256(files.encode()).hexdigest(), questions=gen.fingerprint(evidence()), adopt=ADOPT)


def freeze():
    if (ROOT / "final" / "draft").exists():
        raise ValueError("The questions were already used")
    save(ROOT / "final" / "frozen.json", _frozen())


def _opened():
    if read(ROOT / "final" / "frozen.json") != _frozen():
        raise ValueError("Code or questions changed after freeze")
    return evidence()


def _notes(records, folder, gpu):
    return colab_run.request(
        records, folder, render=answer_cases.render, system=answer_cases.SYSTEM, max_new=answer_cases.TOKENS,
        grammar=answer_cases.GRAMMAR, retrieval="whole-clauses", larger="qwen3-14b", context=8192,
        parallel=4, thinking=False, gpu=gpu,
    )


def _second(rows, folder, gpu):
    """What is known after the first answers, and the check and note requests for the usable ones."""
    result, todo = [], []
    for i, r in enumerate(rows):
        reply = read(folder / "draft" / f"{i:03}.json")
        reply = writer.Reply(reply["text"].strip(), reply["truncated"])
        reason = writer.problem(reply, r["can_cu"], r["cau_hoi"])
        result.append(dict(action=r["action"], question=r["cau_hoi"], draft=reply.text, reason=reason, note=""))
        if not reason:
            todo.append(dict(r, i=i, tra_loi=reply.text, nhap=reply.text))
    figures = [r for r in todo if re.search(r"\d", r["tra_loi"])]
    return result, [_checks(todo, folder / "check", gpu), _notes(figures, folder / "notes", gpu)]


def final(gpu):
    """The steps of `AnswerWriter.run`, each for all questions at once."""
    folder, rows = ROOT / "final", _opened()
    colab_run.run([refine.request(rows, writer.DIRECT, folder / "draft", gpu)], folder / "colab_draft", minutes=120)
    result, sets = _second(rows, folder, gpu)
    colab_run.run(sets, folder / "colab_check", minutes=150)
    for k, r in enumerate(sets[0]["records"]):
        result[r["i"]]["reason"] = answer_check.read(read(folder / "check" / f"{k:03}.json")["text"])
    for k, r in enumerate(sets[1]["records"]):
        try:
            result[r["i"]]["note"] = answer_cases.note(
                read(folder / "notes" / f"{k:03}.json")["text"], r["cau_hoi"], r["can_cu"]
            )
        except ValueError:
            pass
    save(folder / "result.json", result)
    print(Counter((r["action"], "stopped" if r["reason"] else "sent", "note" if r["note"] else "") for r in result))


def _jobs(k, item):
    config = item["config"]
    return [
        dict(job=k, index=i, messages=item["render"](r), max_tokens=config["max_new_tokens"],
             grammar=config.get("grammar"), thinking=config["enable_thinking"])
        for i, r in enumerate(item["records"])
    ]


def notebook(path, gpu="A100"):
    """`final` as one notebook. A reply is not known yet, so later requests hold a slot for it."""
    rows = _opened()
    later = [dict(r, tra_loi=book.SLOT, nhap=book.SLOT) for r in rows]
    first = refine.request(rows, writer.DIRECT, "draft", gpu)
    spec = dict(config=first["config"], weights=first["config"]["weights"], jobs=_jobs(0, first))
    book.write(path, spec, _jobs(1, _checks(later, "check", gpu)) + _jobs(2, _notes(later, "notes", gpu)),
               colab_run.WORKER.read_text("utf8"), gpu)


def collect(path):
    """Store the notebook's replies as `final` would have, then finish `final` without a GPU."""
    folder, rows = ROOT / "final", _opened()
    replies, meta = book.load(path)
    gpu = meta["gpu"]
    colab_run.store([refine.request(rows, writer.DIRECT, folder / "draft", gpu)], [r for (job, _), r in replies.items() if job == 0])
    _, sets = _second(rows, folder, gpu)
    colab_run.store(sets, [
        dict(replies[k + 1, r["i"]], job=k, index=n) for k, s in enumerate(sets) for n, r in enumerate(s["records"])
    ])
    save(folder / "notebook.json", meta)
    final(gpu)


def report(name):
    rows = trial()
    for kind in ("plain", "think"):
        folder = ROOT / name / kind
        if not (folder / "run.json").exists():
            continue
        count = {"wrong": [0, 0], "right": [0, 0]}
        for i, r in enumerate(rows):
            reason = answer_check.read(read(folder / f"{i:03}.json")["text"])
            count[r["mark"]][0] += bool(reason)
            count[r["mark"]][1] += 1
            if bool(reason) != (r["mark"] == "wrong"):
                print("MISSED" if r["mark"] == "wrong" else "FALSE", r["arm"], r["cau_hoi"], "\n  ->", r["tra_loi"][:300], "\n  ", reason)
        print(kind, {k: f"{a} of {n} stopped" for k, (a, n) in count.items()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("develop", "report", "mend", "evidence", "freeze", "final", "notebook", "collect"))
    cli.add_argument("--name", default="v1")
    cli.add_argument("--file", type=Path, help="for `notebook` and `collect`")
    cli.add_argument("--gpu", choices=("T4", "L4", "G4", "A100"))
    args = cli.parse_args()
    if args.step in ("develop", "mend"):
        dict(develop=develop, mend=mend)[args.step](args.name, args.gpu)
    if args.step in ("develop", "report"):
        report(args.name)
    if args.step == "evidence":
        print(len(evidence()))
    if args.step == "freeze":
        freeze()
    if args.step == "final":
        final(args.gpu)
    if args.step == "notebook":
        notebook(args.file)
    if args.step == "collect":
        collect(args.file)
