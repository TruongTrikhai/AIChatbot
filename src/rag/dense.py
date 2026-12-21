"""Validate ordered BGE-M3 vectors and build the v1 local Qdrant collection."""

from datetime import date
from contextlib import closing
import gzip
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from qdrant_client import QdrantClient, models

from configs.settings import make_qdrant_point_id, settings
from src.ingestion.corpus import CORPUS, TOKENIZERS, checked, freeze, serialize
from src.ingestion.publish_corpus import DIGEST
from src.ingestion.amendments import OCR_CHANGE, excluded_versions, held
from src.rag.bm25 import bounds, interval

WORK = Path("outputs/day12")
COLLECTION = "vn_labor_corpus_v1_bge_m3"
DIM = 1024


def inputs(rows):
    return serialize({k: r[k] for k in ("qdrant_point_id", "embedding_text")} for r in rows)


def export_inputs():
    rows = [json.loads(line) for line in checked(CORPUS, DIGEST).splitlines()]
    data = inputs(rows)
    freeze(WORK / "dataset/bge_inputs_v1.jsonl.gz", gzip.compress(data, mtime=0))
    return sha256(data).hexdigest()


def validate_vectors(rows, ids, vectors):
    expected = [make_qdrant_point_id(r["version_id"], r["chunk_id"]) for r in rows]
    if (
        not rows
        or len(set(expected)) != len(rows)
        or ids != expected
        or ids != [r["qdrant_point_id"] for r in rows]
    ):
        raise ValueError("Point IDs missing, duplicated or reordered")
    if (
        vectors.shape != (len(rows), DIM)
        or vectors.dtype != np.float32
        or not np.isfinite(vectors).all()
        or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    ):
        raise ValueError("Invalid dense vectors")


def load(rows, folder):
    meta = json.loads((folder / "bge_v1.json").read_bytes())
    if (
        (meta["model"], meta["revision"]) != TOKENIZERS["bge"][:2]
        or meta["input_sha256"] != sha256(inputs(rows)).hexdigest()
        or meta["dimension"] != DIM
        or meta["rows"] != len(rows)
        or meta["pooling"] != "cls_l2"
        or meta["dtype"] != "float16"
    ):
        raise ValueError("Incompatible embedding run")
    archive = folder / "bge_v1.npz"
    checked(archive, meta["output_sha256"])
    with np.load(archive, allow_pickle=False) as z:
        vectors = z["dense"]
        validate_vectors(rows, z["ids"].tolist(), vectors)
        probes = z["probes"]
        questions = z["questions"].tolist()
        if (
            not questions
            or probes.shape != (len(questions), DIM)
            or not np.allclose(np.linalg.norm(probes, axis=1), 1, atol=1e-5)
        ):
            raise ValueError("Invalid probes")
    return meta, vectors, dict(zip(questions, probes, strict=True))


def payload(row):
    start, stop = interval(row)
    keys = (
        "chunk_id",
        "version_id",
        "provision_id",
        "doc_slug",
        "doc_number",
        "topic_tags",
        "valid_from",
        "valid_to",
        "temporal_scope",
        "content_hash",
        "embedding_hash",
    )
    return dict(
        {k: row[k] for k in keys},
        start_day=start,
        stop_day=stop,
        corpus_sha256=DIGEST,
        model_revision=TOKENIZERS["bge"][1],
    )


def verify(client, name, rows, vectors):
    if client.count(name, exact=True).count != len(rows):
        raise ValueError("Qdrant count mismatch")
    for i in range(0, len(rows), 256):
        batch = rows[i : i + 256]
        ids = [r["qdrant_point_id"] for r in batch]
        points = client.retrieve(name, ids, with_vectors=True, with_payload=True)
        found = {p.id: p for p in points}
        if set(found) != set(ids) or any(
            found[uid].payload != payload(row) for uid, row in zip(ids, batch, strict=True)
        ):
            raise ValueError("Stored payload does not match corpus")
        if not np.allclose([found[uid].vector for uid in ids], vectors[i : i + 256], atol=1e-6):
            raise ValueError("Stored vectors differ from embedding run")


def build(client, name, rows, vectors):
    ids = [r["qdrant_point_id"] for r in rows]
    validate_vectors(rows, ids, vectors)
    if client.collection_exists(name):
        verify(client, name, rows, vectors)
        return
    client.create_collection(
        name, vectors_config=models.VectorParams(size=DIM, distance=models.Distance.COSINE)
    )
    for i in range(0, len(rows), 128):
        client.upsert(
            name,
            points=models.Batch(
                ids=ids[i : i + 128],
                vectors=vectors[i : i + 128].tolist(),
                payloads=[payload(r) for r in rows[i : i + 128]],
            ),
            wait=True,
        )
    verify(client, name, rows, vectors)


def search(client, name, vector, when: date, limit=10, *, through=None, topics=()):
    if limit < 1:
        raise ValueError("Positive limit required")
    first, last = bounds(when, through)
    excluded = set(excluded_versions(last, first))
    if last >= OCR_CHANGE.toordinal():
        # v1 has no article field. Enumerate IDs only when a future OCR hold applies.
        offset = None
        while True:
            points, offset = client.scroll(
                name, limit=1024, offset=offset, with_payload=["version_id"], with_vectors=False
            )
            excluded.update(
                p.payload["version_id"] for p in points if held(p.payload["version_id"])
            )
            if offset is None:
                break
    temporal = models.Filter(
        must_not=[
            models.FieldCondition(key="version_id", match=models.MatchAny(any=sorted(excluded)))
        ]
        if excluded
        else [],
        must=[
            models.FieldCondition(key="start_day", range=models.Range(lte=first)),
            models.FieldCondition(key="stop_day", range=models.Range(gt=last)),
        ],
    )
    if topics:
        temporal.must.append(
            models.FieldCondition(key="topic_tags", match=models.MatchAny(any=list(topics)))
        )
    points = client.query_points(
        name, query=vector.tolist(), query_filter=temporal, with_payload=True, limit=limit
    ).points
    return [(p.payload["chunk_id"], p.payload["version_id"], p.score) for p in points]


def install(folder):
    rows = [json.loads(line) for line in checked(CORPUS, DIGEST).splitlines()]
    meta, vectors, probes = load(rows, folder)
    path = str(settings.paths.qdrant_local_path)
    with closing(QdrantClient(path=path)) as client:
        build(client, COLLECTION, rows, vectors)
    with closing(QdrantClient(path=path)) as client:
        verify(client, COLLECTION, rows, vectors)
        results = {
            q: search(client, COLLECTION, v, date(2026, 12, 20), 3) for q, v in probes.items()
        }
    report = dict(collection=COLLECTION, corpus_sha256=DIGEST, run=meta, smoke=results)
    freeze(WORK / "dense_report.json", json.dumps(report, ensure_ascii=False, indent=2).encode())
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["local", "result"], default="result")
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    print(export_inputs() if args.export else install(WORK / args.source))
