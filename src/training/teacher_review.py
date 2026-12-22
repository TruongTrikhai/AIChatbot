"""Lock pilot results before independent review, then compare teachers by scenario group."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
import math
import random
import re
from statistics import mean

from src.training.teacher_pilot import ROOT, digest, freeze, prepare, read
from src.training.teacher_worker import REVISIONS
from src.utils.compute_logger import ComputeRunRecord, append_run, load_runs


def unique_fields(items):
    if len(dict(items)) != len(items):
        raise ValueError("Duplicate JSON field")
    return dict(items)


def parse(row):
    if row["truncated"]:
        return None
    try:
        obj = json.loads(row["raw"], object_pairs_hook=unique_fields)
    except ValueError:
        return None
    if (
        not isinstance(obj, dict)
        or set(obj) != {"action", "sources", "text"}
        or not all(isinstance(v, str) for v in obj.values())
        or not obj["text"].strip()
        or obj["action"] not in {"answer", "clarify", "abstain"}
    ):
        return None
    return obj


def format_issue(row):
    """Explain strict failures without repairing or silently discarding an answer."""
    if row["truncated"]:
        return "truncated"
    if parse(row) is not None:
        return "valid"
    if row["raw"].lstrip().startswith("```"):
        return "markdown_fence"
    try:
        obj = json.loads(row["raw"], object_pairs_hook=unique_fields)
    except ValueError:
        return "not_json"
    if isinstance(obj, dict) and isinstance(obj.get("text"), str) and not obj["text"].strip():
        return "empty_text"
    return "invalid_schema"


def validate(pilot, record, name):
    cfg = pilot["spec"]
    if (
        record["model"] != name
        or record["teacher_model_revision"] != REVISIONS[name]
        or record["pilot_sha256"] != digest(pilot)
        or not re.fullmatch("[a-f0-9]{40}", record["teacher_model_revision"])
        or record["generation_config"] != cfg["generation_config"]
        or record["seed"] != cfg["seed"]
        or not math.isfinite(record["seconds"])
        or record["seconds"] <= 0
        or record["platform"] not in {"local_gpu", "kaggle_free", "colab"}
    ):
        raise ValueError("Unexpected teacher or protocol")
    for case, row in zip(pilot["cases"], record["outputs"], strict=True):
        if (
            set(row) != {"id", "raw", "truncated", "prompt_tokens", "output_tokens"}
            or case["id"] != row["id"]
            or type(row["truncated"]) is not bool
            or not isinstance(row["raw"], str)
        ):
            raise ValueError("Mismatched teacher output")
        if not all(type(row[k]) is int and row[k] > 0 for k in ("prompt_tokens", "output_tokens")):
            raise ValueError("Invalid token counts")


def load(folder):
    pilot = read(ROOT / "locked.json")
    if pilot != prepare():
        raise ValueError("Protocol or corpus changed")
    records = []
    for i, name in enumerate(pilot["spec"]["teachers"]):
        record = read(folder / f"teacher_{i}.json")
        validate(pilot, record, name)
        records.append(record)
    return pilot, records


def worksheet(pilot, records):
    items = []
    for i, case in enumerate(pilot["cases"]):
        for record in records:
            row = record["outputs"][i]
            answer = parse(row)
            items.append(
                dict(
                    key=digest([record["model"], row]),
                    group=case["scenario_group_id"],
                    question=case["question"],
                    expected=case["expected"],
                    response=answer["text"] if answer else None,
                    action=answer["action"] if answer else None,
                )
            )
    random.Random(pilot["spec"]["seed"]).shuffle(items)
    items.sort(key=lambda x: x["group"])
    return dict(locks=[digest(r) for r in records], items=items)


def export_sheet(pilot, records, sheet):
    freeze(ROOT / "review/worksheet.json", sheet)
    groups = defaultdict(list)
    for i, item in enumerate(sheet["items"]):
        if item["response"] is not None:
            groups[item["group"]].append(
                dict(
                    index=i,
                    question=item["question"],
                    expected=item["expected"],
                    action=item["action"],
                    response=item["response"],
                )
            )
    public = []
    for group, rows in sorted(groups.items()):
        case = next(c for c in pilot["cases"] if c["scenario_group_id"] == group)
        public.append(
            dict(
                excerpts=[
                    " ".join(pilot["sources"][s]["verbatim_text"].split()) for s in case["sources"]
                ],
                rows=rows,
            )
        )
    for i in range(0, len(public), 5):
        freeze(ROOT / f"independent/packet{i//5}.json", public[i : i + 5])
    print(digest(sheet), len(sheet["items"]), sum(map(len, groups.values())))


def validate_reviews(sheet, review):
    expected = {str(i) for i, x in enumerate(sheet["items"]) if x["response"] is not None}
    if (
        not review.get("reviewer")
        or review.get("sheet_sha256") != digest(sheet)
        or set(review["marks"]) != expected
        or any(v not in ("00", "01", "10", "11") for v in review["marks"].values())
    ):
        raise ValueError("Review incomplete or not bound to this run")
    return {item["key"]: review["marks"].get(str(i), "00") for i, item in enumerate(sheet["items"])}


def evaluate(case, row, mark):
    obj = parse(row)
    valid = obj is not None
    action = obj["action"] if valid else "invalid"
    refs = obj["sources"] if valid else ""
    matches = action == case["expected"]
    relevant = case["expected"] == "answer"
    cites = refs in {"A", "B", "AB", "BA"}
    evidence = matches and cites and set(refs) == set(case["required"])
    meaning = matches and mark[0] == "1"
    natural = valid and mark[1] == "1" and len(obj["text"].split()) <= 65
    good = meaning and natural and (evidence if relevant else refs == "")
    return dict(
        format=valid,
        action=matches,
        factual=meaning if relevant else None,
        citation=cites if action == "answer" else None,
        evidence=evidence if relevant else None,
        clarify=meaning and refs == "" if case["expected"] == "clarify" else None,
        abstain=meaning and refs == "" if case["expected"] == "abstain" else None,
        natural=natural,
        overall=good,
    )


def resources(record):
    duration = (
        datetime.fromisoformat(record["ended_at"]) - datetime.fromisoformat(record["started_at"])
    ).total_seconds()
    if duration <= 0 or duration + 0.05 < record["seconds"]:
        raise ValueError("Invalid runtime")
    tokens = sum(r["output_tokens"] for r in record["outputs"])
    return dict(
        model_revision=record["model"] + "@" + record["teacher_model_revision"],
        input_tokens=sum(r["prompt_tokens"] for r in record["outputs"]),
        output_tokens=tokens,
        tokens_per_second=round(tokens / record["seconds"], 3),
        gpu_hours=round(duration / 3600, 6),
        peak_vram_mb=record["peak_vram_mb"],
        hardware=record["hardware"],
        started_at=record["started_at"],
        ended_at=record["ended_at"],
    )


def log_usage(record, path):
    values = resources(record)
    rows = load_runs()
    run_id = "d26-" + digest(record)[:16]
    if any(r["run_id"] == run_id for r in rows):
        return
    cu = float(rows[-1]["cu_after"]) if rows else 0
    append_run(
        ComputeRunRecord(
            run_id=run_id,
            day="D26",
            stage=record["platform"],
            **values,
            cu_used=0.0,
            cu_before=cu,
            cu_after=cu,
            artifact_path=path.as_posix(),
            status="pilot_completed",
        )
    )


def paired(left, right, seed):
    groups = defaultdict(list)
    for a, b in zip(left, right, strict=True):
        if a["id"] != b["id"] or a["scenario_group_id"] != b["scenario_group_id"]:
            raise ValueError("Pairing changed")
        groups[a["scenario_group_id"]].append(
            b["validation_scores"]["overall"] - a["validation_scores"]["overall"]
        )
    deltas = [mean(v) for v in groups.values()]
    rng = random.Random(seed)
    samples = sorted(mean(rng.choices(deltas, k=len(deltas))) for _ in range(5000))
    return dict(groups=len(groups), delta=mean(deltas), ci95=[samples[125], samples[4874]])


def summarize(scored, minimum):
    metrics = {}
    for key, threshold in minimum.items():
        values = [
            x["validation_scores"][key] for x in scored if x["validation_scores"][key] is not None
        ]
        rate = mean(values) if values else None
        metrics[key] = dict(
            correct=sum(values), n=len(values), rate=rate, passed=bool(values) and rate >= threshold
        )
    return metrics


def grade(pilot, records, sheet, review):
    if sheet != worksheet(pilot, records):
        raise ValueError("Review does not match outputs")
    marks = validate_reviews(sheet, review)
    spec = pilot["spec"]
    results = {}
    arms = []
    for record in records:
        name = record["model"]
        rows = []
        for case, output in zip(pilot["cases"], record["outputs"], strict=True):
            key = digest([name, output])
            scores = evaluate(case, output, marks[key])
            versions = {k: pilot["sources"][s]["version_id"] for k, s in zip("AB", case["sources"])}
            rows.append(
                dict(
                    **output,
                    scenario_group_id=case["scenario_group_id"],
                    teacher_model=name,
                    teacher_model_revision=record["teacher_model_revision"],
                    generation_config=record["generation_config"],
                    seed=record["seed"],
                    prompt_version=spec["version"],
                    source_version_ids=list(versions.values()),
                    required_evidence_sets=[[versions[k] for k in case["required"]]]
                    if case["required"]
                    else [],
                    source_map=versions,
                    expected=case["expected"],
                    validation_scores=scores,
                    review_status="pending_human",
                    generated_at=record["ended_at"],
                    eligible_for_training=False,
                    review_key=key,
                )
            )
        arms.append(rows)
        metrics = summarize(rows, spec["minimum"])
        results[name] = dict(
            metrics=metrics,
            format_counts=dict(Counter(format_issue(x) for x in rows)),
            by_task={
                task: summarize(subset, {"overall": spec["minimum"]["overall"]})["overall"]
                for task, subset in (
                    (
                        "one_source",
                        [
                            x
                            for x in rows
                            if x["required_evidence_sets"]
                            and len(x["required_evidence_sets"][0]) == 1
                        ],
                    ),
                    (
                        "two_sources",
                        [
                            x
                            for x in rows
                            if x["required_evidence_sets"]
                            and len(x["required_evidence_sets"][0]) == 2
                        ],
                    ),
                    ("clarify", [x for x in rows if x["expected"] == "clarify"]),
                    ("abstain", [x for x in rows if x["expected"] == "abstain"]),
                )
            },
            failed=[k for k, v in metrics.items() if not v["passed"]],
            resources=resources(record),
            runtime=record["runtime"],
            platform=record["platform"],
            output_sha256=digest(record),
            truncated=sum(x["truncated"] for x in rows),
            actions=dict(Counter((parse(x) or {}).get("action", "invalid") for x in rows)),
        )
    report = dict(
        pilot_sha256=digest(pilot),
        sheet_sha256=digest(sheet),
        review_sha256=digest(review),
        reviewer=review["reviewer"],
        thresholds=spec["minimum"],
        results=results,
        second_minus_first=paired(*arms, seed=spec["seed"]),
        teachers=spec["teachers"],
        human_approved=0,
        full_generation=False,
        gate_b_open=False,
        training_started=False,
    )
    return report, arms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("review", "grade"))
    args = parser.parse_args()
    folder = ROOT / "results"
    pilot, records = load(folder)
    sheet = worksheet(pilot, records)
    if args.phase == "review":
        export_sheet(pilot, records, sheet)
        for i, record in enumerate(records):
            # A single Colab session pays for both arms. Record the observed balance once.
            if record["platform"] != "colab":
                log_usage(record, folder / f"teacher_{i}.json")
    else:
        if read(ROOT / "review/worksheet.json") != sheet:
            raise ValueError("Changed results")
        report, arms = grade(pilot, records, sheet, read(ROOT / "review/marks.json"))
        freeze(ROOT / "scored.json", arms)
        freeze(ROOT / "report.json", report)
        print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
