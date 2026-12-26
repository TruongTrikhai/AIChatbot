"""D35. Stop the model router from refusing or asking back on questions the law answers.

`develop` reads configs/router_develop.tsv, written for this step and free to tune on. The
replies of both model calls are stored, so changes in `model_router` replay without a model.
Codex wrote two more files without seeing the changes. `freeze` fixes the router before a file is
read, and `final` scores it once against the router of commit f07b448. The first file
(router_new.tsv) showed no gain and led to the third model call, so the second one
(router_final.tsv) measures the version with that call.
"""

import argparse
import csv
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import types

from src.rag import model_router, router_checklist, router_private, router_slots
from src.training import answer_content as content, colab_run, dev_generate as gen
from src.training.answer_refine import exact
from src.training.router_fresh import AS_OF, wilson
from src.training.teacher_pilot import freeze as save, read

ROOT = content.ROOT.parent / "refine_d35"
DEVELOP = Path("configs/router_develop.tsv")
NEW, LAST = Path("configs/router_new.tsv"), Path("configs/router_final.tsv")
OLD = "f07b448"
ADOPT = "more correct actions, and no fewer correct escalations, abstentions or out-of-scope replies"
CALLS = (
    ("slots", router_slots, model_router.SLOT_TOKENS),
    ("wants", router_checklist, model_router.WANT_TOKENS),
)
THIRD = ("private", router_private, model_router.PRIVATE_TOKENS)


def load(path, lock=None):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if lock and sha256(raw).hexdigest() != lock:
        raise ValueError("Locked questions changed")
    return list(csv.DictReader(raw.decode("utf8").splitlines(), delimiter="\t"))


def ask(rows, folder, calls=(*CALLS, THIRD)):
    """The model calls for every question, on the model that `Baseline` uses."""
    records = [dict(question=r["question"], date=str(AS_OF)) for r in rows]
    sets = [
        colab_run.request(records, folder / kind, render=m.render, system=m.SYSTEM, max_new=n,
                          grammar=m.GRAMMAR, retrieval="none")
        for kind, m, n in calls
    ]
    colab_run.run(sets, folder / "colab", minutes=30)


def ask_here(rows, folder, calls=(*CALLS, THIRD)):
    """The same calls on this computer, where `Baseline` runs the router."""
    models = Path("outputs/day11")
    files = [models / name for name in colab_run.WEIGHTS]
    records = [dict(question=r["question"], date=str(AS_OF)) for r in rows]
    for kind, m, n in calls:
        config = gen.protocol(context=2560, batch=4, retrieval="none") | dict(
            grammar=m.GRAMMAR, max_new_tokens=n, router=sha256((m.SYSTEM + repr(m.SHOTS)).encode()).hexdigest()
        )
        gen.run_local(records, folder / kind, models, files, gen.HASHES, config, m.render)


def previous():
    """`model_router` as it was before this change."""
    code = subprocess.run(
        ["git", "show", f"{OLD}:src/rag/model_router.py"], capture_output=True, check=True
    ).stdout.decode("utf8")
    module = types.ModuleType("previous_router")
    exec(compile(code, "previous_router", "exec"), module.__dict__)
    return module


def routes(rows, folder, module=model_router):
    """The router's action for each row from the stored replies."""
    from src.rag.vector_store import VectorStore

    replies = {
        r["question"]: tuple(read(folder / kind / f"{i:03}.json")["text"] for kind, *_ in CALLS)
        for i, r in enumerate(rows)
    }

    private = {
        r["question"]: read(folder / "private" / f"{i:03}.json")["text"] == "giay_to"
        for i, r in enumerate(rows) if (folder / "private" / "run.json").exists()
    }

    class Stored(module.ModelRouter):
        def _ask(self, question, today):
            slots, want = replies[question]
            return module._slots(slots), want

        def _private(self, question):
            return private[question]

    with VectorStore() as store:
        days = store.change_dates
    router = Stored(None)
    return [router.route(r["question"], AS_OF, change_dates=days).action for r in rows], replies


def used():
    """Answerable questions written for retrieval and answer work, new to this router."""
    rows = [dict(action="answer", question=r["query"]) for r in load(Path("configs/retriever_seeds_d27.tsv"))]
    return rows + [dict(action="answer", question=r["question"]) for r in load(Path("configs/answer_fresh.tsv"))]


def develop():
    for name, rows in (("develop", load(DEVELOP)), ("used", used())):
        folder = ROOT / name
        if not (folder / "wants" / "run.json").exists():
            ask(rows, folder, CALLS)
        if not (folder / "private" / "run.json").exists():
            ask_here(rows, folder, (THIRD,))
        actions, replies = routes(rows, folder)
        for r, a in zip(rows, actions, strict=True):
            if a != r["action"]:
                print(r["action"], "->", a, "|", *replies[r["question"]], "|", r["question"])
        print(name, sum(a == r["action"] for r, a in zip(rows, actions, strict=True)), "of", len(rows))


def _frozen():
    files = [Path(m.__file__).read_text("utf8") for m in (model_router, router_slots, router_checklist, router_private)]
    raw = LAST.read_bytes().replace(b"\r\n", b"\n")
    return dict(
        router=sha256("\n".join(files).encode()).hexdigest(), questions=sha256(raw).hexdigest(),
        against=OLD, adopt=ADOPT,
    )


def freeze():
    if (ROOT / "last" / "slots").exists():
        raise ValueError("The file was already used")
    (ROOT / "last").mkdir(parents=True, exist_ok=True)
    save(ROOT / "last" / "frozen.json", _frozen())


def final():
    folder = ROOT / "last"
    if read(folder / "frozen.json") != _frozen():
        raise ValueError("Router or questions changed after freeze")
    rows = load(LAST)
    ask_here(rows, folder)
    goal, result = [r["action"] for r in rows], dict(schema="d35-router-v2", frozen=_frozen(), router={})
    arms = dict(old=routes(rows, folder, previous())[0], new=routes(rows, folder)[0])
    for name, actions in arms.items():
        good = sum(a == b for a, b in zip(goal, actions, strict=True))
        result["router"][name] = dict(
            correct=good, n=len(goal), ci95=wilson(good, len(goal)),
            by_action={a: [sum(g == a == x for g, x in zip(goal, actions)), goal.count(a)] for a in sorted(set(goal))},
            wrong=dict(Counter(f"{g} -> {x}" for g, x in zip(goal, actions) if g != x)),
        )
    pairs = [(a == g, b == g) for g, a, b in zip(goal, *arms.values(), strict=True)]
    better, worse = pairs.count((False, True)), pairs.count((True, False))
    result["paired"] = dict(only_new_correct=better, only_old_correct=worse, exact_p=round(exact(better, worse), 4))
    Path("docs/router_d35.json").write_text(json.dumps(result, indent=1) + "\n", "utf8")
    print(json.dumps(result, indent=1))
    for r, a, b in zip(rows, *arms.values(), strict=True):
        if r["action"] != b or a != b:
            print(r["action"], "|", a, "->", b, "|", r["question"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("develop", "freeze", "final"))
    dict(develop=develop, freeze=freeze, final=final)[cli.parse_args().step]()
