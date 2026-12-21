from datetime import date
import math

import numpy as np
import pytest

from configs.settings import D13_RETRIEVAL, settings
from src.ingestion.reference_graph import ReferenceGraph, Transition
from src.rag import bm25, dense
from src.rag.expansion import Expander
from src.rag.reranker import rerank
from src.rag.vector_store import Hit, VectorStore

DAY = date(2026, 1, 1)
OLD = date(2025, 12, 31)


def node(pid, parent=None, start="2020-01-01", stop=None, transition=False):
    return dict(
        provision_id=pid,
        parent_provision_id=parent,
        valid_from=start,
        valid_to=stop,
        transition=transition,
    )


def edge(src, pid, kind="internal_clause", status="resolved", offset=0):
    return dict(
        source_version_id=src,
        target_provision_id=pid,
        reference_type=kind,
        resolve_status=status,
        reason=None,
        normalized_start=offset,
    )


def build(nodes, edges, texts=None):
    parts = []
    for vid, data in nodes.items():
        for i, text in enumerate((texts or {}).get(vid, [vid])):
            parts.append(
                dict(
                    data,
                    version_id=vid,
                    chunk_id=f"{vid}-{i}",
                    start=i,
                    verbatim_text=text,
                    embedding_text="path " + text,
                )
            )
    exp = Expander(ReferenceGraph(nodes, edges), reversed(parts), len)
    return exp, {p["version_id"]: Hit(p, 1.0, {}, {}) for p in parts}


def targets(extra):
    return [a.target for a in extra.additions]


@pytest.mark.parametrize(
    ("cfg", "expected"), [(D13_RETRIEVAL, 2 / 62), (settings.retrieval, 2 / 22)]
)
def test_e4_uses_full_fusion_list_and_original_query(monkeypatch, cfg, expected):
    exp, hits = build({"a": node("a"), "b": node("b"), "c": node("c")}, [])
    monkeypatch.setattr(bm25, "search", lambda *a: [("a-0", "a", 9), ("b-0", "b", 5)])
    monkeypatch.setattr(dense, "search", lambda *a: [("a-0", "a", 0.91), ("c-0", "c", 0.88)])

    def score(pairs):
        assert pairs == [("query", "path " + i) for i in "abc"]
        return [-1, 2, 2]

    with VectorStore(
        config=cfg,
        rows=exp.chunks.values(),
        client=object(),
        encoder=lambda q: np.ones(1024) / 32,
        reranker=score,
    ) as store:
        result = store.search("query", DAY, "E4", limit=2, rewritten="alternate")
        assert [h.chunk["version_id"] for h in result] == ["b", "c"]
        assert result[0].score == 2 and result[0].scores["E3"] == pytest.approx(expected)
        assert result[0].ranks["E3"] == 2 and result[0].ranks["rewritten.bm25"] == 2
        assert hits["b"].scores == {}


@pytest.mark.parametrize("scores", [[], [1, 2], [math.inf], [math.nan]])
def test_invalid_logits(scores):
    _, hits = build({"a": node("a")}, [])
    with pytest.raises(ValueError):
        rerank("q", list(hits.values()), lambda pairs: scores)


def test_empty_and_missing_scorer():
    assert rerank("q", [], None) == []
    with VectorStore(rows=[]) as store, pytest.raises(ValueError):
        store.search("q", DAY, "E4")


@pytest.mark.parametrize(
    "parents,refs,expected",
    [(False, False, []), (True, False, ["p"]), (False, True, ["b"]), (True, True, ["b", "p"])],
)
def test_independent_switches(parents, refs, expected):
    exp, hits = build(
        {"a": node("a", "p"), "p": node("p"), "b": node("b")}, [edge("a", "b"), edge("b", "p")]
    )
    extra = exp.expand([hits["a"]], DAY, parents=parents, references=refs)
    assert targets(extra) == expected
    assert extra.tokens == len(extra.context)


def test_global_priority_across_seeds_and_multipart_budget():
    nodes = {v: node(v) for v in "abcdefg"}
    edges = [
        edge("a", "b", "implementing_guideline"),
        edge("a", "c", "definition"),
        edge("a", "d", "transitional"),
        edge("e", "f", "exception"),
        edge("e", "g", offset=10),
    ]
    exp, hits = build(nodes, edges, {"f": ["x" * 100, "y"], "e": ["Điều kiện Điều 7"]})
    seeds = [hits["a"], hits["e"]]
    full = exp.expand(seeds, DAY)
    assert targets(full) == ["f", "g", "d", "c", "b"]
    assert full.additions[1].relation == "condition"
    assert "x" * 100 + "y" in full.context
    assert [p["start"] for p in full.chunks[:2]] == [0, 1]
    assert exp.expand(seeds, DAY, budget=full.tokens) == full
    small = exp.expand(seeds, DAY, budget=25)
    assert targets(small) == ["g"]
    assert ("f", "over_budget") in small.skipped
    assert len(small.context) == small.tokens <= 25


