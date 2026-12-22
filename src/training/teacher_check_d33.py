"""Frozen source-disjoint D33 diagnostic, excluded from training."""

import csv
import random
import argparse
import json
from pathlib import Path

from src.training import teacher_slots_d33 as slot
from src.training import teacher_candidate as prev
from src.training import sft_teacher_d32 as original
from src.training import sft_pilot_d31 as d31
from src.training import teacher_pilot as legacy
from src.training.teacher_pilot import read, freeze, digest
from src.utils.full_generation_d25 import active

ROOT = Path("outputs/day33/check")
FILE = Path("configs/teacher_check_d33.tsv")


def prepare():
    base = original.prepare()
    legacy_data = legacy.prepare()
    chunks, _, _ = d31.environment()
    _, prior = d31.inputs()
    seen = {k.split("_")[0] for k in list(prior) + list(legacy_data["sources"])}
    with FILE.open(encoding="utf8") as f:
        groups = list(csv.DictReader(f, delimiter="\t"))
    keys = {row[k] for row in groups for k in ("first", "second")}
    articles = {k.split("_")[0] for k in keys}
    d31.check(
        len(groups) == len(articles) == 10 and len(keys) == 20 and not seen.intersection(articles),
        "Source overlap",
    )
    sources = legacy.extract_sources(base["spec"], keys)
    rng = random.Random(base["spec"]["seed"])
    cases = []
    for i, row in enumerate(groups, 1):
        for kind in ("one", "two", "both", "partial", "missing"):
            q = row[kind]
            lines = [f"Ngày hỏi {d31.DAY:%d/%m/%Y}"]
            order = ["one", "two"]
            rng.shuffle(order)
            refs = ""
            for alias, k in zip("AB", order, strict=True):
                src = sources[row["first" if k == "one" else "second"]]
                d31.check(active(chunks[src["chunk_id"]], d31.DAY), "Stale source")
                lines.append(
                    f"{alias} (hiệu lực từ {src['valid_from']}, đến trước {src['valid_to'] or 'chưa xác định'}). "
                    + " ".join(src["verbatim_text"].split())
                )
                if kind in (k, "both"):
                    refs += alias
            lines.append("Câu hỏi: " + q)
            cases.append(
                dict(
                    question=q,
                    id=digest(q)[:16],
                    kind=kind,
                    scenario_group_id=f"check-{i:02d}",
                    expected=d31.ACTIONS[kind],
                    required=refs,
                    prompt="\n".join(lines),
                )
            )
    ids = {c["id"] for c in cases}
    d31.check(
        len(ids) == 50 and ids.isdisjoint(c["id"] for c in base["cases"] + legacy_data["cases"]),
        "Overlapping questions",
    )
    rng.shuffle(cases)
    return prev.pilot_for(dict(spec=base["spec"], cases=cases))


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("phase", choices=["generate", "review", "score"])
    phase = arg.parse_args().phase
    pilot = prepare()
    freeze(
        ROOT / "lock.json",
        dict(
            pilot=digest(pilot),
            code={
                p.name: digest(p.read_text(encoding="utf8"))
                for p in [
                    Path(slot.__file__),
                    Path(prev.__file__),
                    Path("src/training/teacher_guard_d32.py"),
                    Path(__file__),
                ]
            },
        ),
    )
    records = {}
    usage = {}
    for key, protocol in [
        ("raw", pilot),
        ("ask", prev.followups(pilot)),
        ("select", prev.selector(pilot)),
        ("slot", slot.slots(pilot)),
    ]:
        folder = ROOT / key
        if phase == "generate":
            prev.generate(protocol, folder, day="D33")
        record = original.predictions(protocol, folder=folder / "local", output=folder)
        records[key] = record
        usage[key] = original.account(record, folder=folder / "local", output=folder, day="D33")
    prior = prev.guarded(pilot, records["raw"], records["ask"], records["select"])
    candidate = slot.apply_slots(pilot, prior, records["raw"], records["slot"])
    report = dict(
        minimum=pilot["spec"]["minimum"],
        training_allowed=False,
        teacher_selected=False,
        usage=usage,
        lock=read(ROOT / "lock.json"),
    )
    for key, record in [("previous", prior), ("candidate", candidate)]:
        sheet = prev.review.worksheet(pilot, [record])
        freeze(ROOT / f"{key}.json", record)
        freeze(ROOT / f"{key}_worksheet.json", sheet)
        if phase == "score":
            report[key], errors = prev.diagnostics(pilot, record, read(ROOT / f"{key}_marks.json"))
            freeze(ROOT / f"{key}_errors.json", errors)
    if phase == "score":
        freeze(ROOT / "report.json", report)
        print(json.dumps(report["candidate"]["metrics"]))


if __name__ == "__main__":
    main()
