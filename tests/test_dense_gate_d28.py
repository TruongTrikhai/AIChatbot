from pathlib import Path

import pytest

from src.utils import dense_gate_d28 as gate


def arms():
    return dict(
        lex_all=["a"],
        dense_all=["c"],
        dense_80=["c", "b"],
        dense_160=["c", "b", "d"],
        E3=["a", "c"],
        E4=["c", "a"],
        fusion_80=["a", "c"],
        fusion_160=["a", "c"],
        expanded=["c", "d"],
    )


def test_union_does_not_mix_alternative_proofs():
    row = dict(
        required_evidence_sets=[["a", "b"]], acceptable_alternative_evidence_sets=[["c", "d"]]
    )
    score = gate.coverage(row, arms())
    assert score["union"] == score["E3"] == score["E4"] == 0
    assert score["expanded_10"] == score["union_80"] == 1
    assert score["dense_80"] == 0 and score["dense_160"] == 1
    assert score["fusion_160"] == 0


def test_cutoff_preserves_chunk_positions_and_proofs():
    branch = arms()
    branch["expanded"] = ["a"] * 10 + ["c"]
    score = gate.coverage(dict(required_evidence_sets=[["a", "c"]]), branch)
    assert score["lex_all"] == score["dense_all"] == 0
    assert score["E3"] == score["union"] == score["expanded"] == 1
    assert score["expanded_10"] == 0


def test_rerank_cannot_silently_drop_a_candidate():
    with pytest.raises(ValueError, match="candidate pool"):
        gate.coverage(dict(required_evidence_sets=[["c"]]), arms() | dict(E4=["c"]))


def test_no_reuse_of_draft_decision_after_human_review(tmp_path, monkeypatch):
    monkeypatch.setattr(gate.mining, "WORK", tmp_path)
    (tmp_path / "review_d27.json").write_text("{}")
    with pytest.raises(ValueError, match="reassess"):
        gate.audit_draft()


def test_published_snapshot_balances_and_gate_stays_closed():
    report = gate.read(Path("docs/dense_gate_d28.json"))
    audit = gate.read(Path("docs/false_negative_audit.json"))
    assert report["audit"]["sheet_sha256"] == audit["sheet_sha256"]
    assert report["audit"]["confirmed"] == 0 and not report["audit"]["audit_passed"]
    assert report["decision"]["embedding_gate"] == "closed"
    assert report["decision"]["fine_tune"] == "skipped"
    assert report["budget"]["d28_cu"] == 0
    data = report["dev"]
    n = data["n"]
    counts = data["full_sets"]
    assert n == sum(data["source_coverage"].values()) == 93
    assert sum(data["pool_misses"].values()) == n - counts["E3"]
    assert sum(data["union_miss_recovery"].values()) == n - counts["union"]
    assert sum(data["missing_after_expansion_10"].values()) == n - counts["expanded_10"]
    for arm, count in counts.items():
        assert sum(v[arm] for v in data["by_cardinality"].values()) == count
    for depth in (80, 160):
        paired = data["paired"][f"depth_{depth}_vs_40_pool"]
        assert paired["improved"] - paired["regressed"] == counts[f"fusion_{depth}"] - counts["E3"]
