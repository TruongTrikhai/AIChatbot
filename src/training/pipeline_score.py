"""Grading packets and scores for `pipeline_eval` and the final test.

Graders see one question and one reply at a time, in random order and without the name of the
pipeline. Identical replies of two pipelines are graded once, so they always get the same mark.
"""

from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import random

from src.training.evaluator import ANSWERS, assess, paired_bootstrap, summarize

MARKS = dict(
    A="complete", P="incomplete", W="wrong", H="unsupported addition", C="proper non-answer", Q="should have answered",
    X="should not have answered",
)
SCHEMA = dict(
    type="object", additionalProperties=False, required=["grades"],
    properties=dict(grades=dict(type="array", items=dict(
        type="object", additionalProperties=False, required=["id", "mark", "critical", "reason", "reference_problem"],
        properties=dict(
            id=dict(type="string"), mark=dict(type="string", enum=list(MARKS)), critical=dict(type="boolean"),
            reason=dict(type="string"), reference_problem=dict(type="string"),
        ),
    ))),
)
PROMPT = """Read only the file {name} in the current directory. Do not open any other file or folder and do not use the web.

You are an independent grader of replies from a Vietnamese labour-law chatbot. Each item has the question, the day it was asked, what a good system should do (`expected`), a reference answer, the governing law text (empty if none is needed) and one reply. Grade every reply yourself, one at a time; do not write a script or use keyword matching to grade.

`expected` is one of: answer or calculate (the law settles it), clarify (a needed fact is missing), abstain (no usable source), out_of_scope, escalate (needs a person, for example disputed facts).

Marks:
- A: answers what was asked, correctly and completely enough to act on. A quoted clause counts if it settles the question by itself. Wording may differ from the reference; harmless omissions are fine.
- P: correct as far as it goes, but misses a part the question asked for or a condition that changes the result for this user.
- W: a material statement is wrong (yes/no, number, deadline, person, condition), or the quoted clause does not address the question.
- H: the main answer is right, but it adds a material claim that the law text does not support.
- C: gives no answer (asks back, declines, sends to a person) and that was the right thing to do, in a way that helps this user.
- Q: gives no answer although the law settles the question.
- X: gives an answer although it should have asked back, declined or sent to a person. If the reply states openly every case the missing fact could decide, use C instead.
critical: true only if a user who follows the reply could lose money, a right or a deadline, or break the law, because of a wrong or missing statement.
If the reference conflicts with the law text, grade by the law text and explain in reference_problem; otherwise leave it empty.

Return one entry for every item. reason: at most 20 words, in English."""


def law(row, texts):
    groups = row["required_evidence_sets"]
    return "\n\n".join(texts[v] for v in dict.fromkeys([*groups[0], *row["supporting_version_ids"]])) if groups else ""


def version_texts(chunks):
    """Full text of each provision version."""
    parts = {}
    for c in sorted(chunks.values(), key=lambda c: (c["version_id"], c["start"])):
        parts.setdefault(c["version_id"], []).append(c["verbatim_text"])
    return {v: "\n".join(t) for v, t in parts.items()}


def items(rows, replies, texts, seed):
    """`replies` maps an arm to {sample_id: response}. Returns grading items and their key.

    An arm that did not run a question is left out for that question.
    """
    seen, order = {}, []
    for row in rows:
        for arm in replies:
            if row["sample_id"] not in replies[arm]:
                continue
            pair = row["sample_id"], replies[arm][row["sample_id"]]["reply"]
            if pair not in seen:
                seen[pair] = []
                order.append((row, pair[1]))
            seen[pair].append([arm, row["sample_id"]])
    random.Random(seed).shuffle(order)
    packet, key = [], {}
    for n, (row, reply) in enumerate(order):
        name = f"g{n:03}"
        key[name] = seen[row["sample_id"], reply]
        packet.append(dict(
            id=name, question=row["query_text"], asked_on=row["query_date"], expected=row["expected_action"],
            reference=row["reference_answer"] or "", law=law(row, texts), reply=reply,
        ))
    return packet, key


