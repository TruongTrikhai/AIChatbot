"""Create and recheck isolated child drafts without editing any historical score."""

from collections import Counter
from pathlib import Path
import json

from src.training import silver_review as review, sft_readiness as old
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import read, freeze, digest

ROOT = Path("outputs/silver/repairs")
d, prev, sc = old.d, old.prev, old.sc


def nli(cases, chunks, folder):
    inputs = sorted(
        {p for c in cases for p in sc.ablations(c, chunks)}
        | {(chunks[k]["verbatim_text"], t) for c in cases for k, t in c["claims"]}
    )
    if not inputs:
        return {}, None
    raw, meta = old.cached(folder, "nli", inputs, day="D32")
    return {
        p: d.aggregate_nli_scores([d.softmax3(v)]) for p, v in zip(inputs, raw, strict=True)
    }, meta


def proposals(rows, ledger, chunks):
    remaining = {m["aliases"][0]: m for m in ledger["records"] if m["decision"] == "fix"}
    cases = []
    for line in Path("configs/silver_repairs.tsv").read_text(encoding="utf8").splitlines():
        alias, q, action, refs, text = line.split("\t")
        parent = remaining.pop(alias)
        row = rows[parent["sample_id"]]
        original = json.loads(row["messages"][1]["content"])["cau_hoi"]
        context = [s["chunk_id"] for s in parent["sources"]]
        anchors = row.get("anchors", [])
        if text == "@verbatim":
            hits = [
                cid for cid in context if prev.contains_phrase(anchors[0], prev.text(chunks[cid]))
            ]
            check(hits == [context["AB".index(refs)]], "Ambiguous transcription")
            text = prev.text(chunks[hits[0]])
        if refs == "-":
            kind = {"clarify": "partial", "abstain": "missing"}[action]
            claims = []
        else:
            kind = "both" if refs == "AB" else "one"
            parts = text.split(". ", 1) if kind == "both" else [text]
            if kind == "both":
                parts[0] += "."
            claims = [(context["AB".index(k)], s) for k, s in zip(refs, parts, strict=True)]
        check(
            d.ACTIONS[kind] == action and text not in (row["messages"][-1]["content"], ""),
            "Invalid repair",
        )
        cases.append(
            dict(
                group=d.mining.article(chunks[context[0]]["version_id"]),
                kind=kind,
                applicable_date=row["applicable_date"],
                query_text=original if q == "-" else q,
                context=context,
                text=text,
                claims=claims,
                anchors=anchors,
                parent=parent,
                alias=alias,
            )
        )
    check(not remaining, "Unrepaired decision")
    return cases


def main():
    rows, _ = review.queue(read(review.CONFIG))
    ledger = read(review.ROOT / "ledger.json")
    review.validate(ledger, rows, read(review.REPORT)["ledger_sha256"])
    chunks, _, calc = d.environment()
    calc.gate.graph.urls = sc.portals(chunks.values())
    cases = proposals(rows, ledger, chunks)
    scores, meta = nli(cases, chunks, ROOT)
    count = prev.counter()
    roots = read(d.CONFIG)["heldout_provisions"]
    children = []
    for c in cases:
        if c["anchors"]:
            details = prev.verify_lookup(c, chunks, calc, count, scores, roots)
            gates = details.pop("validation_scores")
            messages = details.pop("messages")
        else:
            messages = d.chat(c, chunks)
            gates, details = d.validate(
                c, messages, chunks, calc, roots, scores, prev.thresholds(), count
            )
            if c["claims"]:
                gates["source_removed"] = all(
                    d.classify_scores(scores[p], prev.thresholds()) != "supported"
                    for p in sc.ablations(c, chunks)
                )
        parent = c["parent"]
        failed = [k for k, v in gates.items() if v is False]
        check(digest(messages) != parent["content_sha256"], "Unchanged draft")
        children.append(
            dict(
                alias=c["alias"],
                sample_id=digest(messages)[:20],
                parent_sample_id=parent["sample_id"],
                parent_sha256=parent["context_sha256"],
                role=parent["role"],
                split=parent["split"],
                sources=parent["sources"],
                author="Codex",
                messages=messages,
                validation_scores=gates,
                failures=failed,
                **details,
                review_status="hold" if failed else "pending_ai",
                human_approved=False,
                training_allowed=False,
            )
        )
    freeze(ROOT / "children.json", children)
    report = dict(
        children=len(children),
        status=dict(Counter(c["review_status"] for c in children)),
        failures=dict(Counter(e for c in children for e in c["failures"])),
        nli=meta,
        masks=old.mask_check(children),
        digest=digest(children),
        training_allowed=False,
    )
    freeze(Path("docs/silver_repairs.json"), report)
    print(report)


if __name__ == "__main__":
    main()
