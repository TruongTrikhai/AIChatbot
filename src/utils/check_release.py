"""Rehearse one legal update at full size: change one clause, switch all five stores, go back.

The changed clause is invented and exists only in a temporary folder. Its old vector is kept,
because re-embedding needs the GPU; a real update must embed changed clauses again.
"""

from contextlib import closing
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile
import time

from qdrant_client import QdrantClient

from src.ingestion.corpus import serialize
from src.ingestion.releases import Reader, Releases, installed
from src.rag import bm25

CLAUSE = "45-2019-QH14_D26_v1"  # Probation pay: "ít nhất phải bằng 85%"
OLD, NEW = "85%", "87%"
QUESTION, DAY = "tiền lương thử việc ít nhất bằng bao nhiêu", date(2026, 12, 27)


def changed(sources, folder):
    """The five stores after an invented change to `CLAUSE`."""
    rows = [json.loads(line) for line in Path(sources["corpus.jsonl"]).read_text("utf8").splitlines()]
    row, = (r for r in rows if r["version_id"] == CLAUSE)
    if OLD not in row["verbatim_text"]:
        raise ValueError("Choose another clause")
    for key in ("verbatim_text", "embedding_text"):
        row[key] = row[key].replace(OLD, NEW)
    row["content_hash"] = sha256(row["verbatim_text"].encode()).hexdigest()
    row["embedding_hash"] = sha256(row["embedding_text"].encode()).hexdigest()
    corpus = folder / "corpus.jsonl"
    corpus.write_bytes(serialize(rows))
    digest = sha256(corpus.read_bytes()).hexdigest()
    index = bm25.build(rows, "whitespace", digest, folder / "bm25")
    shutil.copytree(sources["dense"], folder / "dense", ignore=shutil.ignore_patterns(".lock"))
    with closing(QdrantClient(path=str(folder / "dense"))) as client:
        name = client.get_collections().collections[0].name
        client.set_payload(name, dict(content_hash=row["content_hash"], embedding_hash=row["embedding_hash"]), [row["qdrant_point_id"]])
    return sources | {"corpus.jsonl": corpus, "bm25.sqlite": index, "dense": folder / "dense"}


def lookup(folder):
    """What a user would be shown from this release for the probation question."""
    raw = (folder / "corpus.jsonl").read_bytes()
    texts = {r["chunk_id"]: r["verbatim_text"] for r in map(json.loads, raw.splitlines())}
    digest = sha256(raw).hexdigest()
    with tempfile.TemporaryDirectory() as work:
        path = bm25.index_path("whitespace", digest, Path(work))
        shutil.copyfile(folder / "bm25.sqlite", path)
        found = bm25.search(QUESTION, DAY, "whitespace", 5, digest=digest, root=Path(work))
    return next(texts[c] for c, v, _ in found if v == CLAUSE)


def main():
    steps = []
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        sources, releases = installed(), Releases(work / "releases")
        reader = Reader(releases, lookup)

        def step(name, action, expected):
            start = time.perf_counter()
            action()
            text = reader.get()
            if expected not in text or {OLD: NEW, NEW: OLD}[expected] in text:
                raise ValueError(f"Wrong law text after: {name}")
            steps.append((name, round(time.perf_counter() - start, 1)))
            print(*steps[-1], "s", flush=True)

        step("v1 active", lambda: (
            releases.stage("v1", sources, reviewed_by="pinned"), releases.promote("v1", lambda f: OLD in lookup(f))
        ), OLD)
        update = work / "update"
        update.mkdir()
        files = changed(sources, update)
        step("v2 staged", lambda: releases.stage("v2", files, reviewed_by="rehearsal"), OLD)
        releases.stage("mixed", sources | {"corpus.jsonl": files["corpus.jsonl"]}, reviewed_by="rehearsal")

        def refused():
            for name, regression in (("mixed", lambda f: True), ("v2", lambda f: False)):
                try:
                    releases.promote(name, regression)
                except ValueError as problem:
                    print("refused:", problem)
                else:
                    raise ValueError("A bad release was activated")

        step("mixed stores and failed regression refused", refused, OLD)
        step("v2 active", lambda: releases.promote("v2", lambda f: NEW in lookup(f)), NEW)
        step("rollback", releases.rollback, OLD)
    return steps


if __name__ == "__main__":
    main()
