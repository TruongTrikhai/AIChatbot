"""Freeze a research-only snapshot. No command in this module enables training."""

from collections import Counter
import json
from pathlib import Path

from src.training import silver_match as match, silver_review as review, silver_screen as screen
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze
from src.training.teacher_review import unique_fields

ROOT = Path("outputs/silver/v22")
REPORT = Path("docs/silver_release.json")
SPEC = Path("configs/silver_release.json")
SPLITS = ("train", "val")


def load(path):
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique_fields)


def locked(path, token):
    obj = load(path)
    check(digest(obj) == token, f"Changed snapshot: {path}")
    return obj


def candidates(config):
    summary = locked(match.SCREEN / "report.json", config["screen_sha256"])
    rows = locked(match.SCREEN / "rows.json", summary["rows_sha256"])
    selected = locked(match.SCREEN / "candidates.json", summary["candidates_sha256"])
    check([r for r in rows if not r["failures"]] == selected, "Screen mismatch")
    by_id = {}
    for row in selected:
        if row["role"] == "lookup_control":
            continue
        uid = row["sample_id"]
        check(
            uid not in by_id
            and row["role"] in {"scenario", "case_quote"}
            and row["split"] in SPLITS
            and not row["duplicate_flags"]
            and row["review_status"] == "pending_ai"
            and row["validation_scores"]
            and all(v is True for v in row["validation_scores"].values()),
            "Unsafe candidate",
        )
        by_id[uid] = row
    check(len(by_id) == summary["scenarios"]["passed"], "Missing candidates")
    return summary, by_id


def notes(lines):
    result = {}
    for line in lines:
        index, decision, reason = line.split(" ", 2)
        check(
            index.isdecimal()
            and int(index) not in result
            and decision in ("+", "-")
            and reason.strip(),
            "Invalid review note",
        )
        result[int(index)] = (decision, reason)
    return result


def bind(config, rows):
    positions = {}
    for batch in range(8):
        cases = load(screen.batch.ROOT / str(batch) / "pilot.json")["cases"]
        check(len(cases) <= 100, "Unexpected block")
        for i, c in enumerate(cases):
            positions[c["question"]] = 100 * batch + i
    aliases = {}
    for uid, row in rows.items():
        if row["role"] == "scenario":
            q = json.loads(row["messages"][1]["content"])["cau_hoi"]
            alias = positions[q]
        else:
            alias = 1000 + row["generation_config"]["index"]
        check(alias not in aliases, "Repeated review key")
        aliases[alias] = uid
    check(
        digest({str(k): v for k, v in aliases.items()}) == config["alias_sha256"],
        "Reordered questions",
    )
    notes_by_id = {}
    for offset, name in ((0, "scenarios"), (1000, "selection")):
        lines = Path(f"configs/silver_{name}.tsv").read_text(encoding="utf8").splitlines()
        check(digest(lines) == config[name + "_sha256"], "Changed notes")
        for i, note in notes(lines).items():
            check(i < 1000 and i + offset in aliases, "Unknown note")
            notes_by_id[aliases[i + offset]] = note
    check(notes_by_id.keys() == rows.keys(), "Incomplete review")
    return notes_by_id


def choice(row):
    intro, a, b = row["source_version_ids"]
    check(
        a != b and intro not in (a, b) and row["cited_version_ids"] in ([a], [b]), "Unbound quote"
    )
    return "A" if row["cited_version_ids"] == [a] else "B"


def split_rows(ledger, rows):
    splits = {name: [] for name in SPLITS}
    keys = {name: set() for name in SPLITS}
    for item in ledger["records"]:
        row = rows[item["sample_id"]]
        check(
            item["role"] == row["role"]
            and item["split"] == row["split"]
            and row["split"] in SPLITS
            and row["role"] in {"scenario", "case_quote"}
            and item["decision"] in ("hold", "accept"),
            "Invalid role or decision",
        )
        if item["decision"] == "accept":
            keys[row["split"]].update(screen.sc.source_keys(row))
            splits[row["split"]].append(
                dict(
                    row,
                    review_status="ai_reviewed",
                    disposition="research_only",
                    human_approved=False,
                    training_allowed=False,
                    decision_sha256=digest(item),
                )
            )
    check(not keys["train"] & keys["val"], "Cross-split overlap")
    return splits


def research(split):
    """Load only a pinned slice and verify the decision chain against the originals."""
    check(split in SPLITS, "Unknown split")
    report = load(REPORT)
    _, rows = candidates(locked(SPEC, report["config_sha256"]))
    ledger = load(ROOT / "ledger.json")
    review.validate(ledger, rows, report["ledger_sha256"])
    expected = split_rows(ledger, rows)
    for name in SPLITS:
        data = locked(ROOT / f"{name}.json", report["split_sha256"][name])
        check(digest(data) == digest(expected[name]), "Changed split assignment")
    return expected[split]


