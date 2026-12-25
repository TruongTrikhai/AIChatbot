"""Pre-D34. Constrain only the action line of the D30 outputs that omitted it.

Greedy decoding is unchanged when the model already chose a legal prefix, so the
other D30 predictions are reused. This isolates format errors from content errors.
"""

import argparse
import json
from pathlib import Path

from src.rag.vector_store import VectorStore
from src.training import dev_generate as gen, evaluator
from src.training.teacher_pilot import freeze, read
from src.utils import ablation_dev as dev, benchmark_dev
from src.utils import full_generation_d25 as d25
from src.utils import generator_gate_d30 as gate

ROOT = Path("outputs/silver/pre_d34/v2/action_baseline")
CODES = ("answer", "calculate", "clarify", "abstain", "out_of_scope", "escalate")
GRAMMAR = "root ::= (" + " | ".join(f'"{c}"' for c in CODES) + ') "\\n" [^\\n] [^\\x00]*'


def legal(text):
    first, _, rest = text.partition("\n")
    return first.strip() in CODES and bool(rest.strip())


def inputs():
    rows = d25.load_dev_rows()
    rankings = read(dev.ROOT / "rankings.json")["both"]
    with VectorStore() as store:
        chunks = store.chunks
        best = d25.records_for(rows, rankings, chunks)
        oracle = benchmark_dev.requests(rows, chunks.values())[len(rows) :]
    packed, indices = gate.combine(rows, dict(best=best, oracle=oracle))
    manifest = read(gate.OUT / "manifest.json")
    gate.require(
        gate.fp(packed) == manifest["payload_sha256"] and indices == manifest["indices"],
        "D30 payload changed",
    )
    raw = [read(gate.RUN / f"{i:03}.json") for i in range(len(packed))]
    for i, pred in enumerate(raw):
        gate.check_prediction(pred, i, packed[i])
    return rows, packed, indices, raw


def generate():
    rows, packed, indices, raw = inputs()
    # A code without a newline is a format error in the D30 parser too.
    todo = [i for i, p in enumerate(raw) if not legal(p["text"])]
    config = gen.protocol(context=4096, batch=6, retrieval="D30-paired") | dict(grammar=GRAMMAR)
    folder = Path("outputs/day11")
    files = [folder / f"qwen2.5-7b-instruct-q4_k_m-0000{i}-of-00002.gguf" for i in (1, 2)]
    gen.run_local(
        [packed[i] for i in todo], ROOT / "run", folder, files, gen.HASHES, config, gen.messages
    )
    fresh = [read(ROOT / "run" / f"{k:03}.json") for k in range(len(todo))]
    gate.require(all(legal(p["text"]) for p in fresh), "Grammar did not hold")
    freeze(ROOT / "changed.json", dict(zip(map(str, todo), fresh, strict=True)))
    packet = []
    for i, pred in zip(todo, fresh, strict=True):
        arms = {a: indices[a].index(i) for a in gate.ARMS if i in indices[a]}
        row = rows[next(iter(arms.values()))]
        packet.append(
            dict(
                index=i,
                arms=arms,
                query=row["query_text"],
                expected=row["expected_action"],
                reference=row["reference_answer"],
                before=raw[i]["text"],
                after=pred["text"],
            )
        )
    freeze(ROOT / "packet.json", packet)
    print(len(packet), "outputs regenerated")


def report():
    """Reuse the D30 content marks for unchanged outputs, and fresh marks for the rest."""
    rows, _, indices, raw = inputs()
    changed = read(ROOT / "changed.json")
    marks = read(ROOT / "marks.json")["marks"]
    gate.require(marks.keys() == changed.keys(), "Missing marks")
    result = {}
    for arm in gate.ARMS:
        old = read(gate.OUT / f"{arm}_final_review.json")["marks"]
        before = after = action_before = action_after = 0
        by_action = {}
        for row, i in zip(rows, indices[arm], strict=True):
            sid = row["sample_id"]
            want = row["expected_action"]
            first = evaluator.parse(raw[i]["text"])[0]
            ok = (
                first == want and d25.flags(old[sid]["mark"])["correct"] and not raw[i]["truncated"]
            )
            before += ok
            action_before += first == want
            if str(i) in changed:
                pred = changed[str(i)]
                first = evaluator.parse(pred["text"])[0]
                ok = first == want and d25.flags(marks[str(i)])["correct"] and not pred["truncated"]
            after += ok
            action_after += first == want
            slot = by_action.setdefault(want, dict(n=0, success=0, action=0))
            slot["n"] += 1
            slot["success"] += ok
            slot["action"] += first == want
        result[arm] = dict(
            n=len(rows),
            success_before=before,
            success_after=after,
            action_before=action_before,
            action_after=action_after,
            by_expected_action=by_action,
        )
    document = dict(
        day="D34-pre",
        regenerated=len(changed),
        reviewer=read(ROOT / "marks.json")["reviewer"],
        human_approved=0,
        arms=result,
        lock=read(gate.OUT / "lock.json"),
    )
    freeze(ROOT / "report.json", document)
    print(json.dumps(document, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("generate", "report"))
    globals()[cli.parse_args().step]()
