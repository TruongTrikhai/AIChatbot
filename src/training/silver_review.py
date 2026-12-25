"""Replay Codex decisions for the five v2.2 queues, without rewriting draft splits."""

from collections import Counter, defaultdict
import json
from pathlib import Path

from src.training.sft_pilot_d31 import check, environment
from src.training.sft_receipts import packet
from src.training.sft_web_review import audit_row
from src.training.teacher_pilot import digest, freeze, read
from src.training.teacher_review import unique_fields

ROOT = Path("outputs/silver/backlog-v1")
REPORT = Path("docs/silver_review.json")
CONFIG = Path("configs/silver_v22.json")
PREFIX = {
    "transfer": "T",
    "validation_all": "V",
    "disagreements": "D",
    "balanced": "B",
    "strata": "L",
}
OUTCOMES = {"accept", "fix", "hold", "reject"}


def decisions():
    labels = {}
    for line in CONFIG.with_suffix(".tsv").read_text(encoding="utf8").splitlines():
        key, decision, reason = line.split("\t")
        check(key not in labels and decision in OUTCOMES and reason.strip(), "Invalid decision")
        labels[key] = (decision, reason)
    return labels


def queue(config):
    rows = {}
    aliases = defaultdict(list)
    for name, prefix in PREFIX.items():
        bundle = packet(name)
        check(
            digest(bundle["rows"]) == bundle["digest"] == config["packets"][name], "Changed packet"
        )
        seen = set()
        for i, row in enumerate(bundle["rows"], 1):
            uid = row["sample_id"]
            check(uid not in seen, "Duplicate within packet")
            seen.add(uid)
            if prefix == "L" and row["kind"] != "partial":
                continue
            check(rows.setdefault(uid, row) == row, "Conflicting revisions")
            aliases[uid].append(prefix + str(i).zfill(3 if prefix == "L" else 2))
    check(len(rows) == 136 and sum(map(len, aliases.values())) == 144, "Backlog changed")
    return rows, aliases


def opinions(config):
    opinions = defaultdict(dict)
    data = {}
    for name, expected in config["opinions"].items():
        value = read(Path("outputs") / (name + ".json"))
        check(digest(value) == expected, "Changed critique")
        data[name] = value
    for name in ("staged/transfer/short/marks", "d335/judge/marks"):
        for uid, mark in data[name].items():
            opinions[uid]["Claude"] = mark
    web = data["d335/web/model_opinion"]["opinions"]
    for alias, uid in data["d335/web/index"]["ids"].items():
        opinions[uid]["Gemini Web (unverified)"] = (
            "ok" if alias in web["ok"] else web["issues"][alias]
        )
    return opinions


def inspect(row, alias, chunks):
    prompt = json.loads(row["messages"][1]["content"], object_pairs_hook=unique_fields)
    versions = []
    dates = []
    for index, (ref, p) in enumerate(zip(row["sources"], prompt["can_cu"], strict=True)):
        chunk = chunks[ref.get("chunk_id", ref["version_id"] + "_c01")]
        text = p["trich_dan"]
        if alias.startswith("T"):
            prefix = "AB"[index] + ". "
            check(text.startswith(prefix), "Changed order")
            text = text[len(prefix) :]
        else:
            check(p["vi_tri"] == chunk["hierarchy_path"], "Wrong location")
        check(
            all(chunk[k] == v for k, v in ref.items())
            and text.split() == chunk["verbatim_text"].split(),
            "Wrong source",
        )
        date = row["applicable_date"]
        dates.append(
            chunk["valid_from"] <= date and (not chunk["valid_to"] or date < chunk["valid_to"])
        )
        versions.append(
            {
                k: chunk[k]
                for k in (
                    "chunk_id",
                    "version_id",
                    "content_hash",
                    "hierarchy_path",
                    "valid_from",
                    "valid_to",
                )
            }
        )
    expected = row["kind"] != "inactive"
    check(all(v == expected for v in dates), "Unexpected validity")
    check(
        not row.get("calculator_inputs") and row.get("expected_action") != "calculate",
        "Calculator replay required",
    )
    check(not row.get("training_allowed") and not row.get("human_approved"), "Wrong input status")
    errors = list(row["failures"])
    if alias.startswith("L"):
        errors.extend(audit_row(row))
    return versions, dates, errors


