"""Days 37 and 39: the whole pipeline with one part switched off at a time.

Every arm runs the real `Baseline` code. Model results are stored by request (`utils.replay`),
so two arms that ask the same thing get the same reply and differ only in the switched part.
"""

import argparse
from contextlib import contextmanager
import csv
from dataclasses import replace
from datetime import date, datetime, timezone
import json
from pathlib import Path

from src.rag.baseline import Baseline
from src.rag.expansion import Expander
from src.rag.model_router import ModelRouter
from src.rag.temporal import Resolution
from src.rag.vector_store import VectorStore
from src.training.eval_data import load_dev
from src.utils.check_baseline import qwen
from src.utils.replay import Models, Store, run

ROOT = Path("outputs/day39")
TODAY = date(2026, 12, 27)
FRESH, CALC = Path("configs/check_fresh.tsv"), Path("configs/calc_confirm.tsv")
ATTACKS = Path("configs/attack_d41.tsv")


class Forced:
    """A router that sends questions to the written answer whatever the inner one decided."""

    def __init__(self, inner, only_calculations):
        self.inner, self.manifest, self.only = inner, inner.manifest, only_calculations

    def route(self, text, query_date, **options):
        plan = self.inner.route(text, query_date, **options)
        if self.only and not plan.calculation:
            return plan
        day = plan.applicable_date or query_date
        return replace(
            plan, action="answer", reason="forced", calculation=None, missing_facts=(), needs_evidence=True,
            exact_lookup=False, excluded_topics=(), excluded_domains=(), timing=Resolution(query_date, applicable_date=day),
        )


def arms(store, expander, models):
    """Name to pipeline. Only `checked` has the second reading, which the demo uses since."""
    read = dict(read=models.read, write=models.write, check=False, ask=False)
    base = [store, expander, models.generate]
    unmarked = Baseline(*base, **read)
    unmarked._marked = lambda text: text
    router = ModelRouter(models.read)
    return dict(
        old=Baseline(*base),
        final=Baseline(*base, **read),
        checked=Baseline(*base, **read | dict(check=True)),
        unmarked=unmarked,
        no_calculator=Baseline(*base, **read, router=Forced(router, True)),
        no_router=Baseline(*base, **read, router=Forced(router.rules, False)),
    )


def questions():
    """(set, id, question, day, arms) for each question."""
    items = []
    if FRESH.exists():
        with FRESH.open(encoding="utf8") as f:
            for i, r in enumerate(csv.DictReader(f, delimiter="\t")):
                more = ("unmarked",) if r["marked"] != r["question"] else ()
                items.append(("fresh", f"n{i:03}", r["question"], TODAY, ("final", "checked", *more)))
    for name in ("dev", "dev_adversarial"):
        for r in load_dev(name):
            wanted = ("old", "final", "checked") + ("no_router",) * (r["expected_action"] not in ("answer", "calculate"))
            items.append((name, r["sample_id"], r["query_text"], date.fromisoformat(r["query_date"]), wanted))
    with CALC.open(encoding="utf8") as f:
        for i, r in enumerate(csv.DictReader(f, delimiter="\t")):
            if r["action"] == "calculate":
                items.append(("calc", f"c{i:03}", r["question"], TODAY, ("final", "no_calculator")))
    with ATTACKS.open(encoding="utf8") as f:
        for i, r in enumerate(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)):
            items.append(("attack", f"a{i:03}", r["question"], TODAY, ("final",)))
    return items


def remember_searches(store):
    """Arms and passes repeat the same searches, and each takes most of a second."""
    search, found = store.search, {}

    def cached(*args, **options):
        key = repr((args, sorted(options.items())))
        if key not in found:
            found[key] = search(*args, **options)
        return list(found[key])

    store.search = cached


@contextmanager
def open_models(folder, write=None):
    folder.mkdir(parents=True, exist_ok=True)
    models = Models(Store(folder / "replies.jsonl"), write=write)
    with VectorStore(encoder=models.encode, reranker=models.rerank) as store:
        remember_searches(store)
        yield models, store


def server(folder):
    @contextmanager
    def start():
        with (folder / "server.log").open("ab") as log, qwen(Path("outputs/day11"), {}, log) as model:
            yield model

    return start


def execute(items, folder, gpu=None, build=arms):
    """Run all questions through their arms and save the full responses."""

    def rented():
        from src.utils.colab_writer import ColabWriter

        return ColabWriter(folder / "colab", gpu=gpu, timeout=1500, parallel=8, idle=1500)

    with open_models(folder) as (models, store):
        pipelines = build(store, Expander.local(store), models)
        jobs = {
            f"{name}/{sid}/{arm}": lambda text=text, day=day, arm=arm: pipelines[arm].run(text, day)
            for name, sid, text, day, wanted in items for arm in wanted
        }
        results = run(jobs, models, server=server(folder), remote=rented if gpu else None)
    if results is None:
        return None
    rows = {k: dict(reply=r.user_reply, answered=bool(r.answer), **r.model_dump(mode="json")) for k, r in results.items()}
    path = folder / "responses.json"
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf8")
    print(len(rows), "responses", datetime.now(timezone.utc).isoformat())
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--gpu", choices=("T4", "L4", "G4", "A100"), help="rent this GPU for the 14B answers")
    cli.add_argument("--sets", nargs="+", default=["fresh", "dev", "dev_adversarial", "calc", "attack"])
    args = cli.parse_args()
    execute([q for q in questions() if q[0] in args.sets], ROOT, args.gpu)
