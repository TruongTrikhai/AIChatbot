"""Targeted cross-document feasibility pilot, independent of the v2.2 snapshot."""

import argparse
from pathlib import Path

from src.training import silver_batch as batch
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read

ROOT = Path("outputs/silver/pairs")
TABLE = Path("configs/silver_pairs.tsv")


def design():
    check(batch.teacher_ready(read(batch.confirm.REPORT)), "Teacher failed")
    pool = batch.available()
    aliases = {}
    for cid, r in pool.items():
        if r["kind"] != "clause" or not batch.prev.suitable(r):
            continue
        pieces = r["version_id"].split("_")
        alias = pieces[0].split("-")[0] + "_" + pieces[1][1:] + "." + pieces[2][1:]
        check(alias not in aliases, "Ambiguous ID")
        aliases[alias] = cid
    sources = {}
    cases = []
    for line in TABLE.read_text(encoding="utf8").splitlines():
        a, b, topic, q = line.split(" ", 3)
        ids = [aliases[a], aliases[b]]
        check(pool[ids[0]]["doc_number"] != pool[ids[1]]["doc_number"], "Single document")
        groups = [batch.d.mining.article(pool[cid]["version_id"]) for cid in ids]
        sides = {batch.prev.side(g) for g in groups}
        check(len(sides) == 1, "Cannot mix splits")
        block = dict(
            ids=ids,
            texts=[batch.prev.text(pool[k]) for k in ids],
            groups=sorted(groups),
            split=sides.pop(),
        )
        # Reuse the confirmed ordering and date policy, keeping only the dual-source request.
        prompts = [topic.replace("_", " "), q]
        pilot = batch.prepare([block], [prompts], pool, kinds=("both",))
        sources.update(pilot["sources"])
        cases.append(pilot["cases"][0])
    check(len({c["id"] for c in cases}) == len(cases), "Repeated question")
    return dict(
        cases=cases,
        sources=sources,
        models=batch.t.MODELS,
        teacher=read(batch.confirm.REPORT)["lock_sha256"],
    )


def run(send=None, export=False):
    pilot = read(ROOT / "pilot.json") if send else design()
    freeze(ROOT / "pilot.json", pilot)
    check(
        pilot["models"] == batch.t.MODELS and batch.teacher_ready(read(batch.confirm.REPORT)),
        "Changed teacher",
    )
    print(digest(pilot), flush=True)
    if export:
        return
    check(not send or send == digest(pilot), "Invalid pair protocol")
    results = batch.generate(ROOT, pilot, bool(send))
    print(len(results), flush=True)
    if not send:
        screen(pilot)


def screen(pilot):
    from src.training import silver_release as release, silver_screen as s
    from src.utils.split_audit import key
    from collections import defaultdict

    prior = {name: release.research(name) for name in release.SPLITS}
    chunks, _, calc = batch.d.environment()
    calc.gate.graph.urls = batch.sc.portals(chunks.values())
    rows, excluded = s.assess(ROOT, pilot, chunks, calc, "2026-12-25")
    for r in rows:
        r["author"] = "Codex question / Gemini answer"
    masks = s.points.masks(rows)
    protected = s.controls() + [s.old.question(r) for part in prior.values() for r in part]
    prompts = [s.old.question(r) for r in rows]
    hits, links = s.prev.leakage(
        [dict(query_text=q) for q in prompts], prompts + protected, s.vectors(prompts + protected)
    )
    old_keys = defaultdict(set)
    answers = set()
    for name, part in prior.items():
        for r in part:
            old_keys[name].update(s.sc.source_keys(r))
            answers.add(key(r["messages"][-1]["content"].split("\n", 1)[1]))
    for i, r in enumerate(rows):
        if s.sc.source_keys(r) & old_keys["train" if r["split"] == "val" else "val"]:
            hits[i].add("previous_split")
        if key(r["messages"][-1]["content"].split("\n", 1)[1]) in answers:
            hits[i].add("previous_answer")
    kept = s.select(rows, hits, links)
    freeze(ROOT / "screened.json", rows)
    freeze(ROOT / "candidates.json", kept)
    report = dict(
        pilot_sha256=digest(pilot),
        generated=len(pilot["cases"]),
        excluded=len(excluded),
        stats=s.stats(rows),
        masks=masks,
        candidates_sha256=digest(kept),
        screened_sha256=digest(rows),
        previous=read(release.REPORT)["split_sha256"],
        training_allowed=False,
        human_approved=0,
    )
    freeze(ROOT / "screen.json", report)
    print(report)


def peer(send=None):
    from src.training.silver_critique import review_rows

    rows = read(ROOT / "candidates.json")
    check(
        digest(rows) == read(ROOT / "screen.json")["candidates_sha256"], "Changed pair candidates"
    )
    return review_rows(ROOT, rows, send)


