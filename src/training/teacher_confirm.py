"""Fresh confirmation of the D33.5 guarded policy. No benchmark outputs enter SFT."""

import argparse
import subprocess
import tempfile
from pathlib import Path
from src.training import teacher_staged as t
from src.training import teacher_revision as rev
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read

ROOT = t.ROOT / "confirm"
TABLE = Path("configs/teacher_confirm.tsv")
REPORT = Path("docs/teacher_confirm.json")
CODEX_PACKET = "f0b35f466b2fd51ecaad746cb0158d0ecfe839d8595c86fb4ae1b2fff53ea301"
CODEX = {
    "8198498548268621": [
        "AB",
        "11",
        "A xác định bên nhận dữ liệu và B xác định cơ quan chủ trì vận động. Cả hai đều là cơ quan BHXH.",
    ],
    "beb7fb6daf21d36e": [
        "AB",
        "11",
        "B xác định vốn nhà nước và phát triển kinh tế xã hội tại địa phương. A xác định hình thức tham gia thực hiện của cộng đồng.",
    ],
}


def protocol():
    from src.training.sft_expansion import articles, dev_versions, load_dev

    rows = t.previous.groups(TABLE)
    old = t.previous.groups(t.TABLE) + t.previous.groups(t.TRANSFER)
    check(t.previous.articles(rows).isdisjoint(t.previous.articles(old)), "Seen article")
    p = t.prepare(TABLE)
    check(
        not {c["question"] for c in p["cases"]} & {v for r in old for v in r.values()},
        "Seen question",
    )
    protected = articles(v for r in load_dev() for v in dev_versions(r))
    protected.update(r["group"] for r in read(Path("outputs/d335/design.json"))["rows"])
    check(
        not articles(s["version_id"] for s in p["sources"].values()) & protected,
        "Protected article",
    )
    return p


def lock(p):
    return dict(
        pilot=p,
        models=t.MODELS,
        prompts=[t.PREFIX, t.INSTRUCTIONS, t.SHORT, rev.STYLE, rev.RUBRIC],
        retry="length once, numbered once on style trigger, revert rejected edits",
        implementations=[digest(Path(m.__file__).read_text(encoding="utf8")) for m in (t, rev)],
        table=digest(t.previous.groups(TABLE)),
        purpose="teacher_evaluation_only",
    )


def parse_grade(packet, raw):
    # Accept a prose preface only when exactly one complete JSON array follows.
    # Keep raw model output and the original request untouched on disk.
    start = raw.index("[")
    check("]" not in raw[:start] and "{" not in raw[:start], "Ambiguous grade")
    return t.decode(packet, raw[start:], "review")


def grade(folder, rows, execute):
    # Use the original shuffled packet boundaries even on resume.
    answers = {}
    for i, packet in enumerate(t.packets(rows, "review")):
        packet["prompt"] = rev.RUBRIC + "\n" + packet["prompt"]
        dest = folder / "ordered" / f"{i}.json"
        if folder == ROOT and i == 0:
            dest = folder / "review/0.json"
        freeze(dest.with_suffix(".request.json"), packet)
        if folder == ROOT / "recheck" and digest(packet) == CODEX_PACKET:
            check(packet["ids"] == list(CODEX), "Changed recheck")
            freeze(
                dest.with_suffix(".codex.json"),
                dict(reviewer="Codex", marks=CODEX, sha256=CODEX_PACKET),
            )
            answers.update(CODEX)
            continue
        if execute and not dest.exists():
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                result = subprocess.run(
                    [
                        str(Path.home() / ".gemini/bin/agy.exe"),
                        "--disable-slash-commands",
                        "--model",
                        packet["model"],
                        "--print-timeout",
                        "300s",
                        "--print",
                        packet["prompt"],
                    ],
                    cwd=tmp,
                    capture_output=True,
                    encoding="utf8",
                    timeout=330,
                )
            check(result.returncode == 0, "Review failed")
            freeze(dest, dict(sha256=digest(packet), text=result.stdout))
        res = read(dest)
        check(res["sha256"] == digest(packet), "Wrong response")
        decoded = parse_grade(packet, res["text"])
        check(not answers.keys() & decoded.keys(), "Repeated review")
        answers.update(decoded)
        print("Reviewed", folder.name, len(answers), flush=True)
    return answers


def run(send=None, export=False):
    p = read(ROOT / "lock.json")["pilot"] if send else protocol()
    data = lock(p)
    freeze(ROOT / "lock.json", data)
    check(not send or digest(data) == send, "Changed confirmation")
    print("Protocol", digest(data), flush=True)
    if export:
        return
    execute = bool(send)
    proposals = t.collect(ROOT, "route", t.request_rows(p, "route"), execute)
    routes = t.routes_for(p, proposals)
    written = t.collect(ROOT, "write", t.request_rows(p, "write", routes=routes), execute)
    original = t.build(p, routes, written)
    filtered = t.filter_again(p, original)
    base, short = t.shorten(ROOT, p, routes, written, filtered, execute)
    changes = t.collect(
        ROOT / "style", "write", rev.requests(p, routes, base), execute, extra=rev.STYLE
    )
    subset = p | dict(cases=[c for c in p["cases"] if c["id"] in changes])
    revised = t.filter_again(subset, t.build(subset, routes, changes))
    final = rev.apply_safe(base, revised)
    freeze(ROOT / "final.json", final)
    marks = grade(ROOT, t.request_rows(p, "review", outputs=original), execute)
    new = [
        r
        for r in t.request_rows(p, "review", outputs=final)
        if final[r[0]]["draft"] != original[r[0]]["draft"]
    ]
    updates = grade(ROOT / "recheck", new, execute)
    initial, _, _ = t.evaluate(p, routes, original, marks, TABLE)
    report, scores, bad = t.evaluate(p, routes, final, marks | updates, TABLE)
    check(set(CODEX) <= updates.keys(), "Missing Codex rechecks")
    worst = marks | updates | {k: [v[0], "00", "Conservative bound"] for k, v in CODEX.items()}
    lower, _, _ = t.evaluate(p, routes, final, worst, TABLE)
    check(len(scores) == 100 and len(report["metrics"]) == 9, "Incomplete evaluation")
    freeze(ROOT / "scores.json", scores)
    freeze(ROOT / "failures.json", bad)
    freeze(ROOT / "marks.json", marks | updates)
    result = dict(
        lock_sha256=digest(data),
        first=initial,
        final=report,
        length_retries=len(short),
        style_attempts=len(revised),
        changed=len(new),
        meets_thresholds=not report["failed"] and not lower["failed"],
        conservative=lower["metrics"],
        recheck_reviewers={"Claude": len(updates) - len(CODEX), "Codex": len(CODEX)},
        deviation="Claude quota exhausted on last two rewrites. Codex reviewed these separately. Conservative scores count both as failed for meaning and style.",
        training_allowed=False,
        human_approved=0,
    )
    freeze(REPORT, result)
    print(report["metrics"], report["failed"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--export", action="store_true")
    cli.add_argument("--send")
    args = cli.parse_args()
    run(args.send, args.export)
