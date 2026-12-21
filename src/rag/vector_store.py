"""Dated lexical, dense and hybrid retrieval over the D12 indexes."""

from contextlib import ExitStack, closing
from dataclasses import dataclass
from datetime import date
import json
import math

import numpy as np
from qdrant_client import QdrantClient

from configs.settings import settings
from src.ingestion.amendments import BOUNDARIES, corrected_interval
from src.ingestion.corpus import CORPUS, checked
from src.ingestion.publish_corpus import DIGEST
from src.rag import bm25, dense, exact
from src.rag.reranker import rerank


@dataclass(frozen=True)
class Hit:
    chunk: dict
    score: float
    ranks: dict[str, int]
    scores: dict[str, float]


def _positive(value):
    if type(value) is not int or value < 1:
        raise ValueError("Positive integer required")
    return value


def rank(lists, *, hybrid, k=60):
    """One vote per chunk per list. Positions start at one after deduplication."""
    _positive(k)
    ranks, scores, versions = {}, {}, {}
    for source, items in lists.items():
        seen = set()
        for chunk, version, score in items:
            if not math.isfinite(score) or versions.setdefault(chunk, version) != version:
                raise ValueError("Invalid score or inconsistent chunk version")
            if chunk in seen:
                continue
            seen.add(chunk)
            ranks.setdefault(chunk, {})[source] = len(seen)
            scores.setdefault(chunk, {})[source] = score

    def total(chunk):
        if hybrid:
            return math.fsum(1 / (k + pos) for pos in ranks[chunk].values())
        return max(scores[chunk].values())

    result = [(cid, versions[cid], total(cid), ranks[cid], scores[cid]) for cid in ranks]
    return sorted(result, key=lambda item: (-item[2], item[0]))


class VectorStore(ExitStack):
    """Use as a context manager. A supplied client remains owned by the caller."""

    def __init__(
        self, *, config=settings.retrieval, rows=None, client=None, encoder=None, reranker=None
    ):
        super().__init__()
        self.config = config
        self.client = client
        self.encoder = encoder
        self.reranker = reranker
        if rows is None:
            rows = (json.loads(line) for line in checked(CORPUS, DIGEST).splitlines())
        self.chunks = {}
        for row in rows:
            if row["chunk_id"] in self.chunks:
                raise ValueError("Duplicate chunk")
            self.chunks[row["chunk_id"]] = row

        self.change_dates = BOUNDARIES | frozenset(
            date.fromisoformat(day)
            for r in self.chunks.values()
            for day in (r["valid_from"], r["valid_to"])
            if day
        )

    def lookup(self, text: str, when: date, *, through=None) -> exact.Lookup:
        return exact.lookup(self.chunks.values(), text, when, through=through)

    def _dense(self, text, when, limit, **filters):
        if self.encoder is None:
            raise ValueError("E2/E3 require a BGE-M3 query encoder")
        vector = np.asarray(self.encoder(text), dtype=np.float32)
        if vector.shape != (dense.DIM,) or not np.isclose(np.linalg.norm(vector), 1, atol=1e-5):
            raise ValueError("Expected a normalized BGE-M3 query vector")
        if self.client is None:
            client = QdrantClient(path=str(settings.paths.qdrant_local_path))
            self.client = self.enter_context(closing(client))
        return dense.search(
            self.client, self.config.collection_name, vector, when, limit, **filters
        )

    def search(
        self,
        text: str,
        when: date,
        mode="E3",
        *,
        limit=None,
        rewritten=None,
        through=None,
        topics=(),
    ) -> list[Hit]:
        """Keep original and optional rewrite as separate rankings with shared date."""
        exact.validate_request(text, when)
        first, last = bm25.bounds(when, through)
        queries = {"original": text}
        if rewritten is not None:
            exact.validate_request(rewritten, when)
            if rewritten.strip() != text.strip():
                queries["rewritten"] = rewritten

        cfg = self.config
        if mode == "E4":
            if self.reranker is None:
                raise ValueError("E4 requires a reranker")
            depth = _positive(cfg.top_k_rerank if limit is None else limit)
            candidates = self.search(
                text, when, "E3", rewritten=rewritten, through=through, topics=topics
            )
            return rerank(text, candidates, self.reranker, depth)
        sizes = {"E1": cfg.top_k_bm25, "E2": cfg.top_k_dense, "E3": cfg.top_k_fused}
        if mode not in sizes:
            raise ValueError("Unknown retrieval mode")
        limit = _positive(sizes[mode] if limit is None else limit)
        lexical, semantic = {}, {}
        if through:
            lexical["through"] = semantic["through"] = through
        if topics:
            semantic["topics"] = topics
            requested = set(topics)
            lexical["eligible"] = {
                cid for cid, r in self.chunks.items() if not requested.isdisjoint(r["topic_tags"])
            }
        lists = {}
        for source, query in queries.items():
            if mode != "E2":
                depth = _positive(cfg.top_k_bm25) if mode == "E3" else limit
                lists[source + ".bm25"] = bm25.search(
                    query, when, cfg.bm25_tokenizer, depth, **lexical
                )
            if mode != "E1":
                depth = _positive(cfg.top_k_dense) if mode == "E3" else limit
                lists[source + ".dense"] = self._dense(query, when, depth, **semantic)

        hits = []
        for cid, vid, score, ranks, scores in rank(lists, hybrid=mode == "E3", k=cfg.rrf_k):
            row = self.chunks.get(cid)
            if row is None or row["version_id"] != vid:
                raise ValueError("Index does not match corpus")
            start, stop = corrected_interval(row, bm25.interval(row))
            if topics and cid not in lexical["eligible"]:
                raise ValueError("Index returned an excluded topic")
            if not start <= first <= last < stop:
                raise ValueError("Index returned an inactive chunk")
            hits.append(Hit(row, score, ranks, scores))
        return hits[:limit]
