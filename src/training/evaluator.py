"""Dev metrics independent of model, storage and retrieval backend.

Ranks are chunk positions; relevance is exact version membership. Reviews assess
the text against the question and reference before arms are revealed.
"""

from collections import Counter
from dataclasses import dataclass
from math import isfinite
import re

import numpy as np

ACTIONS = ("answer", "calculate", "clarify", "abstain", "out_of_scope", "escalate")
ANSWERS = {"answer", "calculate"}
ACTION = re.compile(
    r"^\s*(?:\*\*)?(" + "|".join(ACTIONS) + r")(?:\*\*)?(?:\s*[:.-]\s*|\s+|$)", re.I
)


def parse(text):
    match = ACTION.match(text)
    if match:
        return match[1].lower(), text[match.end() :].strip()
    return "invalid", text.strip()


def _sets(row):
    required = row["required_evidence_sets"]
    if not required:
        return []
    groups = required + row.get("acceptable_alternative_evidence_sets", [])
    if any(
        not isinstance(group, (list, tuple))
        or not group
        or not all(isinstance(v, str) and v for v in group)
        or len(set(group)) != len(group)
        for group in groups
    ):
        raise ValueError("Invalid evidence set")
    return [frozenset(g) for g in groups]


def at_k(row, ranking, k):
    """Best fractional recall for one acceptable set. No pooling across sets."""
    if type(k) is not int or k < 1:
        raise ValueError("Positive rank cutoff required")
    groups = _sets(row)
    if not groups:
        return None
    if not isinstance(ranking, (list, tuple)) or not all(isinstance(v, str) and v for v in ranking):
        raise ValueError("Ordered version IDs required")
    top = ranking[:k]
    recall = max(len(group.intersection(top)) / len(group) for group in groups)
    relevant = frozenset.union(*groups)
    rr = next((1 / rank for rank, v in enumerate(top, 1) if v in relevant), 0.0)
    return dict(evidence_recall=recall, hit=int(rr > 0), all_required=int(recall == 1), rr=rr)


def _index(rows):
    items = {}
    for r in rows:
        sid = r["sample_id"]
        if not sid or sid in items:
            raise ValueError("Missing or duplicate sample ID")
        items[sid] = r
    return items


def retrieval(rows, rankings, ks=(1, 5, 10)):
    """Macro averages only on questions with required evidence, including empty results."""
    gold = _index(rows)
    included = {sid: r for sid, r in gold.items() if _sets(r)}
    if not included.keys() <= rankings.keys() <= gold.keys():
        raise ValueError("Missing or unexpected ranking")
    result = dict(n=len(included), excluded=len(gold) - len(included))
    for k in ks:
        scores = [at_k(r, rankings[sid], k) for sid, r in included.items()]
        for metric, name in (
            ("hit", "hit"),
            ("rr", "mrr"),
            ("evidence_recall", "evidence_recall"),
            ("all_required", "all_required"),
        ):
            result[f"{name}@{k}"] = sum(x[metric] for x in scores) / len(scores) if scores else None
    return result


def latency(seconds):
    values = list(seconds)
    if not values or any(not isfinite(s) or s < 0 for s in values):
        raise ValueError("Expected non-negative request times")
    p50, p95 = np.percentile(values, [50, 95])
    return dict(p50_s=float(p50), p95_s=float(p95))


@dataclass(frozen=True)
class Outcome:
    sample_id: str
    group: str
    expected: str
    predicted: str
    correct: bool
    delivered: bool
    latency_s: float
    truncated: bool

    @property
    def success(self):
        return self.predicted == self.expected and self.correct and not self.truncated


def assess(rows, predictions, reviews):
    gold = _index(rows)
    preds = _index(predictions)
    grades = _index(reviews)
    if not gold or not gold.keys() == preds.keys() == grades.keys():
        raise ValueError("Evaluation requires exactly one prediction and grade per question")
    result = []
    for sid, row in gold.items():
        p = preds[sid]
        grade = grades[sid]
        action, body = parse(p["text"])
        if (
            not row["scenario_group_id"]
            or row["expected_action"] not in ACTIONS
            or type(grade["correct"]) is not bool
            or type(p["truncated"]) is not bool
            or type(grade["delivered"]) is not bool
        ):
            raise ValueError("Invalid annotation")
        # Count substantive answers even when the declared action is wrong.
        if grade["correct"] and (
            not body or grade["delivered"] != (row["expected_action"] in ANSWERS)
        ):
            raise ValueError("Inconsistent content review")
        result.append(
            Outcome(
                sid,
                row["scenario_group_id"],
                row["expected_action"],
                action,
                grade["correct"],
                grade["delivered"],
                p["latency_s"],
                p["truncated"],
            )
        )
    return result


