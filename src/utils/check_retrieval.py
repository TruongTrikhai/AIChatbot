"""Exercise all three retrieval modes on fresh, public probes without reading labels."""

import argparse
from collections import defaultdict
from dataclasses import replace
from datetime import date, datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from configs.settings import settings
from src.rag import bm25, dense, exact
from src.rag.vector_store import VectorStore

QUERIES = [
    "Quy định về giao kết hợp đồng lao động bằng văn bản",
    "Mức lương tối thiểu tháng của người lao động",
    "Quy định về quỹ bảo hiểm thất nghiệp",
    "Thời gian thử việc",  # D12 control for encoder drift
]
DAYS = (date(2025, 12, 31), date(2026, 1, 1), date(2026, 12, 31), date(2027, 1, 1))


def roundtrip(rows):
    """Check that canonical citations recover every source fragment at valid_from."""
    by_doc = defaultdict(list)
    versions = defaultdict(list)
    for row in rows:
        by_doc[row["doc_number"]].append(row)
        if row["kind"] in {"article", "clause", "point"}:
            versions[row["version_id"]].append(row)
    for pieces in versions.values():
        first = pieces[0]
        doc = first["doc_number"]
        labels = [s for s in first["hierarchy_path"] if s.startswith(("Điều ", "Khoản ", "Điểm "))]
        text = " ".join([*labels, doc])
        when = date.fromisoformat(first["valid_from"])
        result = exact.lookup(by_doc[doc], text, when)
        if not {r["chunk_id"] for r in pieces} <= {r["chunk_id"] for r in result.chunks}:
            raise ValueError(f"Missing fragment for {text}")
    return len(versions)


def run(python):
    start = datetime.now(timezone.utc)
    proc = subprocess.run(
        [str(python), "-m", "src.rag.encode_queries"],
        input=json.dumps(QUERIES).encode(),
        stdout=subprocess.PIPE,
        check=True,
        timeout=240,
    )
    encoded = json.loads(proc.stdout)
    end = datetime.now(timezone.utc)
    vectors = dict(zip(QUERIES, encoded.pop("vectors"), strict=True))
    counts = {}
    with VectorStore(encoder=vectors.__getitem__) as store:
        rows = list(store.chunks.values())
        _, _, previous = dense.load(rows, dense.WORK / "local")
        control = QUERIES[-1]
        cosine = float(np.dot(previous[control], vectors[control]))
        if cosine < 0.999:
            raise ValueError("Encoder mismatch")
        for variant in bm25.VARIANTS:
            store.config = replace(settings.retrieval, bm25_tokenizer=variant)
            for when in DAYS:
                for query in QUERIES:
                    for mode in ("E1", "E2", "E3"):
                        if mode == "E2" and variant != bm25.VARIANTS[0]:
                            continue
                        hits = store.search(query, when, mode, limit=10)
                        if len({h.chunk["chunk_id"] for h in hits}) != 10:
                            raise ValueError("Insufficient unique hits")
                        if mode == "E3" and not all(
                            any("original." + leg in h.ranks for h in hits)
                            for leg in ("dense", "bm25")
                        ):
                            raise ValueError("Missing retrieval branch")
                        counts[mode] = counts.get(mode, 0) + 1

        citations = [
            ("điểm b khoản 1 Điều 35 BLLĐ 2019", DAYS[1], "45-2019-QH14_D35_K1_db"),
            ("Điểm a Điều 1 283/2026/NĐ-CP", DAYS[2], "283-2026-ND-CP_D1_da"),
            ("Điều 1 Luật Việc làm", DAYS[0], "38-2013-QH13_D1"),
            ("Điều 1 Luật Việc làm", DAYS[1], "74-2025-QH15_D1"),
            ("Điều 1 293/2025/NĐ-CP", DAYS[1], "293-2025-ND-CP_D1"),
            ("Điều 1 399/2026/NĐ-CP", DAYS[3], "399-2026-ND-CP_D1"),
            ("Điều 35", DAYS[1], "clarify"),
            ("Điều 1 74/2024/NĐ-CP", DAYS[1], "not_found"),
            ("Điều 1 293/2025/NĐ-CP", DAYS[3], "not_found"),
            ("Điều 1 399/2026/NĐ-CP", DAYS[2], "not_found"),
        ]
        for text, when, expected in citations:
            result = store.lookup(text, when)
            actual = result.chunks[0]["provision_id"] if result.chunks else result.status
            if actual != expected:
                raise ValueError((text, actual, expected))
    return dict(
        started=start.isoformat(),
        ended=end.isoformat(),
        **encoded,
        control_cosine=cosine,
        searches=counts,
        citations=len(citations),
        roundtrips=roundtrip(rows),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    args = parser.parse_args()
    print(json.dumps(run(args.python)))
