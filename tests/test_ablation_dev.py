"""Public fixtures only. Exercise the offline controls without a local model or corpus."""

from collections import Counter
from datetime import date

import pytest

from src.rag import bm25
from src.training import retrieval_controls as controls
from src.utils import ablation_dev as ab


def row(vid, body, doc="one", start="2020-01-01", end=None):
    return dict(
        chunk_id=vid + "-c",
        version_id=vid,
        doc_number=doc,
        valid_from=start,
        valid_to=end,
        embedding_text=body,
        verbatim_text=body,
    )


def test_fixed_windows_preserve_every_character_and_stop_at_date_and_doc():
    rows = [
        row("a", "abc "),
        row("b", "de fg"),
        row("c", "h", start="2021-01-01"),
        row("d", "i", doc="two", start="2021-01-01"),
    ]
    fixed = controls.segment(rows, 5)
    assert [x.text for x in fixed] == ["abc d", "e fg", "h", "i"]
    assert fixed[0].shares == {"a": 3, "b": 1}
    assert controls.totals(fixed) == controls.totals(controls.segment(rows))
    with pytest.raises(ValueError):
        controls.segment(rows, 0)


def test_do_not_pool_alternatives_or_give_full_credit_for_partial_overlap():
    r = dict(required_evidence_sets=[["a", "b"]], acceptable_alternative_evidence_sets=[["c", "d"]])
    sizes = Counter(a=4, b=4, c=8, d=4)
    score = controls.score_shares(r, Counter(a=4, c=4, d=3), sizes)
    assert score == dict(
        evidence_recall=0.5, all_required=0, character_recall=0.625, overlap_recall=1, hit=1
    )
    assert controls.score_shares(r, Counter(c=8, d=4), sizes)["all_required"] == 1
    with pytest.raises(ValueError):
        controls.score_shares(r, Counter(c=9), sizes)


def test_partition_keeps_partial_versions_and_nonoverlapping_pieces():
    pieces = controls.segment([row("a", "123456789"), row("b", "abc")], 4)
    sizes = controls.totals(pieces)
    r = dict(required_evidence_sets=[["a"]])
    for count in (1, 2):
        score = controls.score_shares(r, controls.totals(pieces[:count]), sizes)
        assert score["evidence_recall"] == 0 and score["character_recall"] == pytest.approx(
            4 * count / 9
        )
    assert controls.score_shares(r, sizes, sizes)["all_required"] == 1


def test_filtered_and_undated_control_agree_on_eligible_corpus(tmp_path, monkeypatch):
    rows = [row("a", "lương tháng"), row("b", "nghỉ việc"), row("c", "tiền lương")]
    path = bm25.build(rows, "whitespace", root=tmp_path)
    q = "lương"
    expected = bm25.search(q, date(2024, 1, 1), "whitespace", root=tmp_path)
    monkeypatch.setattr(bm25, "index_path", lambda variant: path)
    assert controls.undated_lexical([q], "whitespace", 10)[q] == expected
    index = controls.LexicalControl(controls.segment(rows))
    assert [next(iter(p.shares)) for p in index.search([q], date(2024, 1, 1))] == [
        v for _, v, _ in expected
    ]


def test_expires_before_top_k_and_deduplicates_queries():
    rows = [row("a", "lương", end="2024-01-01"), row("b", "mức lương trả hàng tháng")]
    index = controls.LexicalControl(controls.segment(rows))
    assert "a" in index.search(["lương"], date(2023, 12, 31), limit=1)[0].shares
    hits = index.search(["lương", "lương"], date(2024, 1, 1), limit=1)
    assert len(hits) == 1 and "b" in hits[0].shares


def test_budget_includes_separators_and_stops_before_partial_piece():
    for budget, expected in [(0, 0), (3, 1), (7, 1), (8, 2), (10, 2), (11, 3)]:
        n, context = controls.pack(["abc", "def", "x"], len, budget)
        assert n == expected and len(context) <= budget


def test_paired_bootstrap_clusters_keep_question_weights():
    rows = [dict(scenario_group_id=g) for g in ("a", "a", "b")]
    result = controls.paired(rows, [0, 0, 1], [1, 1, 0], draws=500)
    assert result["delta"] == pytest.approx(1 / 3)
    assert result["ci95"] == [-1, 1] and result["groups"] == 2
    assert (result["improved"], result["regressed"]) == (2, 1)
    assert controls.paired(rows, [0] * 3, [0] * 3)["ci95"] == [0, 0]
    with pytest.raises(ValueError):
        controls.paired(rows, [0], [1])