def rate(a, b):
    return a / b if b else None


def summarize(items):
    n = len(items)
    if not n:
        raise ValueError("Empty evaluation")
    answered = sum(x.delivered for x in items)
    valid = sum(x.delivered and x.correct and not x.truncated for x in items)
    needed = sum(x.expected in ANSWERS for x in items)
    proper = sum(x.expected in ANSWERS and x.delivered for x in items)
    success = sum(x.success for x in items)
    acc = sum(x.expected == x.predicted for x in items)
    false_refusals = sum(x.expected in ANSWERS and x.predicted == "abstain" for x in items)
    scores = {}
    for action in ACTIONS:
        tp = sum(x.expected == x.predicted == action for x in items)
        pred = sum(x.predicted == action for x in items)
        actual = sum(x.expected == action for x in items)
        scores[action] = dict(
            n=actual,
            predicted=pred,
            precision=rate(tp, pred),
            recall=rate(tp, actual),
            successes=sum(x.success and x.expected == action for x in items),
        )
    return dict(
        n=n,
        answered=answered,
        correct_answers=valid,
        successes=success,
        action_matches=acc,
        answer_coverage=answered / n,
        answer_correctness=rate(valid, answered),
        answerable=needed,
        answerable_coverage=rate(proper, needed),
        false_refusals=false_refusals,
        false_refusal_rate=rate(false_refusals, needed),
        answer_risk=rate(answered - valid, answered),
        action_accuracy=acc / n,
        overall_success=success / n,
        invalid=sum(x.predicted == "invalid" for x in items),
        truncated=sum(x.truncated for x in items),
        by_action=scores,
        errors_by_prediction=dict(Counter(x.predicted for x in items if not x.success)),
        **latency(x.latency_s for x in items),
    )


def paired_bootstrap(left, right, *, draws=10000, seed=20261217):
    """Paired percentile CI of right minus left. Resample whole groups with replacement."""
    a = {x.sample_id: x for x in left}
    b = {x.sample_id: x for x in right}
    if (
        not a
        or len(a) != len(left)
        or len(b) != len(right)
        or a.keys() != b.keys()
        or type(draws) is not int
        or draws < 1
    ):
        raise ValueError("Unpaired outcomes or invalid bootstrap size")
    keys = sorted({x.group for x in left})
    if not all(keys):
        raise ValueError("Missing group")
    ix = {g: i for i, g in enumerate(keys)}

    def vector(x):
        return np.asarray(
            [
                1,
                x.success,
                x.expected == x.predicted,
                x.delivered,
                x.delivered and x.correct and not x.truncated,
            ],
            dtype=np.int64,
        )

    table = np.zeros((len(keys), 2, 5), dtype=np.int64)
    for sid, x in a.items():
        y = b[sid]
        if x.group != y.group or x.expected != y.expected:
            raise ValueError("Mismatched pairing metadata")
        table[ix[x.group], 0] += vector(x)
        table[ix[x.group], 1] += vector(y)
    rng = np.random.default_rng(seed)
    weights = rng.multinomial(len(keys), np.full(len(keys), 1 / len(keys)), size=draws)
    sims = (weights @ table.reshape(len(keys), -1)).reshape(draws, 2, 5)
    totals = table.sum(axis=0)
    report = dict(n=len(a), groups=len(keys), draws=draws, seed=seed)
    for name, col, den in (
        ("overall_success", 1, 0),
        ("action_accuracy", 2, 0),
        ("answer_coverage", 3, 0),
        ("answer_correctness", 4, 3),
    ):
        valid = sims[(sims[:, :, den] > 0).all(axis=1)]
        if not len(valid):
            report[name] = dict(delta=None, ci95=None, valid_draws=0)
            continue
        values = valid[:, :, col] / valid[:, :, den]
        delta = totals[:, col] / totals[:, den]
        ci = np.percentile(values[:, 1] - values[:, 0], [2.5, 97.5])
        report[name] = dict(
            delta=float(delta[1] - delta[0]), ci95=ci.tolist(), valid_draws=len(valid)
        )
    return report
