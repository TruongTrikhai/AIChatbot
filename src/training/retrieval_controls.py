"""Offline controls for D23. No unfiltered route is exposed to the answering pipeline."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import groupby
from contextlib import closing
import sqlite3
import math

import numpy as np

from src.ingestion.amendments import corrected_interval
from src.rag import bm25
from src.training import evaluator


def span(row):
    return corrected_interval(row, bm25.interval(row))


@dataclass(frozen=True)
class Piece:
    text: str
    bounds: tuple[int, int]
    # Non-space characters contributed to each provision by this piece, with no overlap.
    shares: dict[str, int]


def letters(s):
    return sum(not ch.isspace() for ch in s)


def segment(rows, width=None):
    """Partition exactly the same text stream, never crossing a document or validity change."""
    if width is not None and (type(width) is not int or width < 1):
        raise ValueError("Expected a positive fixed size")
    pieces = []
    for (_, bounds), group in groupby(rows, key=lambda r: (r["doc_number"], span(r))):
        text = ""
        shares = Counter()
        for row in group:
            body = row["verbatim_text"]
            if not width:
                pieces.append(Piece(body, bounds, {row["version_id"]: letters(body)}))
                continue
            while body:
                n = width - len(text)
                part, body = body[:n], body[n:]
                text += part
                shares[row["version_id"]] += letters(part)
                if len(text) == width:
                    pieces.append(Piece(text, bounds, dict(shares)))
                    text = ""
                    shares = Counter()
        if text:
            pieces.append(Piece(text, bounds, dict(shares)))
    return pieces


def totals(pieces):
    result = Counter()
    for piece in pieces:
        result.update(piece.shares)
    return result


def score_shares(row, amounts, sizes):
    """Fractions within one acceptable set. Never combine disjoint alternatives."""
    groups = evaluator._sets(row)

    def fraction(vid):
        if not 0 <= amounts[vid] <= sizes[vid] or sizes[vid] <= 0:
            raise ValueError("Overlapping or missing provision text")
        return amounts[vid] / sizes[vid]

    ratios = [[fraction(v) for v in g] for g in groups]
    return dict(
        evidence_recall=max(sum(x == 1 for x in group) / len(group) for group in ratios),
        all_required=int(any(min(group) == 1 for group in ratios)),
        character_recall=max(sum(group) / len(group) for group in ratios),
        overlap_recall=max(sum(x > 0 for x in group) / len(group) for group in ratios),
        hit=int(any(max(group) > 0 for group in ratios)),
    )


class LexicalControl:
    """BM25 on verbatim bodies only. Same normalization, IDF and length penalty as v1."""

    def __init__(self, pieces):
        self.pieces = pieces
        postings = defaultdict(list)
        lengths = []
        for i, p in enumerate(pieces):
            tokens = bm25.tokenize(p.text, "whitespace")
            lengths.append(len(tokens))
            for token, tf in Counter(tokens).items():
                postings[token].append((i, tf))
        n = len(pieces)
        avg = sum(lengths) / n
        lengths = np.asarray(lengths)
        self.weights = {}
        for term, pairs in postings.items():
            df = len(pairs)
            idf = math.log1p((n - df + 0.5) / (df + 0.5))
            indexes, tf = np.array(pairs).T
            penalty = bm25.K1 * (1 - bm25.B + bm25.B * lengths[indexes] / avg)
            self.weights[term] = (indexes, idf * tf * (bm25.K1 + 1) / (tf + penalty))
        self.bounds = np.array([p.bounds for p in pieces])

    def search(self, queries, when, limit=10):
        values = np.zeros(len(self.pieces))
        for q in queries:
            scores = np.zeros_like(values)
            for term in sorted(set(bm25.tokenize(q, "whitespace"))):
                if term in self.weights:
                    ids, weights = self.weights[term]
                    scores[ids] += weights
            values = np.maximum(values, scores)
        valid = (self.bounds[:, 0] <= when.toordinal()) & (when.toordinal() < self.bounds[:, 1])
        ranked = np.argsort(-np.where(valid, values, 0), kind="stable")
        return [self.pieces[i] for i in ranked[:limit] if valid[i] and values[i] > 0]


def pack(blocks, count, budget):
    """Take a prefix of whole blocks and count separators with the generator tokenizer."""
    # The pinned tokenizer never drops text. Search the largest admissible prefix.
    lo, hi = 0, len(blocks)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if count("\n\n".join(blocks[:mid])) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return lo, "\n\n".join(blocks[:lo])


def paired(rows, left, right, seed=20261217, draws=10000):
    """Bootstrap right minus left with intact scenario groups and question-weighted means."""
    groups = defaultdict(list)
    for row, a, b in zip(rows, left, right, strict=True):
        groups[row["scenario_group_id"]].append(b - a)
    n = len(groups)
    delta = np.array([sum(g) for g in groups.values()])
    size = np.array([len(g) for g in groups.values()])
    ids = np.random.default_rng(seed).integers(0, n, size=(draws, n))
    means = delta[ids].sum(axis=1) / size[ids].sum(axis=1)
    return dict(
        n=len(rows),
        groups=n,
        delta=float(delta.sum() / size.sum()),
        ci95=np.percentile(means, [2.5, 97.5]).tolist(),
        improved=sum(int(b > a) for a, b in zip(left, right, strict=True)),
        regressed=sum(int(b < a) for a, b in zip(left, right, strict=True)),
    )


def undated_lexical(queries, variant, depth):
    """Read only postings needed for the OFF control. Full v1 IDF in both arms."""
    terms = {q: sorted(set(bm25.tokenize(q, variant))) for q in queries}
    scores = {q: Counter() for q in queries}
    inverted = defaultdict(list)
    for q, tokens in terms.items():
        for token in tokens:
            inverted[token].append(q)
    path = bm25.index_path(variant)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        config, n, avg = db.execute("SELECT * FROM meta").fetchone()
        if config != bm25.configuration(variant, bm25.DIGEST):
            raise ValueError("Unexpected lexical index")
        for token, users in sorted(inverted.items()):
            rows = db.execute(
                """SELECT d.chunk,d.version,d.length,p.tf
                  FROM postings p JOIN docs d ON p.doc=d.id WHERE p.term=?""",
                (token,),
            ).fetchall()
            df = len(rows)
            idf = math.log1p((n - df + 0.5) / (df + 0.5))
            weights = {
                (cid, vid): idf
                * tf
                * (bm25.K1 + 1)
                / (tf + bm25.K1 * (1 - bm25.B + bm25.B * dl / avg))
                for cid, vid, dl, tf in rows
            }
            for q in users:
                scores[q].update(weights)
    return {
        q: [(cid, vid, value) for (cid, vid), value in counts.most_common(depth)]
        for q, counts in scores.items()
    }
