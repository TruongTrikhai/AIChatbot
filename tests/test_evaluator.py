"""Artificial fixtures only. These tests do not require model weights or the private splits."""

from dataclasses import replace
import json

import pytest

from src.training import dev_generate as gen
from src.training import evaluator as ev
from src.utils import benchmark_dev as bench


def row(sid="a", action="answer", required=None):
    return dict(
        sample_id=sid,
        expected_action=action,
        scenario_group_id="group-" + sid,
        required_evidence_sets=[["x", "y"]] if required is None else required,
        supporting_version_ids=["extra"],
        query_text="Question",
        query_date="2001-01-01",
        reference_answer="secret",
        split="dev",
        conversation_turns=[],
    )


def prediction(sid, text, truncated=False, latency=1.0):
    return dict(sample_id=sid, text=text, truncated=truncated, latency_s=latency)


def mark(sid, code):
    return dict(sample_id=sid, **bench.grade(dict(review_key=sid), code))


def test_evidence_metrics_at_chunk_positions():
    r = row()
    r["acceptable_alternative_evidence_sets"] = [["a", "b", "c"]]
    ranks = ["x_v2", "a", "x", "x", "b", "c"]
    assert ev.at_k(r, ranks, 1) == dict(hit=0, all_required=0, evidence_recall=0, rr=0)
    assert ev.at_k(r, ranks, 4) == dict(hit=1, all_required=0, evidence_recall=0.5, rr=0.5)
    assert ev.at_k(r, ranks, 5)["evidence_recall"] == pytest.approx(2 / 3)
    assert ev.at_k(r, ranks, 6)["all_required"] == 1


def test_retrieval_denominator_empty_ranking_and_support():
    rows = [row(), row("b"), row("c", "clarify", [])]
    scores = ev.retrieval(rows, {"a": ["extra", "x", "x"], "b": []})
    assert (scores["n"], scores["excluded"]) == (2, 1)
    assert scores["hit@1"] == scores["all_required@10"] == 0
    assert scores["hit@5"] == 0.5 and scores["evidence_recall@5"] == 0.25
    assert scores["mrr@10"] == 0.25
    assert ev.at_k(rows[-1], ["extra"], 10) is None
    assert ev.retrieval(rows[-1:], {})["hit@10"] is None


@pytest.mark.parametrize("rankings", [{}, {"a": [], "unknown": []}, {"a": "x"}])
def test_retrieval_requires_one_ranking_per_eligible_sample(rankings):
    with pytest.raises(ValueError):
        ev.retrieval([row()], rankings)


@pytest.mark.parametrize("bad", [0, -1, 1.5, True])
def test_invalid_cutoff(bad):
    with pytest.raises(ValueError):
        ev.at_k(row(), [], bad)


@pytest.mark.parametrize("bad", [[[]], [["x", "x"]], [[""]], ["x"]])
def test_invalid_evidence_list(bad):
    with pytest.raises(ValueError):
        ev.at_k(row(required=bad), [], 10)


@pytest.mark.parametrize(
    "text,predicted,body",
    [
        (" **Answer**: x", "answer", "x"),
        ("CALCULATE\n5", "calculate", "5"),
        ("answering x", "invalid", "answering x"),
        ("x answer", "invalid", "x answer"),
        ("abstain", "abstain", ""),
        ("out_of_scope. x", "out_of_scope", "x"),
    ],
)
def test_action_only_at_start(text, predicted, body):
    assert ev.parse(text) == (predicted, body)


def test_coverage_content_and_success_are_distinct():
    rows = [row(), row("b", "clarify", []), row("c", "calculate"), row("d", "abstain", [])]
    preds = [
        prediction("a", "missing action"),
        prediction("b", "clarify ask"),
        prediction("c", "calculate 3", True),
        prediction("d", "abstain wrong"),
    ]
    reviews = [mark("a", "A"), mark("b", "C"), mark("c", "A"), mark("d", "H")]
    items = ev.assess(rows, preds[::-1], reviews)
    s = ev.summarize(items)
    assert s["invalid"] == s["truncated"] == 1
    assert s["answer_coverage"] == 0.75 and s["answerable_coverage"] == 1
    assert s["answer_correctness"] == pytest.approx(1 / 3)
    assert s["answer_risk"] == pytest.approx(2 / 3)
    assert s["action_accuracy"] == 0.75 and s["overall_success"] == 0.25
    assert s["by_action"]["clarify"]["successes"] == 1


