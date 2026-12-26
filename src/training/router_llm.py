"""Pre-D34. Slot-reading router: the local generator reads five slots, code picks the action.

Prompts and rules may be developed on Dev and configs/router_fresh.tsv only.
configs/router_confirm.tsv is scored once, after `freeze`.
"""

import argparse
from datetime import date
from hashlib import sha256
import inspect
import json
from pathlib import Path

from src.ingestion.manifest import load_legal_manifest
from src.rag.query_router import QueryRouter
from src.rag.router_slots import (
    GRAMMAR, KEYS, SHOTS, SYSTEM, VAGUE, applicable, combine, decide, grounded, render,
)
from src.training import dev_generate as gen
from src.training import router_fresh as fresh

ROOT = Path("outputs/silver/pre_d34/router")
CONFIRM = Path("configs/router_confirm.tsv")
CONFIRM_LOCK = "0059d5ba1ce9ef06ef46d265efb5f526258babe4566d15ea1e79a2fb900b0d6d"


def fingerprint():
    parts = [SYSTEM, repr(SHOTS), GRAMMAR, repr(sorted(VAGUE))]
    parts += [inspect.getsource(f) for f in (applicable, decide, grounded, combine)]
    return sha256("\n".join(parts).encode()).hexdigest()


def read_slots(records, folder):
    config = gen.protocol(context=2560, batch=6, retrieval="router-slots") | dict(
        grammar=GRAMMAR, router=sha256((SYSTEM + repr(SHOTS)).encode()).hexdigest()
    )
    models = Path("outputs/day11")
    files = [models / f"qwen2.5-7b-instruct-q4_k_m-0000{i}-of-00002.gguf" for i in (1, 2)]
    gen.run_local(records, folder, models, files, gen.HASHES, config, render)
    rows = [json.loads((folder / f"{i:03}.json").read_bytes()) for i in range(len(records))]
    return [dict(zip(KEYS, r["text"].split("|"), strict=True)) for r in rows]


def source(name):
    if name == "dev":
        from src.training.eval_data import load_dev

        return [
            dict(action=r["expected_action"], question=r["query_text"], date=r["query_date"])
            for r in load_dev()
        ]
    path, lock = (
        (fresh.CASES, fresh.LOCK) if name == "fresh" else (CONFIRM, CONFIRM_LOCK)
    )
    return [r | dict(date=str(fresh.AS_OF)) for r in fresh.load(path, lock)]


def freeze():
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "frozen.json").open("x") as f:
        json.dump(dict(router=fingerprint()), f)
    print(fingerprint())


def run(name, version):
    if name == "confirm":
        frozen = json.loads((ROOT / "frozen.json").read_text())["router"]
        if frozen != fingerprint():
            raise ValueError("Router changed after freeze")
    names = ("fresh", "dev") if name == "develop" else (name,)
    sets = {n: source(n) for n in names}
    records = [dict(question=r["question"], date=r["date"]) for n in names for r in sets[n]]
    slots = read_slots(records, ROOT / version / name)
    for n in names:
        part, slots = slots[: len(sets[n])], slots[len(sets[n]) :]
        report(n, version, sets[n], part)


def report(name, version, rows, slots):
    manifest = load_legal_manifest()
    router = QueryRouter()
    old = [router.route(r["question"], date.fromisoformat(r["date"])) for r in rows]
    alone = [decide(s, r["date"], manifest)[0] for s, r in zip(slots, rows, strict=True)]
    got = [
        combine(s, r["question"], r["date"], manifest, p)[0]
        for s, r, p in zip(slots, rows, old, strict=True)
    ]
    result = dict(
        rules=fresh.score(rows, [p.action for p in old]),
        slots=fresh.score(rows, alone),
        combined=fresh.score(rows, got),
    )
    (ROOT / version / f"{name}_score.json").write_text(json.dumps(result, indent=2), "utf8")
    for arm, value in result.items():
        print(name, arm, value["correct"], "/", value["n"], value["ci95"])
        for action, v in value["by_action"].items():
            print("  ", action, v)
    if name != "confirm":
        for r, a, s in zip(rows, got, slots, strict=True):
            if r["action"] != a:
                print(r["action"], "->", a, "|", r["question"][:130], "|", *s.values())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("freeze", "develop", "confirm"))
    cli.add_argument("--version", default="v2")
    args = cli.parse_args()
    freeze() if args.step == "freeze" else run(args.step, args.version)