NOTES = {
    "ed593026786e466420ab": (
        False,
        "Cả hai ý dùng 'đoạn này' dù nguồn được hỏi theo thứ tự ngược với câu trả lời.",
    ),
    "dc6bf004c9393b499ffb": (
        False,
        "Chưa gắn phạm vi khiếu nại với luật hay nghị định, tham chiếu mơ hồ.",
    ),
    "5d3fd9950afce48d9bbd": (
        True,
        "Tách ba loại bảo hiểm có hợp tác quốc tế khỏi hoạt động nghiên cứu về bảo hiểm thất nghiệp.",
    ),
    "4b16f2215b44bfece17f": (
        True,
        "Phân biệt điều kiện làm việc an toàn của người lao động với quyền lợi và trách nhiệm quản lý của bên sử dụng.",
    ),
}


def close():
    from src.training import (
        silver_release as release,
        silver_review as review,
        silver_screen as s,
        silver_critique as critique,
    )

    report = release.load(ROOT / "screen.json")
    inputs = release.locked(
        ROOT / "candidates.json", "ce4fa98cfe34c621d19088b780e7a97ecc1528dd44c95c8ddd7fd466d5473344"
    )
    check(report["candidates_sha256"] == digest(inputs), "Stale screen")
    marks = peer()
    rows = {r["sample_id"]: r for r in inputs}
    check(len(rows) == len(inputs) and rows.keys() == NOTES.keys() == marks.keys(), "Missing pairs")
    chunks, _, _ = batch.d.environment()
    entries = []
    for uid, row in rows.items():
        positive, reason = NOTES[uid]
        versions, _, errors = review.inspect(row, "S", chunks)
        check(
            not errors
            and not row["duplicate_flags"]
            and len({v.split("_")[0] for v in row["cited_version_ids"]}) == 2,
            "Invalid pair",
        )
        check(critique.judge.agreement(row, marks[uid]) == positive, "Re-evaluate changed opinion")
        entries.append(
            dict(
                sample_id=uid,
                role=row["role"],
                split=row["split"],
                content_sha256=digest(row["messages"]),
                context_sha256=digest(row),
                author=row["author"],
                model=row["teacher_model_revision"],
                reviewer="Codex",
                self_review=True,
                rereview=True,
                reviewed_at="2026-12-25T13:05+07:00",
                critiques={critique.MODEL: marks[uid]},
                versions=versions,
                checks=row["validation_scores"],
                decision="accept" if positive else "hold",
                reason=reason,
                review_status="ai_reviewed" if positive else "hold",
                human_approved=False,
                training_allowed=False,
            )
        )
    ledger = dict(schema="silver-pairs-v1", records=entries)
    review.validate(ledger, rows, digest(ledger))
    additional = release.split_rows(ledger, rows)
    combined = {name: release.research(name) + part for name, part in additional.items()}
    train, val = [
        set().union(*(s.sc.source_keys(r) for r in combined[name])) for name in release.SPLITS
    ]
    check(not train & val, "Prior split overlap")
    all_rows = combined["train"] + combined["val"]
    check(len({r["sample_id"] for r in all_rows}) == len(all_rows), "Repeated sample")
    check(report["previous"] == read(release.REPORT)["split_sha256"], "Stale base")
    freeze(ROOT / "ledger.json", ledger)
    for name, part in combined.items():
        freeze(ROOT / f"{name}.json", part)
    result = dict(
        screen=report,
        ledger_sha256=digest(ledger),
        self_review=len(entries),
        peer_review=len(marks),
        accepted=sum(map(len, additional.values())),
        merged=s.stats(all_rows),
        masks=s.old.mask_check(all_rows),
        split_sha256={name: digest(rows_) for name, rows_ in combined.items()},
        shortfall=1500 - len(all_rows),
        human_approved=0,
        training_allowed=False,
        gate_c="pilot_only",
        day34="skipped",
    )
    freeze(Path("docs/silver_pairs.json"), result)
    print(result["merged"])


def research(split):
    """Verify the extension and the original split together before returning either."""
    from src.training import silver_release as release, silver_review as review

    check(split in release.SPLITS, "Unknown split")
    report = release.load(Path("docs/silver_pairs.json"))
    check(
        report["screen"]["previous"] == release.load(release.REPORT)["split_sha256"], "Changed base"
    )
    rows = release.locked(ROOT / "candidates.json", report["screen"]["candidates_sha256"])
    by_id = {r["sample_id"]: r for r in rows}
    ledger = release.load(ROOT / "ledger.json")
    review.validate(ledger, by_id, report["ledger_sha256"])
    added = release.split_rows(ledger, by_id)
    expected = release.research(split) + added[split]
    data = release.locked(ROOT / f"{split}.json", report["split_sha256"][split])
    check(digest(data) == digest(expected), "Unexpected merged split")
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--send")
    cli.add_argument("--export", action="store_true")
    cli.add_argument("--review", action="store_true")
    cli.add_argument("--close", action="store_true")
    args = cli.parse_args()
    if args.close:
        close()
    elif args.review:
        peer(args.send)
    else:
        run(args.send, args.export)