def test_refuse_everything():
    rows = [row(), row("b", "abstain", [])]
    items = ev.assess(
        rows, [prediction(k, "abstain no") for k in "ab"], [mark("a", "N"), mark("b", "C")]
    )
    s = ev.summarize(items)
    assert s["answer_coverage"] == 0 and s["answer_correctness"] is None
    assert s["false_refusal_rate"] == 1 and s["overall_success"] == 0.5
    assert s["by_action"]["abstain"]["precision"] == 0.5
    assert s["by_action"]["abstain"]["recall"] == 1
    assert ev.paired_bootstrap(items, items, draws=10)["answer_correctness"]["ci95"] is None


def test_paired_bootstrap_draws_whole_unequal_groups():
    # Paired gains and losses within the same group must always cancel.
    base = ev.Outcome("a", "g", "answer", "answer", False, True, 1.0, False)
    left = [
        base,
        replace(base, sample_id="b", correct=True),
        replace(base, sample_id="c", group="h"),
    ]
    right = [replace(left[1], correct=False), replace(left[0], correct=True), left[2]]
    report = ev.paired_bootstrap(left, right, draws=100)
    assert report["groups"] == 2 and report["overall_success"]["ci95"] == [0.0, 0.0]
    right[2] = replace(right[2], correct=True)
    diff = ev.paired_bootstrap(left, right, draws=500)
    assert diff["overall_success"]["delta"] == pytest.approx(1 / 3)
    assert diff["overall_success"]["ci95"] == [0.0, 1.0]
    assert ev.paired_bootstrap(left, right, draws=500) == diff


def test_reject_bad_pairs_or_reviews():
    p = prediction("a", "answer x")
    g = mark("a", "A")
    for preds, grades in [
        ([p, p], [g]),
        ([p], []),
        ([p], [mark("a", "C")]),
        ([prediction("a", "answer")], [g]),
        ([p], [dict(g, correct=1)]),
    ]:
        with pytest.raises(ValueError):
            ev.assess([row()], preds, grades)
    items = ev.assess([row()], [p], [g])
    for other in [
        [],
        items * 2,
        [replace(items[0], group="other")],
        [replace(items[0], expected="abstain")],
    ]:
        with pytest.raises(ValueError):
            ev.paired_bootstrap(items, other)


@pytest.mark.parametrize("bad", [[], [-1], [float("nan")], [float("inf")]])
def test_request_percentiles(bad):
    assert ev.latency([0, 10, 20]) == dict(p50_s=10.0, p95_s=19.0)
    with pytest.raises(ValueError):
        ev.latency(bad)


def chunk(vid, start=0):
    return dict(
        version_id=vid,
        start=start,
        end=start + 1,
        doc_number="doc",
        hierarchy_path=["section"],
        valid_from="2000-01-01",
        valid_to=None,
        verbatim_text=str(start),
        embedding_text="secret",
    )


def test_oracle_only_exposes_verbatim_context():
    r = row()
    blank = row("b", "abstain", [])
    records = bench.requests([r, blank], [chunk("x", 1), chunk("x"), chunk("y"), chunk("extra")])
    assert records[1] == records[3] and records[0]["can_cu"] == records[1]["can_cu"] == []
    assert [x["trich_dan"] for x in records[2]["can_cu"]] == ["0", "01", "0"]
    assert "secret" not in json.dumps(gen.messages(records[2]))
    assert set(records[2]) == {"cau_hoi", "ngay_hoi", "can_cu"}
    for bad in [[], [chunk("x"), chunk("x", 2), chunk("y"), chunk("extra")]]:
        with pytest.raises(ValueError):
            bench.requests([r], bad)
    with pytest.raises(ValueError):
        bench.requests([dict(blank, split="other")], [])


def test_recorded_review_batch_is_stable(tmp_path):
    bench.write(tmp_path / "review_queue.json", [dict(review_key=k) for k in "ab"])
    for marks in ("A", "AZ", ""):
        with pytest.raises(ValueError):
            bench.save_marks(tmp_path, marks, "test")
        assert not bench.load_reviews(tmp_path)
    bench.save_marks(tmp_path, "AP", "test")
    assert not bench.load_reviews(tmp_path)["b"]["correct"]
    with pytest.raises(ValueError):
        bench.save_marks(tmp_path, "AA", "test")