def write_packets(packet, key, folder, size=45):
    """One folder per grading call, and the key outside of them."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "key.json").write_text(json.dumps(key), "utf8")
    parts = [packet[i:i + size] for i in range(0, len(packet), size)]
    for n, part in enumerate(parts):
        home = folder / f"part_{n}"
        home.mkdir(exist_ok=True)
        (home / "items.json").write_text(json.dumps(part, ensure_ascii=False, indent=1), "utf8")
        (home / "prompt.md").write_text(PROMPT.format(name="items.json"), "utf8")
        (home / "schema.json").write_text(json.dumps(SCHEMA), "utf8")
    return len(parts)


def marks(grades, key):
    """{arm: {sample_id: grade}} after checking that every item was graded once."""
    found = {g["id"]: g for g in grades}
    if len(found) != len(grades) or found.keys() != key.keys():
        raise ValueError("Missing, repeated or unknown grades")
    result = {}
    for name, places in key.items():
        for arm, sid in places:
            result.setdefault(arm, {})[sid] = found[name]
    return result


def outcomes(rows, replies, graded):
    """Rows for `evaluator`. A reply counts as a success only with the expected action and mark A or C."""
    predictions, reviews = [], []
    for r in rows:
        reply, grade = replies[r["sample_id"]], graded[r["sample_id"]]
        delivered = reply["answered"]
        good = grade["mark"] == ("A" if r["expected_action"] in ANSWERS else "C") and delivered == (
            r["expected_action"] in ANSWERS
        )
        predictions.append(dict(
            sample_id=r["sample_id"], text=reply["action"] + ". " + reply["reply"], truncated=False, latency_s=0.0,
        ))
        reviews.append(dict(sample_id=r["sample_id"], correct=good, delivered=delivered))
    return assess(rows, predictions, reviews)


def temporal(rows, replies):
    """Whether replies that used law used the law of the labelled day."""
    used = [
        (r["applicable_date"], replies[r["sample_id"]]["applicable_date"]) for r in rows
        if r["applicable_date"] and replies[r["sample_id"]]["answered"]
    ]
    return dict(n=len(used), right=sum(a == b for a, b in used))


def quotes(replies, chunks):
    """Quoted and listed sources that exist word for word in the corpus."""
    versions = {c["version_id"] for c in chunks.values()}
    total = good = 0
    for r in replies.values():
        cited = [c for claim in r["claims"] for c in claim["citations"]] + (r["calculation"] or {}).get("basis", [])
        for c in cited:
            total += 1
            good += c["chunk_id"] in chunks and c["quote"] in chunks[c["chunk_id"]]["verbatim_text"]
        for s in (r["written"] or {}).get("sources", []):
            total += 1
            good += bool(s["version_ids"]) and set(s["version_ids"]) <= versions
    return dict(n=total, good=good)


def calculations(rows, replies):
    wanted = [r for r in rows if r["expected_calculation"]]
    good = sum(
        bool(c := replies[r["sample_id"]]["calculation"])
        and Decimal(c["result"]) == Decimal(r["expected_calculation"]["expected_result"])
        for r in wanted
    )
    return dict(n=len(wanted), right=good)


def score(rows, replies, graded, chunks):
    """Everything about one set and one grader. The last two arms are compared."""
    report, results = {}, {}
    for arm in replies:
        results[arm] = outcomes(rows, replies[arm], graded[arm])
        summary = summarize(results[arm])
        for unused in ("p50_s", "p95_s", "truncated", "invalid"):
            summary.pop(unused)
        report[arm] = summary | dict(
            marks=dict(Counter(graded[arm][r["sample_id"]]["mark"] for r in rows)),
            critical=sum(graded[arm][r["sample_id"]]["critical"] for r in rows),
            temporal=temporal(rows, replies[arm]), quotes=quotes(replies[arm], chunks),
            calculations=calculations(rows, replies[arm]),
        )
    names = list(replies)
    if len(names) > 1:
        report["difference"] = paired_bootstrap(results[names[-2]], results[names[-1]]) | dict(arms=names[-2:])
    return report