def test_selection_prioritizes_complete_sets_and_smaller_depth_on_ties():
    rows = [dict(sample_id="q", required_evidence_sets=[["a", "b"]])]
    chunks = {k: {"version_id": k} for k in "abc"}
    partial = {"q": [[("a", "a", 9), ("c", "c", 8)]]}
    full = {"q": [[("c", "c", 9), ("a", "a", 8), ("b", "b", 7)]]}
    results = {name: partial for name in (*bm25.VARIANTS, "dense")}
    results["ngrams"] = full
    best, winner, hybrid, _, _, grid = ab.select(rows, results, chunks)
    assert best == "ngrams" and winner["depth"] == min(ab.DEPTHS)
    assert len(grid) == len(ab.DEPTHS) * len(ab.RRF)
    assert len(set(hybrid["q"])) == 3


def test_cv_groups_do_not_leak_and_oof_covers_all_rows():
    rows = [
        dict(scenario_group_id=str(i // 2), sample_id=str(i), required_evidence_sets=[["a"]])
        for i in range(10)
    ]
    results = {
        name: {r["sample_id"]: [[("a", "a", 1)]] for r in rows}
        for name in (*bm25.VARIANTS, "dense")
    }
    cv = ab.cross_validate(rows, results, {"a": {"version_id": "a"}})
    assert [fold["n"] for fold in cv["folds"]] == [2] * 5
    assert cv["held_out"]["all_required@10"] == 1


def test_selection_matches_index_and_production_defaults():
    import json
    from configs.settings import settings, D13_RETRIEVAL
    from src.training.eval_data import checked_manifest

    report = json.loads((settings.paths.docs / "ablation_d23.json").read_bytes())
    cfg = settings.retrieval
    assert report["dev_sha256"] == checked_manifest()["splits"]["dev"]["sha256"]
    assert report["tokenizer_config"] == json.loads(
        bm25.configuration(cfg.bm25_tokenizer, bm25.DIGEST)
    )
    assert report["index"] == bm25.index_path(cfg.bm25_tokenizer).name
    winner = max(report["grid"], key=lambda x: ab.preference(x["metrics"]))
    assert cfg.rrf_k == report["rrf_k"] == winner["k"]
    assert cfg.top_k_bm25 == cfg.top_k_dense == report["depth"] == winner["depth"]
    assert cfg.top_k_fused == report["pool"]
    assert cfg.top_k_rerank == report["parameters"]["seed_k"]
    assert (D13_RETRIEVAL.top_k_bm25, D13_RETRIEVAL.top_k_dense, D13_RETRIEVAL.rrf_k) == (
        20,
        20,
        60,
    )


def test_public_report_contains_aggregates_only():
    import json
    from configs.settings import settings

    report = json.loads((settings.paths.docs / "ablation_d23.json").read_bytes())
    for key in (
        "query_text",
        "reference_answer",
        "sample_id",
        "required_evidence_sets",
        "scenario_group_id",
        "rankings",
        "logits",
    ):
        assert key not in json.dumps(report)
    assert report["cases"]["included"] + report["cases"]["excluded"] == 120
    assert report["temporal"]["all"]["on"]["valid_lists"] == report["cases"]["included"]
    assert all(
        a["peak"] <= report["parameters"]["budget"]
        for section in ("chunking", "expansion")
        for a in report[section].values()
    )


def test_full_budget_compares_all_admitted_pieces_without_changing_seed_order(monkeypatch):
    monkeypatch.setattr(ab, "BUDGET", 6)
    chunks = {v: row(v, "ab") for v in "abc"}
    cases = [dict(sample_id="one", required_evidence_sets=[["b", "c"]], scenario_group_id="g")]
    baseline = {"one": ["a", "b", "c"]}
    result = ab.budget_control(cases, chunks, baseline, {"one": ["b", "c"]}, len)
    assert result["peak"] == 6 and result["mean_pieces"] == 2
    assert result["multi"]["all_required"] == 0
    assert result["expanded_minus_e4"]["improved"] == 1
    assert baseline["one"] == ["a", "b", "c"]
