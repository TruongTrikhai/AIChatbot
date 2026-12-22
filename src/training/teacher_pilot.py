"""D26 paired teacher pilot. Only synthetic questions and public extracts leave the host."""

import csv
from datetime import date
import hashlib
import json
from pathlib import Path
import random

from src.ingestion.corpus import CORPUS, checked
from src.ingestion.manifest import load_legal_manifest
from src.utils.check_holdout import CONFIG, training_pool

ROOT = Path("outputs/day26")
SPEC = Path("configs/teacher_pilot.json")
SCENARIOS = Path("configs/teacher_pilot.tsv")
DOCS = {"L": "45-2019-QH14", "S": "41-2024-QH15", "U": "74-2025-QH15"}


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def freeze(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if read(path) != obj:
            raise ValueError(f"Changed artifact, use a new pilot directory: {path}")
        return
    with path.open("x", encoding="utf8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def extract_sources(config, keys):
    exclusions = read(CONFIG)
    raw = checked(CORPUS, exclusions["corpus_sha256"])
    when = date.fromisoformat(config["as_of"])
    manifest = load_legal_manifest()
    docs = {d.doc_number: d for d in manifest.get_effective_documents(when)}
    ids = {DOCS[key[0]] + "_D" + key[1:].replace("_", "_K"): key for key in keys}
    found = {}
    for row in training_pool(
        [json.loads(s) for s in raw.splitlines()], exclusions["heldout_provisions"]
    ):
        key = ids.get(row["provision_id"])
        if not key or not row["valid_from"] <= config["as_of"] < (row["valid_to"] or "9999"):
            continue
        doc = docs.get(row["doc_number"])
        text = row["verbatim_text"]
        if (
            key in found
            or row["transitional_rules"]
            or not doc
            or doc.is_stale(when, manifest.stale_after_days)
            or doc.official_source_url != row["source_url"]
            or doc.last_verified_at.isoformat() != row["last_verified_at"]
            or hashlib.sha256(text.encode()).hexdigest() != row["content_hash"]
        ):
            raise ValueError(f"Ambiguous or invalid source {key}")
        found[key] = {
            k: row[k]
            for k in (
                "version_id",
                "chunk_id",
                "source_url",
                "content_hash",
                "last_verified_at",
                "valid_from",
                "valid_to",
                "verbatim_text",
            )
        }
    if set(found) != keys:
        raise ValueError(f"Missing or held-out source: {keys - set(found)}")
    return found


def prepare():
    spec = read(SPEC)
    with SCENARIOS.open(encoding="utf8") as f:
        groups = list(csv.DictReader(f, delimiter="\t"))
    keys = {g[k] for g in groups for k in ("first", "second")}
    if len(keys) != 40 or len(groups) != 20:
        raise ValueError("Expected 20 disjoint pairs")
    sources = extract_sources(spec, keys)
    rng = random.Random(spec["seed"])
    cases = []
    for number, group in enumerate(groups, 1):
        first, second = group["first"], group["second"]
        for field, action, required in [
            ("question_first", "answer", [first]),
            ("question_second", "answer", [second]),
            ("question_both", "answer", [first, second]),
            ("missing_fact", "clarify", []),
            ("missing_source", "abstain", []),
        ]:
            aliases = [first, second]
            rng.shuffle(aliases)
            question = group[field].strip()
            if not question:
                raise ValueError("Empty question")
            text = f"Ngày {spec['as_of']}\n"
            for label, key in zip("AB", aliases, strict=True):
                text += label + ". " + " ".join(sources[key]["verbatim_text"].split()) + "\n"
            text += "Câu hỏi: " + question
            cases.append(
                dict(
                    id=digest(question)[:16],
                    scenario_group_id=f"P26-{number:02d}",
                    question=question,
                    sources=aliases,
                    expected=action,
                    required="".join(label for label, key in zip("AB", aliases) if key in required),
                    prompt=text,
                )
            )
    rng.shuffle(cases)
    if len({x["id"] for x in cases}) != 100:
        raise ValueError("Duplicate scenario")
    return dict(spec=spec, sources=sources, cases=cases)


def export():
    pilot = prepare()
    spec = pilot["spec"]
    requests = [dict(id=c["id"], prompt=c["prompt"]) for c in pilot["cases"]]
    public = {k: spec[k] for k in ("version", "seed", "teachers", "generation_config", "system")}
    public.update(requests=requests, pilot_sha256=digest(pilot))
    freeze(ROOT / "locked.json", pilot)
    kernel = ROOT / "kernel"
    freeze(
        kernel / "kernel-metadata.json",
        dict(
            id="poleyboo/vn-labor-teacher-d26",
            title="VN Labor Teacher D26",
            code_file="pilot.py",
            language="python",
            kernel_type="script",
            is_private=True,
            enable_gpu=True,
            enable_internet=True,
            dataset_sources=[],
        ),
    )
    script = Path(__file__).with_name("teacher_worker.py").read_text(encoding="utf8")
    # D26 embeds its own requests. Exclude the standalone file-based entry point.
    script = script.split('if __name__ == "__main__"', 1)[0]
    (kernel / "pilot.py").write_text(
        script + "\nmain(" + repr(dict(public, platform="kaggle_free")) + ")\n", encoding="utf8"
    )
    colab = script + "\nmain(" + repr(dict(public, platform="colab")) + ")\n"
    compile(colab, "colab.py", "exec")
    (ROOT / "colab.py").write_text(colab, encoding="utf8")
    print(len(requests), digest(pilot))


if __name__ == "__main__":
    export()