def test_cycles_convergence_and_depth():
    exp, h = build(
        {v: node(v) for v in "abcd"},
        [
            edge("a", "b"),
            edge("a", "c"),
            edge("a", "a"),
            edge("b", "a"),
            edge("b", "d"),
            edge("c", "d"),
            edge("d", "b"),
        ],
    )
    for depth, expected in [(0, []), (1, ["b", "c"]), (2, ["b", "c", "d"]), (99, ["b", "c", "d"])]:
        assert targets(exp.expand([h["a"], h["a"]], DAY, max_hops=depth)) == expected
    assert not exp.expand([h["a"]], DAY, budget=0).chunks


def test_dated_reference_parent_and_transition_follow_event():
    nodes = {
        "a": node("a"),
        "old": node("b", "p", stop=DAY.isoformat()),
        "new": node("b", start=DAY.isoformat()),
        "rule": node("r", transition=True),
        "oldparent": node("p", stop=DAY.isoformat()),
        "newparent": node("p", start=DAY.isoformat()),
    }
    exp, h = build(nodes, [edge("a", "b")])
    assert targets(exp.expand([h["a"]], OLD)) == ["old"]
    assert targets(exp.expand([h["a"]], DAY)) == ["new"]
    rule = Transition("a", "b", "rule", OLD)
    extra = exp.expand([h["a"]], DAY, transitions=[rule], max_hops=2)
    assert targets(extra) == ["old", "oldparent"]
    assert extra.additions[0].rule == "rule"
    assert all(a.when == OLD for a in extra.additions)
    assert not exp.expand([h["a"]], DAY, transitions=[rule, rule]).chunks
    assert not exp.expand([h["a"]], DAY, transitions=[Transition("a", "b", "a", OLD)]).chunks
    with pytest.raises(ValueError):
        exp.expand([h["old"]], DAY)


def test_ambiguous_parent_and_unsafe_edges():
    nodes = {"a": node("a", "b"), "b1": node("b"), "b2": node("b"), "c": node("c")}
    exp, h = build(
        nodes,
        [edge("a", "c", status=s) for s in ["located", "unresolved", "ambiguous"]]
        + [edge("a", "b"), edge("a", "unknown")],
    )
    extra = exp.expand([h["a"]], DAY)
    assert not extra.chunks and len(extra.skipped) == 6


def test_reject_stale_metadata_and_bad_limits():
    exp, h = build({"a": node("a")}, [])
    for args in ({"budget": -1}, {"max_hops": True}):
        with pytest.raises(ValueError):
            exp.expand([h["a"]], DAY, **args)
    with pytest.raises(ValueError):
        Expander(exp.graph, [dict(h["a"].chunk, valid_to="2025-01-01")], len)
    with pytest.raises(ValueError):
        Expander(exp.graph, [], len)


def test_paged_overflow_recovers_exact_chunks_without_changing_budget():
    exp, h = build(
        {v: node(v) for v in "abc"},
        [edge("a", "b"), edge("a", "c")],
        {"b": ["x" * 40, "y" * 40, "z" * 40], "c": ["k" * 60]},
    )
    extra = exp.expand([h["a"]], DAY, budget=50)
    assert not extra.context and extra.tokens == 0
    pages = list(exp.followups(extra, budget=90))
    assert [p.complete for p in pages] == [False, False, False, True]
    assert [p.first_piece for p in pages] == [1, 2, 3, 1]
    assert [row for p in pages for row in p.chunks] == exp.parts["b"] + exp.parts["c"]
    assert all(p.tokens == len(p.context) <= 90 for p in pages)
    assert all("partial" in p.context for p in pages[:3])
    with pytest.raises(ValueError):
        list(exp.followups(extra, budget=10))
    with pytest.raises(ValueError):
        list(exp.followups(extra, budget=0))


def test_saving_rule_and_old_target_travel_together():
    nodes = {
        "a": node("a"),
        "old": node("b", stop=DAY.isoformat()),
        "new": node("b", start=DAY.isoformat()),
        "rule": node("r", start=DAY.isoformat(), transition=True),
    }
    exp, h = build(
        nodes, [edge("a", "b")], {"rule": ["saving clause"], "old": ["historical passage"]}
    )
    rule = Transition("a", "b", "rule", OLD)
    with pytest.raises(ValueError, match="Split"):
        exp.expand([h["a"]], OLD, through=DAY)
    full = exp.expand([h["a"]], DAY, transitions=[rule])
    assert full.additions[0].rule_date == DAY and full.additions[0].when == OLD
    assert [r["version_id"] for r in full.chunks] == ["rule", "old"]
    assert "saving clause" in full.context and "historical passage" in full.context
    short = exp.expand([h["a"]], DAY, transitions=[rule], budget=full.tokens - 1)
    assert short.deferred and not short.chunks and not short.context
    assert list(exp.followups(short, budget=full.tokens))[0].context == full.context
    assert targets(exp.expand([h["a"]], DAY)) == ["new"]
