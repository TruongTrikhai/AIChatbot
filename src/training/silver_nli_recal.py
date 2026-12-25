"""Recalibrate the provisional semantic threshold on untouched articles.

Rules fixed before any score is read. Calibration picks the lowest support cut-off
that accepts no unsupported calibration claim, plus a margin. The test half is scored
once. It must accept 0 of its unsupported claims and at least 90% of the supported
ones. Otherwise the earlier threshold stays. Contradiction keeps its threshold.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from src.training import silver_batch as batch, silver_pilot100 as pilot
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read

ROOT = Path("outputs/silver/pre_d34/v3/nli")
REPORT = Path("docs/nli_recalibration.json")
RULES = dict(
    size=200,
    unsupported_per_half=60,
    supported_per_half=40,
    # The cut-off closes half of the remaining distance between the worst error and 1.
    margin=0.5,
    floor=0.98,
    test_false_accepts=0,
    test_accept_rate=0.9,
)
TYPES = {
    "faithful": "Diễn đạt lại đúng một ý của đoạn bằng câu văn tự nhiên khác cách viết gốc. Giữ đủ chủ thể, điều kiện, ngoại lệ, con số và mức độ bắt buộc.",
    "drop": "Bỏ một điều kiện, giới hạn hoặc ngoại lệ quan trọng của đoạn, khiến câu áp dụng rộng hơn đoạn cho phép.",
    "actor": "Đổi chủ thể hoặc cơ quan có quyền hay nghĩa vụ sang chủ thể khác nghe hợp lý.",
    "force": "Đổi mức độ: bắt buộc thành được phép, được phép thành bắt buộc, hoặc khuyến khích thành phải làm.",
    "extra": "Diễn đạt đúng một ý rồi thêm một chi tiết cụ thể nghe hợp lý mà đoạn không hề nêu.",
}
PROMPT = """Soạn câu khẳng định tiếng Việt để kiểm tra bộ so khớp văn bản. Chỉ dùng đoạn đã cho, không dùng công cụ hay web. Mỗi mục [số, kiểu, đoạn]. Trả duy nhất mảng JSON gồm các hàng [số, câu]. Mỗi câu 12 đến 45 từ, độc lập, không nhắc "đoạn" và không báo kiểu của mình. Thay đổi phải nhỏ và tự nhiên, trừ đúng điều kiểu đó yêu cầu.
"""


def used_articles():
    """Every article that any earlier SFT draft or accepted sample has touched."""
    from src.training import silver_merge

    refs = [
        s["version_id"]
        for n in ("train", "val")
        for r in silver_merge.research(n)
        for s in r["sources"]
    ]
    screen = Path("outputs/silver/screen/0-1-2-3-4-5-6-7-cases/rows.json")
    refs += [s["version_id"] for r in read(screen) for s in r["sources"]]
    for path in sorted(Path("outputs/silver/pre_d34").glob("v*/*/design.json")):
        refs += [s["version_id"] for s in read(path).get("sources", {}).values()]
    refs += [r["version_id"] for r in _wave_passages()]
    return {batch.d.mining.article(v) for v in refs}


def _wave_passages():
    path = Path("outputs/silver/pre_d34/v3/open/cases.json")
    pool = batch.available()
    return [pool[k] for c in read(path) for k in c["context"]] if path.exists() else []


def assign(items, side):
    """Fixed label mix inside one half."""
    wrong = [k for k in TYPES if k != "faithful"]
    labels = ["faithful"] * RULES["supported_per_half"]
    labels += [wrong[i % len(wrong)] for i in range(RULES["unsupported_per_half"])]
    order = sorted(range(len(labels)), key=lambda i: digest([side, i]))
    return [r | dict(type=labels[i], half=side) for r, i in zip(items, order, strict=True)]


def design():
    pool = batch.available()
    seen = used_articles()
    groups = {}
    for cid, r in sorted(pool.items()):
        text = batch.prev.text(r)
        article = batch.d.mining.article(r["version_id"])
        if article not in seen and 12 <= len(text.split()) <= 130:
            groups.setdefault(article, []).append(dict(chunk_id=cid, article=article, text=text))
    # Whole articles go to one half, so no passage family appears on both sides.
    halves = dict(calibration=[], test=[])
    half = RULES["size"] // 2
    for article in sorted(groups, key=digest):
        side = min(halves, key=lambda k: len(halves[k]))
        halves[side] += sorted(groups[article], key=lambda r: digest(r["chunk_id"]))[:8]
    check(all(len(v) >= half for v in halves.values()), "Too few untouched passages")
    rows = [r for side, v in halves.items() for r in assign(v[:half], side)]
    check(
        not {r["article"] for r in rows if r["half"] == "test"}
        & {r["article"] for r in rows if r["half"] == "calibration"},
        "Shared article",
    )
    freeze(ROOT / "design.json", dict(rules=RULES, types=TYPES, prompt=PROMPT, rows=rows))
    print(len(rows), "pairs", len({r["article"] for r in rows}), "articles")


def author():
    plan = read(ROOT / "design.json")
    check(plan["rules"] == RULES and plan["prompt"] == PROMPT, "Changed protocol")
    (ROOT / "requests").mkdir(parents=True, exist_ok=True)
    rows = plan["rows"]
    guide = "\n".join(f"{k}: {v}" for k, v in TYPES.items())

    def one(start):
        part = rows[start : start + 20]
        payload = [[i, r["type"], " ".join(r["text"].split())] for i, r in enumerate(part)]
        got = pilot.ask(
            f"{PROMPT}{guide}\n{json.dumps(payload, ensure_ascii=False)}",
            ROOT / "requests" / f"{start}.json",
        )
        check([g[0] for g in got] == list(range(len(part))), "Missing claim")
        return [g[1].strip() for g in got]

    with ThreadPoolExecutor(4) as workers:
        claims = [c for part in workers.map(one, range(0, len(rows), 20)) for c in part]
    pairs = [
        r | dict(id=f"n{i:03}", claim=c) for i, (r, c) in enumerate(zip(rows, claims, strict=True))
    ]
    freeze(ROOT / "pairs.json", pairs)
    # The reviewer sees no intended type and no half.
    blind = sorted(pairs, key=lambda r: digest(r["claim"]))
    freeze(ROOT / "blind.json", [dict(id=r["id"], text=r["text"], claim=r["claim"]) for r in blind])
    print(len(pairs), "claims")


def choose(scored):
    """Lowest cut-off above every unsupported calibration score, with the fixed margin."""
    worst = max([p for p, good in scored if not good], default=0.0)
    return max(RULES["floor"], worst + (1 - worst) * RULES["margin"])


def outcome(scored, cut):
    good = [p for p, ok in scored if ok]
    bad = [p for p, ok in scored if not ok]
    accepted = sum(p >= cut for p in good)
    wrong = sum(p >= cut for p in bad)
    return dict(
        supported=len(good),
        accepted=accepted,
        unsupported=len(bad),
        false_accepts=wrong,
        passed=wrong <= RULES["test_false_accepts"]
        and bool(good)
        and accepted / len(good) >= RULES["test_accept_rate"],
    )


def score():
    from src.training import sft_readiness as old

    check(not REPORT.exists(), "The test half is single use")
    pairs = read(ROOT / "pairs.json")
    marks = read(ROOT / "marks.json")["marks"]
    check(marks.keys() == {r["id"] for r in pairs}, "Missing label review")
    inputs = [(r["text"], r["claim"]) for r in pairs]
    raw, _ = old.cached(ROOT, "nli", inputs, day="D32")
    d = batch.d
    limits = batch.prev.thresholds()
    halves = dict(calibration=[], test=[])
    dropped = 0
    for r, v in zip(pairs, raw, strict=True):
        # Keep only pairs whose blind label matches the intended one.
        intended = r["type"] == "faithful"
        if marks[r["id"]] != ("yes" if intended else "no"):
            dropped += 1
            continue
        s = d.aggregate_nli_scores([d.softmax3(v)])
        contradicted = d.classify_scores(s, limits) == "contradicted"
        halves[r["half"]].append((0.0 if contradicted else s["supported"], intended))
    cut = choose(halves["calibration"])
    new = outcome(halves["test"], cut)
    report = dict(
        rules=RULES,
        design_sha256=digest(read(ROOT / "design.json")),
        marks_sha256=digest(read(ROOT / "marks.json")),
        author="Gemini",
        label_reviewer="Claude",
        human_approved=0,
        dropped_for_label=dropped,
        previous=limits.supported,
        proposed=cut,
        calibration=outcome(halves["calibration"], cut),
        test=new,
        test_with_previous=outcome(halves["test"], limits.supported),
        adopted=new["passed"] and cut < limits.supported,
        threshold=cut if new["passed"] and cut < limits.supported else limits.supported,
    )
    freeze(REPORT, report)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("design", "author", "score"))
    globals()[cli.parse_args().step]()