def decide(config, rows, marks, chunks):
    entries = []
    initial = bind(config, rows)
    disputes = set()
    check(
        marks.keys() == {uid for uid, row in rows.items() if row["role"] == "case_quote"}
        and digest(marks) == config["blind_choice_sha256"],
        "Incomplete or altered comparison",
    )
    for uid, row in rows.items():
        versions, _, errors = review.inspect(row, "S", chunks)
        check(versions and not errors, "Unsafe source")
        decision, note = initial[uid]
        accept = decision == "+"
        reason = note
        critique = None
        if row["role"] == "case_quote":
            picked, comment = marks[uid]
            target = choice(row)
            critique = dict(model=match.MODEL, choice=picked, expected=target, reason=comment)
            if accept and picked != target:
                alias = str(row["generation_config"]["index"])
                disputes.add(alias)
                reason = config["adjudications"][alias]
                accept = False
            elif accept:
                reason = f"Đối chiếu {row['cited_version_ids'][0]} với tình tiết trong đề: {note}."
        entries.append(
            dict(
                sample_id=uid,
                role=row["role"],
                split=row["split"],
                content_sha256=digest(row["messages"]),
                context_sha256=digest(row),
                reviewer="Codex",
                self_review=False,
                rereview=True,
                author=row["author"],
                model=row["teacher_model_revision"],
                reviewed_at=config["reviewed_at"],
                initial_note=note,
                initial_choice=decision,
                critique=critique,
                versions=versions,
                checks=row["validation_scores"],
                decision="accept" if accept else "hold",
                reason=reason,
                review_status="ai_reviewed" if accept else "hold",
                human_approved=False,
                training_allowed=False,
            )
        )
    check(disputes == config["adjudications"].keys(), "Missing adjudication")
    return dict(config_sha256=digest(config), records=entries)


def main():
    from src.utils import freeze_splits as fs

    spec = load(SPEC)
    check(
        fs.digest(fs.canonical(fs.verify_inputs())) == spec["split_manifest_sha256"],
        "Evaluation drift",
    )
    teacher = locked(screen.batch.confirm.REPORT, spec["teacher_sha256"])
    check(screen.batch.teacher_ready(teacher), "Teacher failed")
    d30 = locked(Path("docs/generator_gate_d30.json"), spec["d30_sha256"])
    summary, rows = candidates(spec)
    chunks, _, _ = screen.d.environment()
    ledger = decide(spec, rows, match.run(), chunks)
    review.validate(ledger, rows, digest(ledger))
    splits = split_rows(ledger, rows)
    accepted = splits["train"] + splits["val"]
    groups = {name: screen.stats(part) for name, part in splits.items()}
    report = dict(
        config_sha256=digest(spec),
        ledger_sha256=digest(ledger),
        split_sha256={k: digest(v) for k, v in splits.items()},
        teacher_passed=True,
        d30={k: v["successes"] for k, v in d30["arms"].items()},
        screen=summary,
        generated=summary["scenarios"]["screened"] + sum(summary["early_rejections"].values()),
        reviewed=len(rows),
        self_review=0,
        blind_choice=len(ledger_choices := [m for m in ledger["records"] if m["critique"]]),
        blind_choice_disagreements=sum(
            m["critique"]["choice"] != m["critique"]["expected"] for m in ledger_choices
        ),
        held=len(rows) - len(accepted),
        accepted=len(accepted),
        by_role={
            role: dict(Counter(m["decision"] for m in ledger["records"] if m["role"] == role))
            for role in ("scenario", "case_quote")
        },
        by_source_document=dict(
            Counter(
                doc
                for r in accepted
                for doc in sorted({v.split("_")[0] for v in r["source_version_ids"]})
            )
        ),
        groups=groups,
        all_accepted=screen.stats(accepted),
        masks=screen.old.mask_check(accepted),
        target=[1500, 3500],
        shortfall=max(0, 1500 - len(accepted)),
        human_approved=0,
        training_allowed=False,
        gate_c="pilot_only",
        day34="skipped",
        cu_ceiling=45,
        target_gpu_measured=False,
    )
    freeze(ROOT / "ledger.json", ledger)
    for name, part in splits.items():
        freeze(ROOT / f"{name}.json", part)
    freeze(REPORT, report)
    for name, part in splits.items():
        check(research(name) == part, "Cannot reproduce saved split")
    print(report["by_role"], report["all_accepted"])


if __name__ == "__main__":
    main()
