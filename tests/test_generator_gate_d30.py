import json

import pytest

from src.utils import generator_gate_d30 as gate


def example():
    rows = [
        dict(
            sample_id="answer",
            query_text="first",
            query_date="2026-12-22",
            required_evidence_sets=[["active"]],
            expected_action="answer",
            reference_answer="reference",
        ),
        dict(
            sample_id="clarify",
            query_text="second",
            query_date="2026-12-22",
            required_evidence_sets=[],
            expected_action="clarify",
            reference_answer="ask",
        ),
    ]
    shared = dict(ngay_hoi="2026-12-22", cau_hoi="second", can_cu=[])
    arms = {
        k: [dict(ngay_hoi="2026-12-22", cau_hoi="first", can_cu=[k]), dict(shared)]
        for k in gate.ARMS
    }
    return rows, arms


def prediction(i, record):
    return dict(
        index=i,
        input_sha256=gate.fp(record),
        text="answer\nexample",
        truncated=False,
        output_tokens=4,
        prompt_tokens=150,
        latency_s=1.0,
    )


def test_only_identical_requests_share_the_same_result():
    rows, arms = example()
    packed, indices = gate.combine(rows, arms)
    assert len(packed) == 3
    assert indices == dict(best=[0, 2], oracle=[1, 2])
    assert all("expected_action" not in r and "reference_answer" not in r for r in packed)


@pytest.mark.parametrize(
    "extra",
    [
        {"expected_action": "answer"},
        {"cau_hoi": "wrong"},
        {"ngay_hoi": "other"},
        {"can_cu": []},
    ],
)
def test_cannot_copy_labels_or_change_record(extra):
    rows, arms = example()
    arms["oracle"][0].update(extra)
    with pytest.raises(ValueError):
        gate.combine(rows, arms)


def test_output_lock_rejects_mutation_or_missing_request(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "OUT", tmp_path)
    monkeypatch.setattr(gate, "RUN", tmp_path)
    packed, indices = gate.combine(*example())
    manifest = dict(indices=indices)
    gate.freeze(tmp_path / "run.json", dict(protocol=gate.PROTOCOL, payload_sha256=gate.fp(packed)))
    for i, item in enumerate(packed[:2]):
        gate.freeze(tmp_path / f"{i:03}.json", prediction(i, item))
    with pytest.raises(ValueError, match="Incomplete"):
        gate.predictions(packed, manifest)
    raw, partial = gate.predictions(packed, manifest, partial=True)
    assert len(raw) == 2 and partial["oracle"][1] is None
    gate.freeze(tmp_path / "002.json", prediction(2, packed[2]))
    raw, paired = gate.predictions(packed, manifest)
    assert paired["best"][1] == paired["oracle"][1] and paired["oracle"][1]["index"] == 1
    assert raw[2]["index"] == 2
    (tmp_path / "000.json").write_text(json.dumps(raw[0] | {"text": "different"}))
    with pytest.raises(ValueError):
        gate.predictions(packed, manifest)


@pytest.mark.parametrize(
    "patch",
    [
        dict(index=1),
        dict(input_sha256="wrong"),
        dict(truncated=1),
        dict(prompt_tokens=4096),
        dict(output_tokens=193),
        dict(latency_s=-1),
    ],
)
def test_invalid_generated_record(patch):
    item = dict(prompt="test")
    with pytest.raises(ValueError):
        gate.check_prediction(prediction(0, item) | patch, 0, item)


def test_reuse_exact_hashes_only_and_force_disagreements_to_review():
    rows, arms = example()
    mapped = {
        arm: [prediction(i, r) for i, r in enumerate(records)] for arm, records in arms.items()
    }
    old = {
        arm: {
            row["sample_id"]: dict(
                input_sha256=pred["input_sha256"],
                output_sha256=gate.d25.output_hash(pred),
                mark="A",
            )
            for row, pred in zip(rows, items, strict=True)
        }
        for arm, items in mapped.items()
    }
    keys, reused, pending = gate.decisions(rows, mapped, old)
    assert len(reused) == 2 and len(pending) == 1
    assert keys["best"]["clarify"] == keys["oracle"]["clarify"]
    assert all("sample_id" not in item and "arm" not in item for item in pending.values())
    mapped["best"][0]["truncated"] = True
    assert len(gate.decisions(rows, mapped, old)[1]) == 1
    old["oracle"]["answer"]["mark"] = "W"
    assert gate.decisions(rows, mapped, old)[1] == {}


def test_review_is_immutable(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "OUT", tmp_path)
    gate.review("a" * 64, "P")
    assert gate.checked_grades(tmp_path / "reviews") == {"a" * 64: "P"}
    with pytest.raises(ValueError):
        gate.review("a" * 64, "A")
    with pytest.raises(ValueError):
        gate.review("../x", "C")


def test_final_needs_exact_recheck_set(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "OUT", tmp_path)
    first, second = "a" * 64, "b" * 64
    fresh, reused = {first: "A"}, {second: "A"}
    with pytest.raises(ValueError, match="second pass"):
        gate.rechecked_grades(reused, fresh)
    gate.review(second, "W", second=True)
    assert gate.rechecked_grades(reused, fresh) == {first: "A", second: "W"}
    gate.review(first, "P", second=True)
    with pytest.raises(ValueError, match="second pass"):
        gate.rechecked_grades(reused, fresh)


def test_published_gate_uses_all_new_ratings_and_frozen_inputs():
    report = gate.read(gate.Path("docs/generator_gate_d30.json"))
    spec = gate.read(gate.PIN)
    assert report["gate_b"] == "closed" and spec == report["frozen_selection"]
    assert spec["ablation"] == {arm: "not_run" for arm in ("E7", "E8", "E9")}
    assert report["retrieval_replay"]["pin_sha256"] == gate.fp(spec)
    assert report["retrieval_replay"]["matched"] == report["context"]["required"] == 93
    assert report["review"]["fresh"] == report["runtime"]["unique_requests"] == 213
    assert report["review"]["exact_reuse"] == report["runtime"]["cu_used"] == 0
    assert report["runtime"]["shared_requests"] == 27
    assert report["runtime"]["prompt_budget"]["over_limit"] == 0
    assert report["subsets"]["no_evidence"]["best"] == report["subsets"]["no_evidence"]["oracle"]
    for arm in gate.ARMS:
        m = report["arms"][arm]
        assert m["n"] == 120 and m["truncated"] == 0
        assert m["successes"] == sum(x["successes"] for x in m["by_action"].values())
        assert m["successes"] == sum(
            report["subsets"][s][arm]["successes"]
            for s in ("complete", "incomplete", "no_evidence")
        )
        f = m["failure_breakdown"]
        assert (
            m["n"] == m["successes"] + f["invalid_action"] + f["wrong_action"] + f["content_error"]
        )
    for field in ("sample_id", "reference_answer", "query_text", "cau_hoi", "system"):
        assert f'"{field}"' not in json.dumps(report)
