"""Export only synthetic questions and public passages. Keep model opinions separate."""

from pathlib import Path
from collections import Counter
import json
import re

from src.training.sft_receipts import packet
from src.training.teacher_pilot import digest, freeze, read
from src.training import sft_recovery as prev
from src.training.sft_pilot_d31 import check
from src.training.teacher_review import unique_fields

ROOT = Path("outputs/d335/web")
QUEUES = {"P": "priority", "S": "scenarios", "L": "strata"}


def prepare(*, include_locations=False):
    public = {}
    ids = {}
    for prefix, name in QUEUES.items():
        bundle = packet(name)
        check(digest(bundle["rows"]) == bundle["digest"], "Changed review queue")
        for i, r in enumerate(bundle["rows"], 1):
            alias = f"{prefix}{i:03}"
            user = json.loads(r["messages"][1]["content"])
            src = [
                [s["valid_from"], s["valid_to"], " ".join(p["trich_dan"].split())]
                for s, p in zip(r["sources"], user["can_cu"], strict=True)
            ]
            if include_locations:
                for item, p, s in zip(src, user["can_cu"], r["sources"], strict=True):
                    item.append([p.get("van_ban"), p.get("vi_tri"), s["version_id"]])
            public[alias] = [
                r["applicable_date"],
                user["cau_hoi"],
                src,
                r["messages"][-1]["content"],
            ]
            ids[alias] = r["sample_id"]
    check(len(public) == 194, "Unexpected queue size")
    token = digest(public)[:12]
    target = ROOT / "with_locations" if include_locations else ROOT
    freeze(target / "index.json", dict(token=token, ids=ids))
    text = (
        token + "\n" + "\n".join(json.dumps([k, *v], ensure_ascii=False) for k, v in public.items())
    )
    (target / "review194.txt").write_text(text, encoding="utf8")
    return token, ids


def validate(text, token, ids):
    obj = json.loads(
        re.sub(r"\A```(?:json)?\s*|\s*```\Z", "", text.strip()), object_pairs_hook=unique_fields
    )
    check(
        isinstance(obj, dict) and set(obj) == {"token", "ok", "issues"} and obj["token"] == token,
        "Unexpected review schema or file",
    )
    check(isinstance(obj["ok"], list) and isinstance(obj["issues"], dict), "Invalid opinion")
    keys = obj["ok"] + list(obj["issues"])
    check(
        all(isinstance(k, str) for k in keys) and set(keys) == set(ids) and len(keys) == len(ids),
        "Missing or repeated review",
    )
    for row in obj["issues"].values():
        check(
            isinstance(row, list)
            and len(row) == 2
            and row[0] in ("fix", "reject", "uncertain")
            and isinstance(row[1], str)
            and row[1].strip(),
            "Missing reason",
        )
    return dict(
        token=token,
        opinions=obj,
        provider="gemini_web_user_return",
        human_approved=0,
        training_allowed=False,
    )


def audit_row(row):
    user = json.loads(row["messages"][1]["content"])
    src = user["can_cu"]
    texts = [" ".join(p["trich_dan"].split()) for p in src]
    counts = [sum(prev.contains_phrase(a, t) for t in texts) for a in row["anchors"]]
    expected = {"missing": 0, "partial": 2}.get(row["kind"], 1)
    reasons = []
    if counts != [expected] * len(row["anchors"]):
        reasons.append("anchor_boundary")
    if row["kind"] == "partial":
        labels = [prev.location(dict(hierarchy_path=s["vi_tri"])) for s in src]
        check(
            len(set(labels)) == 2
            and all(labels)
            and row["messages"][-1]["content"]
            == f"clarify\nCả hai đoạn đều chứa cụm này. Bạn cần {labels[0]} hay {labels[1]}?",
            "Source locations do not match",
        )
        if len(set(texts)) != 2:
            reasons.append("identical_excerpts")
    return reasons


def audit():
    token, ids = prepare()
    enriched, _ = prepare(include_locations=True)
    text = (ROOT / "returned.txt").read_text(encoding="utf8")
    returned = validate(text, token, ids)
    freeze(ROOT / "model_opinion.json", returned)
    check(token != enriched, "Expected a distinct packet with location fields")
    obj = returned["opinions"]
    aliases = {v: k for k, v in ids.items()}
    holds = {}
    pool = {}
    chunks, _, _ = prev.d.environment()
    positions = 0
    hashes = read(Path("docs/sft_recovery.json"))["jsonl_sha256"]
    for name in ("draft_train", "draft_val", "reserve", "excluded"):
        raw = prev.d.checked(prev.ROOT / "v1" / (name + ".jsonl"), hashes[name])
        for row in map(json.loads, raw.splitlines()):
            uid = row["sample_id"]
            check(uid not in pool, "Duplicate lookup ID")
            pool[uid] = name
            if row["kind"] == "partial":
                passages = json.loads(row["messages"][1]["content"])["can_cu"]
                for s, p in zip(row["sources"], passages, strict=True):
                    source = chunks[s["chunk_id"]]
                    check(
                        source["hierarchy_path"] == p["vi_tri"]
                        and source["doc_number"] == p["van_ban"]
                        and source["version_id"] == s["version_id"]
                        and prev.text(source) == " ".join(p["trich_dan"].split()),
                        "Context differs from locked corpus",
                    )
                    positions += 1
            if reasons := audit_row(row):
                holds[uid] = reasons
    flags = {ids[k] for k in obj["issues"]}
    check(
        len(pool) == 3063 and all(ids[k] in pool for k in ids if k.startswith("L")),
        "Unexpected lookup pool",
    )
    freeze(ROOT / "local_holds.json", holds)
    freeze(ROOT / "position_check.json", dict(checked=positions, enriched_packet=enriched))
    strict = read(prev.ROOT / "v1/strict_ids.json")
    control = read(ROOT.parent / "lookup_control_ids.json")
    check(
        digest(strict) == read(Path("docs/sft_sensitivity.json"))["ids_sha256"]
        and digest(control) == read(Path("docs/sft_readiness.json"))["legacy"]["control_sha256"],
        "Invalid control list",
    )
    safe = [uid for uid in control if uid not in holds and uid not in flags]
    freeze(ROOT / "control_after_review.json", safe)
    report = dict(
        token=token,
        opinion_sha256=digest(returned),
        counts=dict(Counter([v[0] for v in obj["issues"].values()] + ["ok"] * len(obj["ok"]))),
        issues_by_set=dict(Counter(QUEUES[k[0]] for k in obj["issues"])),
        checked=len(pool),
        holds=len(holds),
        categories=dict(Counter(v for vs in holds.values() for v in vs)),
        by_file=dict(Counter(pool[i] for i in holds)),
        strict_held=len(set(strict) & holds.keys()),
        matched_flags=sorted(aliases[i] for i in flags & holds.keys()),
        flagged_partial=sum(
            aliases.get(r["sample_id"]) in obj["issues"] and r["kind"] == "partial"
            for r in packet("strata")["rows"]
        ),
        control_after_review=len(safe),
        training_allowed=False,
        human_approved=0,
    )
    freeze(Path("docs/sft_web_review.json"), report)
    return report


if __name__ == "__main__":
    if (ROOT / "returned.txt").exists():
        print(audit())
    elif (ROOT / "with_locations/returned.txt").exists():
        token, ids = prepare(include_locations=True)
        followup = ROOT / "with_locations"
        result = validate((followup / "returned.txt").read_text(encoding="utf8"), token, ids)
        freeze(followup / "model_opinion.json", result)
    else:
        print(prepare(include_locations=True)[0])
