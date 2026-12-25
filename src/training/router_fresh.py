"""Pre-D34. Score the query router on questions written after its rules were tuned on Dev.

The question file is hash-locked before the first run. Claude wrote the questions and the
labels without opening the router rules, so this is not an independent human review.
"""

import csv
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path

from src.rag.query_router import QueryRouter

CASES = Path("configs/router_fresh.tsv")
LOCK = "a725e95ac77b8b6ab46e52d5efbeaa682ecfe191e726df42fd507ce4f4107b36"
AS_OF = date(2026, 12, 26)
ACTIONS = ("answer", "calculate", "clarify", "abstain", "out_of_scope", "escalate")


def load(path=CASES, lock=LOCK):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != lock:
        raise ValueError("Locked questions changed")
    rows = list(csv.DictReader(raw.decode("utf8").splitlines(), delimiter="\t"))
    if any(r["action"] not in ACTIONS for r in rows):
        raise ValueError("Unknown action")
    return rows


def wilson(k, n, z=1.959964):
    p, d = k / n, 1 + z * z / n
    mid, half = p + z * z / (2 * n), z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((mid - half) / d, 4), round((mid + half) / d, 4)]


def score(rows, predictions):
    total, matrix = Counter(), defaultdict(Counter)
    for row, got in zip(rows, predictions, strict=True):
        total[row["action"]] += 1
        matrix[row["action"]][got] += 1
    hit = sum(matrix[a][a] for a in total)
    return dict(
        n=len(rows),
        correct=hit,
        ci95=wilson(hit, len(rows)),
        by_action={
            a: dict(n=total[a], correct=matrix[a][a], predicted=dict(matrix[a])) for a in total
        },
    )


def overlaps(rows, others):
    from src.utils.split_audit import grams, key

    known = [(key(t), grams(t)) for t in others]
    found = []
    for i, r in enumerate(rows):
        k, g = key(r["question"]), grams(r["question"])
        if any(k == a or 2 * len(g & b) / (len(g) + len(b)) >= 0.45 for a, b in known):
            found.append(i)
    return found


def main():
    from src.training.eval_data import load_dev
    from src.utils.split_audit import public

    rows, router = load(), QueryRouter()
    plans = [router.route(r["question"], AS_OF) for r in rows]
    near = overlaps(rows, [r["query_text"] for r in [*load_dev(), *public()]])
    keep = [i for i in range(len(rows)) if i not in near]
    result = score(rows, [p.action for p in plans])
    result["near_dev_or_public"] = len(near)
    result["without_near"] = score([rows[i] for i in keep], [plans[i].action for i in keep])
    print(json.dumps(result, ensure_ascii=False, indent=1))
    for r, p in zip(rows, plans, strict=True):
        if r["action"] != p.action:
            print(r["action"], "->", p.action, getattr(p, "reason", ""), "|", r["question"])


if __name__ == "__main__":
    main()
