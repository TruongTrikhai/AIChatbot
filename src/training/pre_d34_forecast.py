"""Pre-D34 forecast: can the remaining sources reach the 1,500-sample minimum?

Counts and measured rates only. No model runs and nothing here opens training.
"""

import json
import math
from pathlib import Path

from src.training.teacher_pilot import digest, freeze, read

BASE = Path("outputs/silver/pre_d34/v2")
DAY = BASE / "gpu/20261225T155047Z"
MINIMUM = 1500


def wilson(k, n, z=1.96):
    p = k / n
    mid = p + z * z / (2 * n)
    gap = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [(mid - gap) / (1 + z * z / n), (mid + gap) / (1 + z * z / n)]


def supply(total, clauses, per_clause, rates):
    """Projected collection size if every remaining clause is drafted once."""
    drafts = clauses * per_clause
    return {name: round(total + drafts * r) for name, r in rates.items()}


def cost(train, val, tokens, config, probe, cu_hour):
    """Upper-side run estimate from the slower half of the probe, ignoring early stopping."""
    steps = math.ceil(train / (config["micro_batch"] * config["accumulation"])) * config["epochs"]
    speed = min(p["tokens"] / p["step_seconds"] for p in probe)
    learn = train * config["epochs"] * tokens / speed
    # Evaluation is assumed no faster than a training step.
    check = math.ceil(steps / config["eval_every"]) * val * tokens / speed
    setup = 600
    hours = (learn + check + setup) / 3600
    return dict(
        train=train,
        val=val,
        steps=steps,
        hours=round(hours, 2),
        cu=round(hours * cu_hour, 2),
        cu_with_50_percent_margin=round(hours * cu_hour * 1.5, 2),
    )


def main():
    report = read(BASE / "review/preview.json")
    design = read(BASE / "pilot100/design.json")
    unused = read(Path("outputs/silver/pairs/unused.json"))
    # Only drafts that need a statute source are limited by the remaining clauses.
    sourced = sum(map(len, design["plan"].values()))
    used = {k for part in design["plan"].values() for p in part for k in p["ids"]}
    left = [r for r in unused if r["chunk_id"] not in used]
    accepted = report["sourced_accepted"]
    total = sum(report["counts"].values())
    low, high = wilson(accepted, sourced)
    rates = dict(low=low, observed=accepted / sourced, high=high)
    projected = supply(total, len(left), sourced / len(used), rates)
    # Stress case: the denser drafting rate of earlier rounds at the optimistic acceptance rate.
    coverage = read(Path("docs/silver_coverage.json"))
    dense = 1567 / coverage["used_in_designs"]
    projected |= {"stress": supply(total, len(left), dense, dict(x=high))["x"]}
    tokens = report["tokens"]["mean"]
    probe = [read(DAY / f"{n}.json") for n in ("first", "second")]
    config = read(Path("configs/qlora_v1.json"))
    n = report["counts"]
    result = dict(
        status=report["status"],
        preview_sha256=digest(report),
        total=total,
        minimum=MINIMUM,
        shortfall=MINIMUM - total,
        sourced_drafts=sourced,
        sourced_accepted=accepted,
        rates={k: round(v, 3) for k, v in rates.items()},
        clauses_left=len(left),
        clean_pairs_left=0,
        projected=projected,
        reaches_minimum={k: v >= MINIMUM for k, v in projected.items()},
        assumption="Remaining clauses are treated as if as usable as the pilot's clean pairs. "
        "They already failed that filter, so every projection leans high.",
        mean_tokens=round(tokens),
        max_tokens=report["tokens"]["max"],
        cost={
            "current": cost(n["train"], n["val"], tokens, config, probe, 9.59),
            "at_1500": cost(1000, 500, tokens, config, probe, 9.59),
        },
        cu_cap=config["cu_cap"],
        probe_sha256=[digest(p) for p in probe],
        training_allowed=False,
    )
    freeze(BASE / "readiness.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
