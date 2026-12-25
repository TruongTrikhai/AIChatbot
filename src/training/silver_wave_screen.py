"""Screen one or more expansion waves with unchanged thresholds.

Drafts are compared with the locked controls, every accepted sample and each other.
"""

import argparse
from collections import Counter
import json

from src.training import (
    silver_batch as batch,
    silver_merge,
    silver_release as release,
    silver_screen as s,
    silver_wave as wave,
)
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read
from src.utils.check_holdout import CONFIG, is_heldout
from src.utils.split_audit import key

DAY = "2026-12-25"


def stop_record(case, chunks, config, count, roots):
    """Non-answer rows. Same checks as D31, except that passages are optional for every action."""
    d = batch.d
    check(case["kind"] in ("outside", "dispute", "partial", "missing"), "Answers need evidence")
    check(not case["claims"] and case["applicable_date"] == d.DAY.isoformat(), "Unexpected claim")
    messages = d.chat(case, chunks)
    text = case["text"]
    rendered = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
    sizes = dict(total=count(rendered), completion=count(messages[-1]["content"]) + 1)
    found = [chunks[k] for k in case["context"]]
    check(not any(is_heldout(r["version_id"], roots) for r in found), "Held-out context")
    day = d.DAY.isoformat()
    gates = dict(
        chatml=text.strip() == text
        and 0 < len(text.split()) <= 65
        and "\n" not in text
        and "<|" not in rendered.replace("<|im_start|>", "").replace("<|im_end|>", "")
        and (case["kind"] != "partial" or text.endswith("?")),
        budget=sizes["completion"] <= 192 and sizes["total"] <= 4096,
        temporal=all(
            r["valid_from"] <= day and (not r["valid_to"] or day < r["valid_to"]) for r in found
        )
        if found
        else None,
        duplicate_screen=True,
    )
    fields = (
        "version_id",
        "chunk_id",
        "content_hash",
        "source_url",
        "valid_from",
        "valid_to",
        "last_verified_at",
    )
    return dict(
        sample_id=digest(messages)[:20],
        messages=messages,
        scenario_group_id=case["group"],
        paraphrase_family_id=case["group"],
        template_group=case["group"],
        topic=case["topic"],
        kind=case["kind"],
        expected_action=d.ACTIONS[case["kind"]],
        difficulty=case["kind"],
        applicable_date=case["applicable_date"],
        sources=[{k: r[k] for k in fields} for r in found],
        source_version_ids=[r["version_id"] for r in found],
        calculator_inputs=None,
        duplicate_flags=[],
        direct_flags=[],
        validation_scores=gates,
        token_counts=sizes,
        claims=[],
        graph=None,
        cited_version_ids=[],
        **config,
        failures=sorted(k for k, v in gates.items() if v is False),
        review_status="pending_ai",
        training_allowed=False,
        human_approved=False,
        disposition="await_review",
        role="scenario",
        split=case["split"],
        required_evidence_sets=[],
        acceptable_alternative_evidence_sets=[],
    )


def open_rows(chunks):
    config = batch.prev.config("guarded_teacher")
    config.update(
        prompt_version="wave-open",
        generated_on=DAY,
        author="Gemini",
        teacher_model_revision=wave.pilot.AUTHOR,
    )
    roots = read(CONFIG)["heldout_provisions"]
    count = batch.prev.counter()
    cases = read(wave.BASE / "open/cases.json")
    return [stop_record(c, chunks, config, count, roots) for c in cases]


def reply(row):
    return key(row["messages"][-1]["content"].split("\n", 1)[1])


def unique(rows):
    """Keep the first copy of an identical question. Validation comes first."""
    seen = set()
    kept = []
    dropped = []
    for r in sorted(rows, key=lambda r: r["split"] != "val"):
        q = key(s.old.question(r))
        (dropped if q in seen else kept).append(r)
        seen.add(q)
    return kept, [r["sample_id"] for r in dropped]


def main(names):
    out = wave.BASE / ("screen-" + "-".join(names))
    prior = {n: silver_merge.research(n) for n in release.SPLITS}
    chunks, _, calc = batch.d.environment()
    calc.gate.graph.urls = batch.sc.portals(chunks.values())
    rows = []
    excluded = 0
    for name in names:
        if name == "open":
            rows += open_rows(chunks)
            continue
        folder = wave.BASE / name
        part, gone = s.assess(folder, read(folder / "pilot.json"), chunks, calc, DAY)
        rows += part
        excluded += len(gone)
    masks = s.points.masks(rows)
    rows, repeated = unique(rows)
    prompts = [s.old.question(r) for r in rows]
    protected = s.controls() + [s.old.question(r) for part in prior.values() for r in part]
    protected = list(dict.fromkeys(protected))
    hits, links = s.prev.leakage(
        [dict(query_text=q) for q in prompts], prompts + protected, s.vectors(prompts + protected)
    )
    keys = {n: set().union(*(s.sc.source_keys(r) for r in part)) for n, part in prior.items()}
    answers = {reply(r) for part in prior.values() for r in part}
    for i, r in enumerate(rows):
        if s.sc.source_keys(r) & keys["train" if r["split"] == "val" else "val"]:
            hits[i].add("previous_split")
        if reply(r) in answers:
            hits[i].add("previous_answer")
    kept = s.select(rows, hits, links)
    freeze(out / "screened.json", rows)
    freeze(out / "candidates.json", kept)

    def shape(r):
        return f"{r['expected_action']}/{'passages' if r['sources'] else 'empty'}"

    report = dict(
        waves=names,
        excluded=excluded,
        repeated_questions=repeated,
        drafted=dict(Counter(map(shape, rows))),
        passed=dict(Counter(map(shape, kept))),
        flags=dict(Counter(f for r in rows for f in r["duplicate_flags"])),
        stats=s.stats(rows),
        masks=masks,
        previous={n: digest(p) for n, p in prior.items()},
        candidates_sha256=digest(kept),
        human_approved=0,
        training_allowed=False,
    )
    freeze(out / "report.json", report)
    print(json.dumps({k: report[k] for k in ("excluded", "drafted", "passed", "flags")}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("names", nargs="+")
    main(cli.parse_args().names)
