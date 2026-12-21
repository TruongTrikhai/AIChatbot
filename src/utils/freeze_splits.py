"""D18 one-time publication. Only aggregate metadata and file checksums go to Git."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory

from filelock import FileLock

from configs.settings import settings
from src.training.eval_data import (
    MANIFEST,
    PIN,
    PUBLIC,
    RELEASE,
    ROOT,
    SIZES,
    VERSION,
    canonical,
    digest,
    pin,
    relative,
    verify_snapshot,
)

MODELS = {
    "codex_ai",
    "gemini-4-neon-medium",
    "claude-sonnet-5-5-medium",
    "qwen2.5-7b-instruct-q4_k_m-local",
    "qwen2.5-7b-q4",
}


def provenance(rows):
    """The D18 v1 snapshot contains AI decisions only. Never infer human approval."""
    models = Counter()
    flagged = repeated = note_only = 0
    for row in rows:
        if (
            row["annotator"] != "codex_ai"
            or row["reviewer"] != "codex_ai"
            or row["review_status"] != "ai_reviewed"
            or row["human_approved"] is not False
            or row["pilot_only"] is not False
            or not row["query_text"].strip()
            or not row["reference_answer"].strip()
        ):
            raise ValueError("Incomplete or unexpected v1 provenance")
        log = row["review_log"]
        initial, checks = log["initial"], log["rechecks"]
        if (
            not re.fullmatch("[0-9a-f]{64}", log["original_sha256"])
            or len(initial) < 2
            or not initial.keys() <= MODELS
            or any(v["model"] not in initial for v in checks)
        ):
            raise ValueError("Invalid review history")
        for item in [*initial.values(), *checks]:
            if item["status"] not in ("OK", "CHECK") or not item["reason"].strip():
                raise ValueError("Missing review decision")
        if checks and checks[-1]["status"] != "OK":
            raise ValueError("Unresolved recheck")
        if any(item["status"] == "CHECK" for item in initial.values()):
            if not (row["disagreement_notes"] or "").strip() or (
                not checks and not any(item["status"] == "OK" for item in initial.values())
            ):
                raise ValueError("Unresolved disagreement")
            flagged += 1
            note_only += int(not checks)
        models.update(initial.keys())
        repeated += int(bool(checks))
    return dict(
        annotator="codex_ai",
        reviewer="codex_ai",
        review_status="ai_reviewed",
        human_approved=0,
        initial_review_counts=dict(models),
        initially_flagged=flagged,
        with_recheck=repeated,
        flagged_with_disposition_without_inline_recheck=note_only,
    )


def require_empty_training(path):
    if any(item.is_file() and item.name != ".gitkeep" for item in path.rglob("*")):
        raise ValueError("Training artifacts exist before initial freeze")


def preflight():
    # Replay once, before sealing. Routine verification does not import the D17 pipeline.
    from src.utils import check_balance, split_eval
    from src.utils.check_holdout import CONFIG, EVAL, _read

    require_empty_training(settings.paths.data_train)
    check_balance.audit()
    temporal = _read(EVAL / "review_d15/block_10_recheck.jsonl")
    if any(item["decision"] != "retain" or item["reviewer"] != "codex_ai" for item in temporal):
        raise ValueError("Unresolved temporal review")
    rows, report, _ = split_eval.prepare()
    if (
        report["split_sizes"] != SIZES
        or report["exact_after"]
        or report["human_approved"]
        or report["seed"] != split_eval.SEED
        or report["scenarios"] != 252
        or report["families"] != 290
    ):
        raise ValueError("D17 allocation changed")
    audit = (split_eval.DEST / "audit.json").read_bytes()
    if json.loads(audit) != report:
        raise ValueError("Stale D17 audit")
    contents = {}
    entries = {}
    for name, size in SIZES.items():
        members = [r for r in rows if r["split"] == name]
        raw = (split_eval.DEST / f"{name}.jsonl").read_bytes()
        expected = b"".join(
            (json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n").encode() for r in members
        )
        if raw != expected or len(members) != size:
            raise ValueError(f"File differs from D17 replay: {name}")
        contents[name] = raw
        entries[name] = dict(
            file=relative(name).as_posix(),
            purpose="final_only" if name in RELEASE else "development",
            sha256=digest(raw),
            bytes=len(raw),
            rows=size,
            scenario_groups=report["groups_per_split"][name],
            review=provenance(members),
        )
    cfg = json.loads(CONFIG.read_bytes())
    manifest = dict(
        schema_version=1,
        dataset_version=VERSION,
        frozen_at=datetime.now(timezone.utc).isoformat(),
        seed=report["seed"],
        splits=entries,
        source=dict(
            corpus_sha256=cfg["corpus_sha256"],
            holdout_config_sha256=digest(canonical(cfg)),
            allocation_audit_sha256=digest(audit),
            temporal_review_sha256=digest(
                (EVAL / "review_d15/block_10_recheck.jsonl").read_bytes()
            ),
        ),
        groups=dict(
            scenarios=report["scenarios"],
            families=report["families"],
            blind_only=report["blind_only"],
        ),
        review=dict(
            **provenance(rows),
            total=len(rows),
            temporal_followups=len(temporal),
            temporal_followup_flags_retained=sum(
                s["recheck"]["status"] == "CHECK" for s in temporal
            ),
        ),
        restrictions=[
            "AI labels lack independent human review",
            "Similarity screening cannot rule out semantic overlap",
            "Development splits only for tuning. No evaluation labels for training or mining",
            "Release splits reserved for the single final evaluation after system freeze",
        ],
    )
    return contents, manifest


def _exclusive(path, raw, *, readonly=False):
    with path.open("xb") as stream:
        stream.write(raw)
    if readonly:
        path.chmod(stat.S_IREAD)


def publish(contents, manifest, root, public):
    """Validate a staged snapshot before exposing it. Never overwrite an existing version."""
    if any(p.exists() for p in (root, public / MANIFEST, public / PIN)):
        raise FileExistsError("Snapshot or pin already exists")
    raw = canonical(manifest)
    with TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp)
        suite = stage / "suite"
        for name in SIZES:
            path = suite / relative(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            _exclusive(path, contents[name], readonly=True)
        _exclusive(suite / MANIFEST, raw, readonly=True)
        _exclusive(stage / MANIFEST, raw)
        _exclusive(stage / PIN, pin(raw))
        verify_snapshot(suite, stage)
        suite.rename(root)
    _exclusive(public / MANIFEST, raw)
    _exclusive(public / PIN, pin(raw))
    return verify_snapshot(root, public)


def freeze():
    with FileLock(str(ROOT.parent / ".freeze.lock"), timeout=0):
        if any(path.exists() for path in (ROOT, PUBLIC / MANIFEST, PUBLIC / PIN)):
            raise FileExistsError("Already frozen. Run without --freeze to verify")
        contents, manifest = preflight()
        return publish(contents, manifest, ROOT, PUBLIC)


def verify_inputs():
    """Pre-training check. Validate corpus and holdout policy without opening release labels."""
    from src.ingestion.corpus import CORPUS
    from src.utils.check_holdout import CONFIG

    manifest = verify_snapshot()
    source = manifest["source"]
    if (
        digest(canonical(json.loads(CONFIG.read_bytes()))) != source["holdout_config_sha256"]
        or digest(CORPUS.read_bytes()) != source["corpus_sha256"]
    ):
        raise ValueError("Training inputs differ from D18")
    return manifest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--before-training", action="store_true")
    args = cli.parse_args()
    if args.freeze:
        result = freeze()
    elif args.before_training:
        result = verify_inputs()
    else:
        result = verify_snapshot()
    print(
        json.dumps(
            dict(
                version=result["dataset_version"],
                seed=result["seed"],
                manifest_sha256=digest(canonical(result)),
                verified={k: v["rows"] for k, v in result["splits"].items()},
            ),
            indent=2,
        )
    )