def build():
    config = read(CONFIG)
    check(
        config["minimum"] == read(Path("configs/teacher_pilot.json"))["minimum"], "Threshold drift"
    )
    rows, aliases = queue(config)
    marks = opinions(config)
    labels = decisions()
    chunks, _, _ = environment()
    records = []
    for uid, row in rows.items():
        key = aliases[uid][0]
        sources, dates, errors = inspect(row, key, chunks)
        if key.startswith("L") and key not in labels:
            check(not errors and key in config["confirmed_locations"], "Missing lookup verdict")
            decision = "accept"
            locations = row["messages"][-1]["content"].split("Bạn cần ")[1].rstrip("?")
            reason = f'Đã đối chiếu “{row["anchors"][0]}” ở hai đoạn khác nhau. Hỏi lại đúng vị trí {locations}.'
        else:
            decision, reason = labels.pop(key)
        check(decision != "accept" or not (errors or row["duplicate_flags"]), "Unresolved check")
        second = config["second_pass"].get(key)
        check(bool(marks[uid]) or (row.get("author") == "Codex" and second), "Missing critique")
        role = (
            "teacher_evaluation"
            if key.startswith("T")
            else "lookup_control"
            if key.startswith("L")
            else "pilot"
        )
        records.append(
            dict(
                sample_id=uid,
                aliases=aliases[uid],
                role=role,
                split=row.get("split"),
                author=row.get("author", "Gemini"),
                reviewer="Codex",
                rereview=True,
                self_review=row.get("author") == "Codex",
                reviewed_at=config["reviewed_at"],
                second_pass=dict(note=second, reviewer="Codex", at=config["second_pass_at"])
                if second
                else None,
                critiques=marks[uid],
                decision=decision,
                reason=reason,
                content_sha256=digest(row["messages"]),
                context_sha256=digest(row),
                sources=sources,
                cited=row.get("cited_version_ids", row["messages"][-1]["content"].split("\n")[0]),
                checks=dict(
                    active=dates,
                    failures=errors,
                    validation=row.get("validation_scores"),
                    duplicate_flags=row["duplicate_flags"],
                ),
                review_status="ai_reviewed" if decision == "accept" else decision,
                human_approved=False,
                training_allowed=False,
            )
        )
    check(not labels, "Unused decisions")
    return rows, dict(schema=config["version"], config_sha256=digest(config), records=records)


def validate(ledger, rows, trusted_hash):
    seen = set()
    for mark in ledger["records"]:
        uid = mark["sample_id"]
        check(uid in rows and uid not in seen, "Duplicate or unknown sample")
        seen.add(uid)
        check(
            mark["context_sha256"] == digest(rows[uid])
            and mark["content_sha256"] == digest(rows[uid]["messages"]),
            "Stale decision",
        )
        check(
            mark["decision"] in OUTCOMES
            and mark["reason"].strip()
            and mark["reviewer"] == "Codex"
            and mark["human_approved"] is False
            and mark["training_allowed"] is False
            and mark["review_status"]
            == ("ai_reviewed" if mark["decision"] == "accept" else mark["decision"]),
            "Invalid Silver decision",
        )
    check(seen == rows.keys() and digest(ledger) == trusted_hash, "Incomplete or altered ledger")


def silver(role, split):
    """Return only the specified diagnostic slice. Never export an SFT authorization."""
    rows, _ = queue(read(CONFIG))
    ledger = json.loads(
        (ROOT / "ledger.json").read_text(encoding="utf8"), object_pairs_hook=unique_fields
    )
    validate(ledger, rows, read(REPORT)["ledger_sha256"])
    return [
        dict(
            sample=rows[m["sample_id"]],
            review=m,
            review_status="ai_reviewed",
            human_approved=False,
            training_allowed=False,
        )
        for m in ledger["records"]
        if m["decision"] == "accept" and (m["role"], m["split"]) == (role, split)
    ]


def main():
    rows, ledger = build()
    token = digest(ledger)
    validate(ledger, rows, token)
    items = ledger["records"]
    report = dict(
        ledger_sha256=token,
        unique=len(items),
        appearances=sum(len(m["aliases"]) for m in items),
        decisions=dict(Counter(m["decision"] for m in items)),
        by_role={
            role: dict(Counter(m["decision"] for m in items if m["role"] == role))
            for role in sorted({m["role"] for m in items})
        },
        self_review=sum(m["self_review"] for m in items),
        other_model=sum(bool(m["critiques"]) for m in items),
        second_pass_only=sum(bool(m["second_pass"]) for m in items),
        human_approved=0,
        training_allowed=False,
    )
    freeze(ROOT / "ledger.json", ledger)
    freeze(ROOT / "excluded.json", [m for m in items if m["decision"] != "accept"])
    freeze(REPORT, report)
    print(report)


if __name__ == "__main__":
    main()
