"""Development-only retry on surface risks. No access to review marks during writing."""

import argparse
from pathlib import Path
import re

from src.training import teacher_staged as ts
from src.training.teacher_pilot import digest, freeze, read
from src.training.sft_pilot_d31 import check

FOLDER = ts.ROOT / "transfer"
DEST = FOLDER / "numbered"
STYLE = """Giữ số khoản gốc ở đầu mỗi đoạn để xác định đúng nội dung. Trả lời trực tiếp trong tối đa 45 từ, bỏ câu rào đón chung về phạm vi kết luận, không lặp 'đoạn này'. Chỉ nêu giới hạn cụ thể thật sự ảnh hưởng đến kết luận. Giữ đúng ngoại lệ và dữ kiện."""
RUBRIC = """Chỉ xuất đúng một mảng JSON duy nhất. Mọi hàng có đúng 4 phần tử, ví dụ [0,"Q","11",""]. Chấm tính tự nhiên độc lập với nội dung."""


def requests(pilot, routes, baseline):
    by_id = {c["id"]: c for c in pilot["cases"]}
    result = []
    for uid, (q, fact, selected) in ts.request_rows(pilot, "write", routes=routes):
        draft = baseline[uid]["draft"]
        if not draft or not re.search(
            r"kết luận|đoạn|tuy nhiên|chỉ xác nhận|chỉ dựa", draft["text"], re.I
        ):
            continue
        aliases = dict(zip("AB", by_id[uid]["sources"], strict=True))
        numbered = {
            k: " ".join(pilot["sources"][aliases[k]]["verbatim_text"].split()) for k in selected
        }
        check(
            all(re.sub(r"^\d+\.\s*", "", v) == selected[k] for k, v in numbered.items()),
            "Source mismatch",
        )
        result.append((uid, [q, fact, numbered]))
    return result


def apply_safe(base, changed):
    # The choice is made before reading marks. A new draft cannot override
    # a passing response if the existing verifier rejects it.
    return base | {uid: r for uid, r in changed.items() if r["response"] and not r["issues"]}


def run(send=None):
    pilot = read(FOLDER / "locked.json")
    routes = read(FOLDER / "routes.json")
    base = read(FOLDER / "short/outputs.json")
    original = read(Path("docs/teacher_transfer.json"))["after_retry"]
    check(
        digest(pilot) == original["protocol_sha256"]
        and digest(routes) == original["routes_sha256"]
        and digest(base) == original["output_sha256"]
        and (not send or digest(pilot) == send),
        "Changed transfer",
    )
    req = requests(pilot, routes, base)
    written = ts.collect(DEST, "write", req, bool(send), extra=STYLE)
    subset = pilot | dict(cases=[c for c in pilot["cases"] if c["id"] in written])
    changed = ts.filter_again(subset, ts.build(subset, routes, written))
    safe = apply_safe(base, changed)
    outputs = base | changed
    freeze(DEST / "outputs.json", outputs)
    reviews = ts.request_rows(subset, "review", outputs=outputs)
    ratings = ts.collect(DEST, "review", reviews, bool(send), extra=RUBRIC)
    marks = read(FOLDER / "short/marks.json")
    check(
        digest(marks) == original["review_sha256"] and ratings.keys() == changed.keys(),
        "Changed marks",
    )
    result, rows, bad = ts.evaluate(pilot, routes, outputs, marks | ratings, ts.TRANSFER)
    before = read(FOLDER / "short/scores.json")

    def ok(data):
        return {r["id"] for r in data if r["validation_scores"]["overall"]}

    result.update(
        development_only=True,
        rewritten=len(changed),
        gained=len(ok(rows) - ok(before)),
        lost=len(ok(before) - ok(rows)),
        style_sha256=digest([STYLE, RUBRIC]),
    )
    freeze(DEST / "failures.json", bad)
    freeze(DEST / "scores.json", rows)
    freeze(Path("docs/teacher_revision.json"), result)
    revised = {uid: ratings[uid] for uid in changed if safe[uid] != base[uid]}
    guarded, screened, failures = ts.evaluate(pilot, routes, safe, marks | revised, ts.TRANSFER)
    guarded.update(
        development_only=True,
        replacements=len(revised),
        attempts=len(changed),
        gained=len(ok(screened) - ok(before)),
        lost=len(ok(before) - ok(screened)),
        style_sha256=digest([STYLE, RUBRIC]),
    )
    freeze(DEST / "guarded_outputs.json", safe)
    freeze(DEST / "guarded_failures.json", failures)
    freeze(DEST / "guarded_scores.json", screened)
    freeze(Path("docs/teacher_guarded.json"), guarded)
    print("Guarded", guarded["metrics"], guarded["failed"])
    ts.human_packet(subset, changed, DEST / "review.html")
    print(result["metrics"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--send")
    run(parser.parse_args().send)
