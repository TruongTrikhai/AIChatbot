from pathlib import Path

import pytest

from src.utils import reranker_gate_d29 as gate


def example():
    return dict(
        sample_id="case",
        required_evidence_sets=[["a", "b"]],
        acceptable_alternative_evidence_sets=[["c", "d"]],
        supporting_version_ids=["s"],
        candidate=dict(version_id="x", chunk_id="x1"),
        chunk_ids={
            "a": ["a1", "a2"],
            "b": ["b1"],
            "c": ["c1"],
            "d": ["d1"],
            "s": ["s1"],
            "x": ["x1", "x2"],
        },
        ai_status="ambiguous",
        duplicate_flags=[],
    )


def test_probe_uses_mined_chunk_and_does_not_merge_proofs():
    row = example()
    assert gate.draft_ids(row) == ["a1", "a2", "b1", "c1", "d1", "x1"]
    scores = dict(a1=1, a2=10, b1=2, c1=8, d1=0, x1=4)
    assert gate.draft_comparison(row, scores) == "candidate_above"
    assert gate.draft_comparison(row, scores | dict(b1=4)) == "tie"
    assert gate.draft_comparison(row, scores | dict(b1=5)) == "proof_above"
    assert gate.draft_comparison(row, scores | dict(d1=5)) == "proof_above"
    with pytest.raises(ValueError):
        gate.draft_comparison(row, scores | dict(s1=100))


def test_draft_denominators_and_strict_alignment():
    scores = [1, 2, 3, 4, 5, 9]
    summary = gate.draft_summary([example()], scores)
    assert summary["ambiguous"]["candidate_above"] == 1
    assert summary["likely_negative"]["n"] == 0
    for bad in (scores[:-1], scores + [1]):
        with pytest.raises(ValueError):
            gate.draft_summary([example()], bad)
    with pytest.raises(ValueError):
        gate.draft_summary([example() | dict(duplicate_flags=["d17_cosine"])], scores)


def test_sort_stable_and_score_prefix_isolated():
    pool = {"a": list(range(40)), "b": list(range(40))}
    rows = [dict(sample_id=k) for k in pool]
    scores = [0] * 39 + [10] + [0, 5] + [0] * 38
    limited = gate.order(pool, rows, scores, 25)
    assert limited["a"] == list(range(25))
    assert limited["b"][:3] == [1, 0, 2]
    assert gate.order(pool, rows, scores, 40)["a"][0] == 39
    with pytest.raises(ValueError):
        gate.order(pool, rows, scores[:-1], 40)
    pool["a"][2] = 1
    with pytest.raises(ValueError):
        gate.order(pool, rows, scores, 40)


def test_published_decision_and_paired_counts():
    report = gate.read(Path("docs/reranker_gate_d29.json"))
    dev = report["dev"]
    assert report["audit"]["confirmed"] == 0
    assert report["decision"]["reranker_gate"] == "closed"
    assert report["decision"]["E8"] == report["decision"]["E9"] == "not_run"
    assert report["budget"]["d29_cu"] == 0
    assert report["gpu"]["dev40"]["pairs"] == dev["n"] * gate.WIDTH
    assert sum(r["n"] for r in report["draft_probes"].values()) == report["audit"]["pending"]
    assert dev["pool_complete"]["25"] <= dev["pool_complete"]["40"] <= dev["n"]
    for comparison, metrics in dev["paired"].items():
        b, a = comparison.split("_vs_")
        for name in ("top5", "top10", "expanded10", "budget"):
            data = metrics[name]
            delta = dev["arms"][b][name]["complete"] - dev["arms"][a][name]["complete"]
            assert data["improved"] - data["regressed"] == delta
            assert data["delta"] == pytest.approx(delta / dev["n"])


def test_priority_queue_is_separate_from_labels():
    priority = []
    row = example()
    result = gate.draft_summary([row], [0, 2, 3, 1, 2, 2], priority=priority)
    assert result["ambiguous"]["tie"] == 1
    assert priority == [dict(number=1, sample_id="case", candidate="x1", outcome="tie")]
    assert row == example()


def test_cached_result_requires_matching_ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "OUT", tmp_path)
    gate.freeze(
        tmp_path / "probe.json", dict(start="2026-12-22T10:33:50", end="2026-12-22T10:34:08")
    )
    monkeypatch.setattr(gate, "validate", lambda report, pairs: [1.0])
    monkeypatch.setattr(gate, "load_runs", lambda: [])
    with pytest.raises(ValueError, match="ledger"):
        gate.score([("q", "text")], "probe")
