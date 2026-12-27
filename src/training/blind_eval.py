"""Days 42 to 44: freeze the final system, run the release sets once, and score them.

`freeze` fixes the code, data, models and criteria. `run` opens the Blind and Release sets, and
only if nothing changed since. The first opening is recorded in `configs/release_run.json`;
later calls may finish or repeat the same frozen run from stored results, never a changed one.
"""

import argparse
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import yaml

from src.ingestion.publish_corpus import DIGEST
from src.rag.baseline import Baseline
from src.rag.vector_store import VectorStore
from src.training import colab_run, pipeline_eval, pipeline_score as ps
from src.training.dev_generate import HASHES
from src.training.eval_data import PUBLIC, RELEASE, ROOT as DATA, SIZES, _manifest, _verified_bytes, checked_manifest

ROOT = Path("outputs/day43")
CRITERIA = Path("configs/release_criteria.yaml")
MANIFEST, RUN = Path("configs/release_manifest.json"), Path("configs/release_run.json")
CODE = ("src/rag/*.py", "src/ingestion/*.py", "src/utils/replay.py", "src/training/evaluator.py",
        "src/training/pipeline_*.py", "src/training/blind_eval.py", "src/training/colab_worker.py", "api/*.py", "app/*.py")
CONFIG = ("configs/settings.py", "configs/legal_manifest.yaml", "configs/accent_samples.txt", str(CRITERIA.as_posix()))
ARMS = ("baseline", "final")


def _digest(path):
    """Line endings differ between checkouts, so they do not count."""
    return sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def snapshot():
    files = sorted({p.as_posix() for pattern in (*CODE, *CONFIG) for p in Path().glob(pattern)})
    return dict(
        schema=1,
        systems=dict(
            baseline="Rule router, E6-best search, Qwen2.5-7B picks one passage, which is quoted (Day 30).",
            final="Marks restored, model router, calculator, E6-best search, Qwen3-14B writes from whole clauses, "
                  "notes on open cases, second reading on, quoted passage when no usable answer comes back.",
        ),
        files={p: _digest(p) for p in files},
        corpus_sha256=DIGEST,
        evaluation={k: v["sha256"] for k, v in checked_manifest()["splits"].items()},
        models=dict(
            local=dict(name="Qwen2.5-7B-Instruct Q4_K_M", sha256=list(HASHES)),
            writer=colab_run.LARGER["qwen3-14b"],
        ),
    )


def freeze():
    criteria = yaml.safe_load(CRITERIA.read_text("utf8"))
    if criteria["frozen_before_blind_test"] is not True or not criteria["frozen_at"]:
        raise ValueError("Finish the release criteria first")
    if RUN.exists():
        raise ValueError("The release sets were already opened")
    record = snapshot() | dict(frozen_at=datetime.now(timezone.utc).isoformat())
    MANIFEST.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", "utf8", newline="\n")


def verified():
    record = json.loads(MANIFEST.read_text("utf8"))
    now = snapshot()
    changed = [k for k in now if k != "files" and now[k] != record[k]]
    changed += [p for p in now["files"].keys() | record["files"].keys() if now["files"].get(p) != record["files"].get(p)]
    if changed:
        raise ValueError("Changed after the freeze: " + ", ".join(sorted(changed)))
    return _digest(MANIFEST)


def load():
    """The release sets. Every call leaves a trace of the first opening."""
    frozen = verified()
    if RUN.exists():
        if json.loads(RUN.read_text("utf8"))["manifest_sha256"] != frozen:
            raise ValueError("The release sets were opened by another version")
    else:
        opened = dict(manifest_sha256=frozen, opened_at=datetime.now(timezone.utc).isoformat())
        RUN.write_text(json.dumps(opened, indent=1) + "\n", "utf8", newline="\n")
    manifest, rows = _manifest(DATA, PUBLIC), {}
    for name in RELEASE:
        lines = _verified_bytes(DATA, manifest, name).split(b"\n")[:-1]
        rows[name] = [json.loads(line) for line in lines]
        if len(rows[name]) != SIZES[name]:
            raise ValueError("Unexpected release labels")
    return rows


def systems(store, expander, models):
    base = [store, expander, models.generate]
    return dict(baseline=Baseline(*base), final=Baseline(*base, read=models.read, write=models.write))


def run(gpu):
    items = [
        (name, r["sample_id"], r["query_text"], date.fromisoformat(r["query_date"]), ARMS)
        for name, rows in load().items() for r in rows
    ]
    return pipeline_eval.execute(items, ROOT, gpu, build=systems)


def replies(name, rows, saved, arms=ARMS):
    return {arm: {r["sample_id"]: saved[f"{name}/{r['sample_id']}/{arm}"] for r in rows} for arm in arms}


def packets(sets, saved, root, arms=ARMS):
    with VectorStore() as store:
        texts = ps.version_texts(store.chunks)
    for name, rows in sets.items():
        packet, key = ps.items(rows, replies(name, rows, saved, arms), texts, 20261227)
        print(name, len(packet), "items in", ps.write_packets(packet, key, root / "grading" / name), "parts")


def report(sets, saved, root, graders, arms=ARMS):
    """Scores of each grader, whose replies are in grading/<set>/<grader>.json."""
    result = {}
    with VectorStore() as store:
        for name, rows in sets.items():
            folder = root / "grading" / name
            key = json.loads((folder / "key.json").read_text("utf8"))
            for grader in graders:
                graded = ps.marks(json.loads((folder / f"{grader}.json").read_text("utf8"))["grades"], key)
                result.setdefault(name, {})[grader] = ps.score(rows, replies(name, rows, saved, arms), graded, store.chunks)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("freeze", "verify", "run", "packets", "report"))
    cli.add_argument("--gpu", choices=("T4", "L4", "G4", "A100"))
    cli.add_argument("--graders", nargs="+", default=["claude", "codex"])
    args = cli.parse_args()
    if args.step == "freeze":
        freeze()
    if args.step in ("freeze", "verify"):
        print("Frozen as", verified())
    if args.step == "run":
        run(args.gpu)
    if args.step in ("packets", "report"):
        saved = json.loads((ROOT / "responses.json").read_text("utf8"))
        if args.step == "packets":
            packets(load(), saved, ROOT)
        else:
            text = json.dumps(report(load(), saved, ROOT, args.graders), ensure_ascii=False, indent=1)
            Path("docs/blind_d43.json").write_text(text + "\n", "utf8", newline="\n")
