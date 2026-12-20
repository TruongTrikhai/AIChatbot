"""Replay D12 index checks on the local snapshot, without GPU or evaluation data."""

from contextlib import closing
from datetime import date
import json
import sqlite3

import numpy as np
from qdrant_client import QdrantClient

from configs.settings import settings
from src.ingestion.corpus import CORPUS, checked
from src.ingestion.publish_corpus import DIGEST
from src.rag import bm25, dense

DATES = ("2025-12-31", "2026-01-01", "2026-12-20", "2027-01-01")


def audit(folder):
    rows = [json.loads(line) for line in checked(CORPUS, DIGEST).splitlines()]
    _, vectors, probes = dense.load(rows, folder)
    docs = {(r["chunk_id"], r["version_id"], *bm25.interval(r)) for r in rows}
    result = {
        "corpus_sha256": DIGEST,
        "collections": {},
        "eligible": {},
        "dense_queries": 0,
        "bm25_queries": 0,
    }
    for name in bm25.VARIANTS:
        path = bm25.index_path(name)
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise ValueError("SQLite integrity failure")
            if set(db.execute("SELECT chunk,version,start,stop FROM docs")) != docs:
                raise ValueError("BM25 document mismatch")
            result["collections"][name] = {
                "file": path.name,
                "bytes": path.stat().st_size,
                "documents": len(docs),
                "terms": db.execute("SELECT count(*) FROM frequencies").fetchone()[0],
            }
    with closing(QdrantClient(path=str(settings.paths.qdrant_local_path))) as client:
        dense.verify(client, dense.COLLECTION, rows, vectors)
        for when in DATES:
            day = date.fromisoformat(when)
            valid = [
                i
                for i, r in enumerate(rows)
                if r["valid_from"] <= when and (not r["valid_to"] or when < r["valid_to"])
            ]
            result["eligible"][when] = len(valid)
            candidates = {rows[i]["chunk_id"] for i in valid}
            for question, vector in probes.items():
                hits = dense.search(client, dense.COLLECTION, vector, day, limit=20)
                expected = np.sort(vectors[valid] @ vector)[-20:][::-1]
                if (
                    len(hits) != 20
                    or not {c for c, _, _ in hits} <= candidates
                    or not np.allclose([s for _, _, s in hits], expected, atol=3e-6)
                ):
                    raise ValueError("Dense top-k differs from filtered exhaustive scoring")
                result["dense_queries"] += 1
            for name in bm25.VARIANTS:
                for text in [*probes, "bảo hiểm thất nghiệp", "mức lương tối thiểu"]:
                    hits = bm25.search(text, day, name, 20)
                    if len(hits) != 20 or not {c for c, _, _ in hits} <= candidates:
                        raise ValueError("Invalid lexical top-k")
                    result["bm25_queries"] += 1
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["local", "result"], default="local")
    print(json.dumps(audit(dense.WORK / parser.parse_args().source), indent=2))