def test_local_report_rejects_changed_data_and_has_no_raw_output(tmp_path, monkeypatch):
    rows = [
        dict(
            row(),
            evidence_cardinality="multi",
            topic="t",
            difficulty="easy",
            temporal_regime="current",
        ),
        dict(
            row("b", "abstain", []),
            evidence_cardinality="none",
            topic="t",
            difficulty="easy",
            temporal_regime="current",
        ),
    ]
    records = bench.requests(rows, [chunk("x"), chunk("y"), chunk("extra")])
    monkeypatch.setattr(bench, "ROOT", tmp_path)
    monkeypatch.setattr(bench, "payload", lambda: (rows, records))
    folder = tmp_path / "local"
    bench.write(
        folder / "run.json", dict(protocol=gen.protocol(), payload_sha256=gen.fingerprint(records))
    )
    bench.write(
        tmp_path / "bm25.json",
        dict(
            input_sha256=gen.fingerprint(rows),
            rankings={"a": ["x"]},
            times=[0.02],
            tokenizer="whitespace",
        ),
    )
    with pytest.raises(ValueError, match="Incomplete run"):
        bench.report()
    for i, record in enumerate(records):
        bench.write(
            folder / f"{i:03}.json",
            dict(
                index=i,
                input_sha256=gen.fingerprint(record),
                text=("answer private" if i == 2 else "abstain private"),
                truncated=False,
                latency_s=1,
                prompt_tokens=8,
                output_tokens=2,
                start="2026-01-01T00:00:01+00:00",
                end="2026-01-01T00:00:02+00:00",
            ),
        )
    with pytest.raises(ValueError, match="Incomplete or stale"):
        bench.report()
    queue = bench.pending()
    assert len(queue) == 3
    grades = "".join(
        "C" if r["target"] == "abstain" else "A" if r["output"].startswith("answer") else "N"
        for r in queue
    )
    bench.write(tmp_path / "review_queue.json", queue)
    bench.save_marks(tmp_path, grades, "test")
    stats = bench.report()
    assert stats["paired"]["overall_success"]["delta"] == 0.5
    assert stats["diagnostics"]["no_evidence"]["identical_outputs"] == 1
    assert stats["diagnostics"]["bm25_partial"]["gains"] == 1
    assert stats["bm25_by_cardinality"]["multi"]["evidence_recall@10"] == 0.5
    assert "private" not in json.dumps(stats) and "secret" not in json.dumps(stats)
    assert len(json.loads((tmp_path / "Oracle_scored.json").read_bytes())) == 2
    rows[0]["reference_answer"] = "changed label"
    with pytest.raises(ValueError, match="Incomplete or stale"):
        bench.report()
    records[0]["cau_hoi"] = "changed input"
    with pytest.raises(ValueError, match="Generation inputs changed"):
        bench.report()


def test_resume_requires_weights_metadata_and_matching_inputs(tmp_path, monkeypatch):
    records = [{"question": "synthetic"}]
    folder = tmp_path / "local"
    for i in (1, 2):
        (tmp_path / f"qwen2.5-7b-instruct-q4_k_m-0000{i}-of-00002.gguf").write_bytes(b"test")
    with pytest.raises(ValueError, match="weights"):
        gen.generate(records, folder, tmp_path)
    monkeypatch.setattr(gen, "HASHES", (gen.hashlib.sha256(b"test").hexdigest(),) * 2)
    path = folder / "000.json"
    bench.write(path, dict(index=0, input_sha256="wrong"))
    with pytest.raises(ValueError, match="Untracked"):
        gen.generate(records, folder, tmp_path)
    bench.write(
        folder / "run.json", dict(protocol=gen.protocol(), payload_sha256=gen.fingerprint(records))
    )
    with pytest.raises(ValueError, match="Existing prediction"):
        gen.generate(records, folder, tmp_path)
    bench.write(path, dict(index=0, input_sha256=gen.fingerprint(records[0])))
    gen.generate(records, folder, tmp_path)
    with pytest.raises(ValueError, match="Protocol"):
        gen.generate([{"question": "changed"}], folder, tmp_path)
