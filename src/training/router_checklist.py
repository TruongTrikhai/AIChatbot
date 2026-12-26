"""Pre-D34. Ask back only when a listed legal dependency is absent from the question.

`router_llm` reads scope, time and kind. A second short call picks what the user wants to
know from a closed list. Code owns the facts each item depends on and looks for them in the
question, so the model can no longer invent a missing fact.

Developed on Dev, router_fresh.tsv and router_confirm.tsv. router_confirm2.tsv was locked
before this module was written and is scored once, after `freeze`.
"""

import argparse
from datetime import date
from hashlib import sha256
import inspect
import json
from pathlib import Path

from src.ingestion.manifest import load_legal_manifest
from src.rag.query_router import QueryRouter
from src.rag.router_checklist import (  # noqa: F401  (`ask` is used by router_e2e)
    DOCUMENT_ABSENT, FACTS, GENERAL, GRAMMAR, PERSONAL, SHOTS, SIGNS, SYSTEM, TOPIC,
    VAGUE_PAST, WANTS, absent, ask, believed, render, route,
)
from src.training import dev_generate as gen, router_fresh as fresh, router_llm as base

ROOT = base.ROOT / "checklist"
CONFIRM = Path("configs/router_confirm2.tsv")
CONFIRM_LOCK = "29e34143b24681b44cfe6401c30ca83e74ca84f626dd7a0bdb2cea443877dc37"


def fingerprint():
    parts = [base.fingerprint(), SYSTEM, repr(SHOTS), GRAMMAR, repr(FACTS), repr(WANTS), repr(SIGNS), repr(TOPIC)]
    parts += [p.pattern for p in (VAGUE_PAST, GENERAL, PERSONAL, DOCUMENT_ABSENT)]
    parts += [inspect.getsource(believed), inspect.getsource(absent), inspect.getsource(route)]
    return sha256("\n".join(parts).encode()).hexdigest()


def read_wants(questions, folder):
    config = gen.protocol(context=2048, batch=6, retrieval="router-wants") | dict(
        grammar=GRAMMAR,
        max_new_tokens=24,
        router=sha256((SYSTEM + repr(SHOTS)).encode()).hexdigest(),
    )
    models = Path("outputs/day11")
    files = [models / f"qwen2.5-7b-instruct-q4_k_m-0000{i}-of-00002.gguf" for i in (1, 2)]
    records = [dict(question=q) for q in questions]
    gen.run_local(records, folder, models, files, gen.HASHES, config, render)
    return [json.loads((folder / f"{i:03}.json").read_bytes())["text"] for i in range(len(records))]


def stored_slots():
    """First-reader outputs that already exist for the three development sets."""
    result = {}
    for folder, names in (("develop", ("fresh", "dev")), ("confirm", ("confirm",))):
        at = 0
        for name in names:
            rows = base.source(name)
            texts = [
                json.loads((base.ROOT / "v2" / folder / f"{at + i:03}.json").read_bytes())["text"]
                for i in range(len(rows))
            ]
            at += len(rows)
            slots = [dict(zip(base.KEYS, t.split("|"), strict=True)) for t in texts]
            result[name] = (rows, slots)
    return result


def evaluate(name, rows, slots, wants, show=True):
    manifest, router = load_legal_manifest(), QueryRouter()
    rules = [router.route(r["question"], date.fromisoformat(r["date"])) for r in rows]
    before = [
        base.combine(s, r["question"], r["date"], manifest, p)[0]
        for s, r, p in zip(slots, rows, rules, strict=True)
    ]
    after = [
        route(s, w, r["question"], r["date"], manifest, p)
        for s, w, r, p in zip(slots, wants, rows, rules, strict=True)
    ]
    result = dict(
        rules=fresh.score(rows, [p.action for p in rules]),
        slots=fresh.score(rows, before),
        checklist=fresh.score(rows, [a[0] for a in after]),
    )
    for arm, v in result.items():
        each = {a: f"{x['correct']}/{x['n']}" for a, x in v["by_action"].items()}
        print(name, arm, v["correct"], "/", v["n"], v["ci95"], each)
    if show:
        for r, a, w in zip(rows, after, wants, strict=True):
            if r["action"] != a[0]:
                print(" ", r["action"], "->", a[0], "|", w, *a[2], "|", r["question"][:140])
    return result


def develop(version):
    sets = stored_slots()
    todo = [r["question"] for rows, _ in sets.values() for r in rows]
    wants = read_wants(todo, ROOT / version / "develop")
    for name, (rows, slots) in sets.items():
        part, wants = wants[: len(rows)], wants[len(rows) :]
        evaluate(name, rows, slots, part)


def freeze(version):
    with (ROOT / "frozen.json").open("x") as f:
        json.dump(dict(router=fingerprint(), version=version), f)
    print(fingerprint())


def confirm(version):
    if json.loads((ROOT / "frozen.json").read_text()) != dict(router=fingerprint(), version=version):
        raise ValueError("Router changed after freeze")
    rows = [r | dict(date=str(fresh.AS_OF)) for r in fresh.load(CONFIRM, CONFIRM_LOCK)]
    folder = ROOT / version / "confirm"
    slots = base.read_slots(
        [dict(question=r["question"], date=r["date"]) for r in rows], folder / "slots"
    )
    wants = read_wants([r["question"] for r in rows], folder / "wants")
    result = evaluate("confirm2", rows, slots, wants)
    (folder / "score.json").write_text(json.dumps(result, indent=2), "utf8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("develop", "freeze", "confirm"))
    cli.add_argument("--version", default="w1")
    args = cli.parse_args()
    globals()[args.step](args.version)
