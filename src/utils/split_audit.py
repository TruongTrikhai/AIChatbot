"""D17 offline pair audit. Keep texts, vectors, pair IDs and decisions private."""

import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import unicodedata

import numpy as np

from src.utils.check_baseline import QUESTIONS
from src.utils.check_holdout import EVAL, _read
from src.utils.check_queries import SAMPLES
from src.utils.check_retrieval import QUERIES

WORK = Path("outputs/day17")
INPUT = EVAL / "review_d15/labels_v1.jsonl"
PILOT = EVAL / "pilot_d3/self_reviewed.jsonl"
MODEL = "BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181"


def key(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def public():
    guide = Path("docs/annotation_guideline.md").read_text("utf8")
    example = json.loads(re.search(r'"query_text": (".*?"),\n', guide)[1])
    probes = [example, *QUERIES, *QUESTIONS, *(q for _, q in SAMPLES)]
    for name in ("test_query_router", "test_baseline", "test_vector_store"):
        tree = ast.parse(Path(f"tests/{name}.py").read_text("utf-8-sig"))
        probes.extend(
            sorted(
                {
                    x.value
                    for x in ast.walk(tree)
                    if isinstance(x, ast.Constant)
                    and isinstance(x.value, str)
                    and len(x.value.split()) >= 5
                    and not x.value.isascii()
                }
            )
        )
    unique = {key(s): s for s in probes}
    return [
        dict(sample_id=f"public-{i}", query_text=text) for i, text in enumerate(unique.values())
    ]


def inputs():
    from src.training.eval_data import MANIFEST, PIN, PUBLIC, ROOT

    if (ROOT / MANIFEST).exists() or (PUBLIC / PIN).exists():
        raise RuntimeError("D17 replay closed. Use src.utils.freeze_splits to verify v1")
    return _read(INPUT), _read(PILOT), public()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


FOLDER = EVAL / "review_d17"


def encode(python, extra=False):
    rows, pilot, probes = inputs()
    texts = _read(FOLDER / "drafts.jsonl") if extra else rows + pilot + probes
    prefix = "extra_" if extra else ""
    questions = [r["query_text"] for r in texts]
    WORK.mkdir(exist_ok=True, parents=True)
    start = datetime.now(timezone.utc)
    result = subprocess.run(
        [str(python), "-m", "src.rag.encode_queries"],
        input=json.dumps(questions).encode(),
        stdout=subprocess.PIPE,
        check=True,
        timeout=600,
    )
    end = datetime.now(timezone.utc)
    meta = json.loads(result.stdout)
    vectors = np.asarray(meta.pop("vectors"), dtype=np.float32)
    np.save(WORK / (prefix + "vectors.npy"), vectors, allow_pickle=False)
    meta.update(
        start=start.isoformat(),
        end=end.isoformat(),
        questions=len(questions),
        input_hash=digest(questions),
        model=MODEL,
        sha256=hashlib.sha256(vectors.tobytes()).hexdigest(),
    )
    (WORK / (prefix + "encoder.json")).write_text(json.dumps(meta, indent=2), "utf8")
    return meta


def read_vectors(texts, prefix=""):
    meta = json.loads((WORK / (prefix + "encoder.json")).read_bytes())
    vectors = np.load(WORK / (prefix + "vectors.npy"), allow_pickle=False)
    if (
        meta["model"] != MODEL
        or meta["input_hash"] != digest([r["query_text"] for r in texts])
        or meta["sha256"] != hashlib.sha256(vectors.tobytes()).hexdigest()
        or vectors.shape != (len(texts), 1024)
        or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    ):
        raise ValueError("Invalid cache or input drift. Re-encode before review.")
    return vectors


def grams(text):
    value = " ".join(
        re.findall(
            r"[^\W\d_]+|#", re.sub(r"\d+", "#", unicodedata.normalize("NFKC", text).casefold())
        )
    )
    return {value[i : i + 4] for i in range(len(value) - 3)} or {value}


def inspect_pairs(rows, external, vectors):
    """Screen all within-suite and suite-to-control pairs, including held-out sources."""
    all_rows = rows + external
    n = len(rows)
    texts = [r["query_text"] for r in all_rows]
    normalized = [key(t) for t in texts]
    if not all(normalized):
        raise ValueError("Empty normalized question")
    features = [grams(t) for t in texts]
    scores = vectors.astype(np.float64) @ vectors.astype(np.float64).T
    flags = []
    for i in range(n):
        for j in range(i + 1, len(all_rows)):
            a, b = features[i], features[j]
            dice = 2 * len(a & b) / (len(a) + len(b))
            sim = float(scores[i, j])
            exact = normalized[i] == normalized[j]
            reasons = []
            if exact:
                reasons.append("exact")
            if sim >= (0.78 if j < n else 0.75):
                reasons.append("cosine")
            if dice >= 0.45:
                reasons.append("masked_chars")
            if reasons:
                flags.append(
                    dict(i=i, j=j, signals=reasons, cosine=round(sim, 6), dice=round(dice, 6))
                )
    return scores, flags


def screen():
    original, pilot, probes = inputs()
    external = pilot + probes
    drafts = _read(FOLDER / "drafts.jsonl")
    changes = json.loads((FOLDER / "replacements.json").read_bytes())
    ids = {row["sample_id"]: i for i, row in enumerate(drafts)}
    if (
        len(ids) != len(drafts)
        or set(ids).intersection(r["sample_id"] for r in original + external)
        or set(ids) != {x["new"] for x in changes.values()}
        or len(changes) != len(ids)
    ):
        raise ValueError("Replacements must be one-to-one")
    vectors = read_vectors(original + external)
    fresh = read_vectors(drafts, "extra_")
    final = original.copy()
    updated = vectors.copy()
    for i, row in enumerate(original):
        if change := changes.get(row["sample_id"]):
            j = ids[change["new"]]
            final[i], updated[i] = drafts[j], fresh[j]
    if len({x["sample_id"] for x in final}) != len(original) or not set(ids).issubset(
        x["sample_id"] for x in final
    ):
        raise ValueError("Unknown source or reused sample ID")
    _, old_flags = inspect_pairs(original, external, vectors)
    scores, flags = inspect_pairs(final, external, updated)
    return final, scores, flags, old_flags


def write_queue():
    """No auto-acceptance. The reviewer must add decisions separately."""
    old, pilot, probes = inputs()
    rows, _, flags, initial = screen()
    queue = {}
    for items, candidates in ((old, initial), (rows, flags)):
        sources = items + pilot + probes
        for item in candidates:
            ids = tuple(sources[item[k]]["sample_id"] for k in ("i", "j"))
            queue[ids] = dict(
                ids=ids, signals=item["signals"], cosine=item["cosine"], dice=item["dice"]
            )
    (WORK / "queue.json").write_text(json.dumps(list(queue.values()), indent=2), "utf8")
    return len(queue)


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--encode", type=Path, help="Python executable with the offline D12 CUDA stack"
    )
    args = cli.parse_args()
    if args.encode:
        for extra in (False, True):
            encode(args.encode, extra)
    print(json.dumps(dict(review_queue=write_queue())))
