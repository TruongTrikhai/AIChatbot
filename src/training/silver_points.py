"""Screen parent/point extract pairs. Keep the literal control separate from scenarios."""

from collections import Counter
from pathlib import Path
import re
import unicodedata

from src.training import silver_batch as batch
from src.training.teacher_pilot import digest, freeze
from src.training.sft_pilot_d31 import check
from src.utils.split_audit import key

d, prev = batch.d, batch.prev
ROOT = Path("outputs/silver/points")
FORMS = {
    "train": {
        "both": [
            "Trích phần dẫn có “{a}” rồi đến điểm ghi “{b}”.",
            "Tôi cần nguyên văn phần mở đầu “{a}…” kèm điểm có cụm “{b}”.",
            "Chép phần dẫn chứa “{a}” và nguyên điểm nói đến “{b}” để tôi đối chiếu.",
            "Xin dẫn đầy đủ hai phần theo thứ tự “{a}” và “{b}”.",
        ],
        "one": [
            "Trong danh sách này, điểm nào ghi “{b}”? Trích trọn điểm đó.",
            "Xin nguyên văn điểm đề cập “{b}”.",
            "Tôi cần chép đúng điểm có cụm “{b}” trong {loc}.",
        ],
    },
    "val": {
        "both": [
            "Đưa giúp tôi cả lời dẫn nhắc đến “{a}” lẫn nội dung điểm có “{b}”, giữ đúng câu chữ.",
            "Tôi thấy “{b}”. Hãy chép nguyên phần dẫn có “{a}” trước rồi chép điểm này.",
        ],
        "one": [
            "Dẫn lại riêng điểm chứa đoạn “{b}” thuộc {loc}.",
            "Bản gốc viết thế nào ở điểm có chữ “{b}”?",
        ],
    },
}


def anchor(src, other):
    tokens = prev.text(src).split()[1:]
    for n in range(min(14, len(tokens) - 1), 3, -1):
        for i in sorted(range(len(tokens) - n + 1), key=lambda i: abs(2 * i + n - len(tokens))):
            s = " ".join(tokens[i : i + n]).strip(" ,:;.")
            if (
                len(key(s)) >= 18
                and prev.contains_phrase(s, prev.text(src))
                and not prev.contains_phrase(s, prev.text(other))
            ):
                return s
    return ""


def design(pool):
    by = {r["provision_id"]: r for r in pool.values()}
    cases = []
    seen = set()
    for cid, r in sorted(pool.items()):
        if r["kind"] != "point" or not prev.suitable(r):
            continue
        p = by.get(r["parent_provision_id"])
        if not p or not prev.text(p).endswith(":") or p["doc_number"] != r["doc_number"]:
            continue
        if len(prev.text(p).split()) > 145 or re.search(r"[|…]|\.\.\.", prev.text(p)):
            continue
        group = d.mining.article(r["version_id"])
        if d.mining.article(p["version_id"]) != group:
            continue
        a, b = anchor(p, r), anchor(r, p)
        if not b:
            continue
        kind = "both" if a and len((prev.text(p) + " " + prev.text(r)).split()) <= 65 else "one"
        cites = [p, r] if kind == "both" else [r]
        anchors = [a, b] if kind == "both" else [b]
        side = prev.side(group)
        forms = FORMS[side][kind]
        form = forms[int(digest(cid)[:8], 16) % len(forms)]
        query = form.format(a=a, b=b, loc=prev.location(p))
        answer = " ".join(prev.text(s) for s in cites)
        if ("q", key(query)) in seen or ("a", key(answer)) in seen:
            continue
        seen.update({("q", key(query)), ("a", key(answer))})
        ids = [p["chunk_id"], cid]
        cases.append(
            dict(
                group=group,
                kind=kind,
                form=form,
                topic=r["doc_number"],
                split=side,
                applicable_date=d.DAY.isoformat(),
                claims=[(s["chunk_id"], prev.text(s)) for s in cites],
                context=ids if int(digest(query)[0], 16) % 2 else ids[::-1],
                query_text=query,
                text=answer,
                anchors=anchors,
            )
        )
    return cases


def masks(rows):
    # A verbatim quote must survive the tokenizer, including its Unicode form.
    stable = []
    for r in rows:
        content = r["messages"][-1]["content"]
        same = unicodedata.is_normalized("NFC", content)
        r["validation_scores"]["unicode_roundtrip"] = same
        if same:
            stable.append(r)
    return batch.old.mask_check(stable) | dict(held_non_nfc=len(rows) - len(stable))


def main():
    cases = design(batch.available())
    print("Parent and point", len(cases), Counter(c["kind"] for c in cases), flush=True)
    chunks, _, calc = d.environment()
    calc.gate.graph.urls = batch.sc.portals(chunks.values())
    scores = {}
    meta = []
    pairs = sorted({(chunks[k]["verbatim_text"], t) for c in cases for k, t in c["claims"]})
    for i in range(0, len(pairs), 400):
        part = pairs[i : i + 400]
        raw, run = batch.old.cached(ROOT, "nli", part, day="D32")
        scores.update(
            {p: d.aggregate_nli_scores([d.softmax3(v)]) for p, v in zip(part, raw, strict=True)}
        )
        meta.append(run)
    rows = prev.assemble(cases, chunks, calc, prev.counter(), scores)
    for c, r in zip(cases, rows, strict=True):
        r.update(
            split=c["split"],
            generated_on="2026-12-24",
            review_status="pending_ai",
            scenario_group_id=c["group"],
            paraphrase_family_id=c["group"],
            prompt_version="v22-structural",
            generation_config=dict(forms=digest(FORMS), method="parent_point_control"),
            role="lookup_control",
            human_approved=False,
        )
        check(
            all(
                prev.contains_phrase(a, t)
                for a, (_, t) in zip(c["anchors"], c["claims"], strict=True)
            ),
            "Changed citation",
        )
    freeze(ROOT / "raw.json", rows)
    print(
        dict(Counter(k for r in rows for k, v in r["validation_scores"].items() if v is False)),
        flush=True,
    )
    print(masks(rows))


if __name__ == "__main__":
    main()
