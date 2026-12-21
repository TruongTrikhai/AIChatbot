from collections import Counter
from copy import deepcopy
import json

import numpy as np
import pytest

from src.utils import split_audit
from src.utils.check_holdout import blind_only
from src.utils.split_audit import digest, inspect_pairs, key
from src.utils.split_eval import (
    allocate,
    check_calculations,
    check_reviews,
    merge_links,
    similarities,
)

CFG = {
    "split_sizes": {"dev": 3, "blind_test": 3, "dev_adversarial": 1, "release_adversarial": 1},
    "minimum_per_split": {"standard": {"topic": {"x": 1, "y": 1}}},
}
FIXED = {"6": "dev_adversarial", "7": "release_adversarial"}


def dataset():
    return [
        dict(
            sample_id=str(i),
            scenario_group_id=f"s{i}",
            paraphrase_family_id=f"p{i}",
            query_text=f"Fictional case {i}",
            topic="xy"[i % 2],
            required_evidence_sets=[],
            supporting_version_ids=[],
        )
        for i in range(8)
    ]


def link(*ids, field="scenario_group_id"):
    return dict(field=field, ids=ids, reason="same setting")


def test_unicode_and_punctuation_including_compatibility_forms():
    assert key("  LƯƠNG, １２?") == key("lương 12")
    assert key("a 10") != key("a 11")


def test_number_mask_and_semantic_signals_are_independent():
    data = dataset()[:3]
    data[2]["query_text"] = "A wholly different formulation"
    ext = [dict(query_text="Fictional CASE 0!")]
    _, flags = inspect_pairs(data, ext, np.array([[1.0, 0], [0, 1], [1.0, 0], [0, 1]]))
    signals = {(x["i"], x["j"]): x["signals"] for x in flags}
    assert signals[0, 1] == ["masked_chars"]
    assert signals[0, 2] == ["cosine"]
    assert "exact" in signals[0, 3]


def test_bridging_family_over_both_keys_and_fixed_holdout():
    rows = dataset()
    grouped = merge_links(rows, [link("0", "1"), link("1", "2", field="paraphrase_family_id")])
    grouped[2]["supporting_version_ids"] = ["TEST_D1_K2_v1"]
    reserve = blind_only(grouped, {"TEST_D1"})
    assert reserve == {"0", "1", "2"}
    output = allocate(grouped, reserve, FIXED, CFG, attempts=30)
    assert rows[1]["scenario_group_id"] == "s1"
    assert all(x["split"] == "blind_test" for x in output[:3])
    assert Counter(r["split"] for r in output) == Counter(CFG["split_sizes"])


def test_reproducible_under_input_permutation():
    rows = dataset()
    a = allocate(rows, {"1"}, FIXED, CFG, attempts=50)
    b = allocate(rows[::-1], {"1"}, FIXED, CFG, attempts=50)
    assert a == b
    for name in ("dev", "blind_test"):
        assert {r["topic"] for r in a if r["split"] == name} == {"x", "y"}


@pytest.mark.parametrize("ids", [("0", "6"), ("6", "7"), ("0", "1", "2", "3")])
def test_never_split_oversize_or_conflicting_components(ids):
    with pytest.raises(ValueError):
        allocate(merge_links(dataset(), [link(*ids)]), set(), FIXED, CFG, attempts=15)


def test_impossible_stratum_and_invalid_fixed_ids():
    with pytest.raises(ValueError):
        allocate([dict(r, topic="x") for r in dataset()], set(), FIXED, CFG)
    for reserved in ({"7"}, {"999"}, {"1", "2", "3", "4"}):
        with pytest.raises(ValueError):
            allocate(dataset(), reserved, FIXED, CFG)


def test_stale_link_or_review_cannot_be_applied():
    rows = dataset()
    with pytest.raises(ValueError):
        merge_links(rows, [link("3", "1000")])
    review = dict(ids=["1", "2"], reason="same", reviewer="tester", decision="together")
    flags = [dict(i=1, j=2, signals=["cosine"])]
    for log in ([], [review], [review, review]):
        with pytest.raises(ValueError):
            check_reviews(rows, rows, [], [], flags, log)
    merged = merge_links(rows, [link("1", "2")])
    assert check_reviews(rows, merged, [], [], flags, [review]) == {"together": 1}
    with pytest.raises(ValueError):
        check_reviews(rows, merged, [], [], [], [review])


@pytest.mark.parametrize(
    "signal,decision", [("exact", "distinct"), ("cosine", "together"), ("cosine", "quarantine")]
)
def test_external_overlap_cannot_be_waived_or_grouped(signal, decision):
    rows = dataset()
    flag = dict(i=0, j=8, signals=[signal])
    review = dict(ids=["0", "pilot"], reason="review", reviewer="tester", decision=decision)
    with pytest.raises(ValueError):
        check_reviews(rows, rows, [dict(sample_id="pilot")], [], [flag], [review])


def test_quarantine_requires_actual_removal():
    rows = dataset()
    flag = dict(i=0, j=1, signals=["exact"])
    review = dict(ids=["0", "1"], reason="removed", reviewer="tester", decision="quarantine")
    assert check_reviews(rows, rows[1:], [], [flag], [], [review]) == {"quarantine": 1}


def test_similarity_reports_all_pairs_without_counting_diagonal():
    rows = dataset()
    allocated = allocate(rows, set(), FIXED, CFG, attempts=40)
    stats = similarities(np.eye(10), rows, allocated[::-1], 1)
    assert stats["all"]["n"] == 28 and stats["all"]["max"] == 0
    assert stats["cross"]["n"] == 22
    assert stats["dev_vs_blind_test"]["n"] == 9
    assert stats["pilot"]["n"] == stats["public"]["n"] == 8
    assert stats["dev_adversarial_vs_release_adversarial"]["n"] == 1


def test_embedding_cache_detects_reordered_questions_and_corruption(tmp_path, monkeypatch):
    monkeypatch.setattr(split_audit, "WORK", tmp_path)
    rows = dataset()
    vectors = np.eye(8, 1024, dtype=np.float32)
    meta = dict(
        model=split_audit.MODEL,
        input_hash=digest([x["query_text"] for x in rows]),
        sha256=split_audit.hashlib.sha256(vectors.tobytes()).hexdigest(),
    )
    (tmp_path / "encoder.json").write_text(json.dumps(meta), "utf8")
    np.save(tmp_path / "vectors.npy", vectors)
    assert np.array_equal(split_audit.read_vectors(rows), vectors)
    with pytest.raises(ValueError):
        split_audit.read_vectors(rows[::-1])
    np.save(tmp_path / "vectors.npy", vectors[::-1])
    with pytest.raises(ValueError):
        split_audit.read_vectors(rows)


@pytest.mark.parametrize(
    "rule,values,unit,answer",
    [
        (
            "piece_daytime_ot",
            dict(night=False, day_type="ordinary", extra_units="4", unit_price="30"),
            "VND",
            "180",
        ),
        (
            "full_year_seniority",
            dict(category="hazardous", credited_months="12", completed_years="15"),
            "day",
            "17",
        ),
    ],
)
def test_arithmetic_is_recomputed(rule, values, unit, answer):
    row = dict(
        expected_action="calculate",
        required_evidence_sets=[["fixture"]],
        expected_calculation=dict(
            rule_id=rule, inputs=values, unit=unit, rule_version="draft-1", expected_result=answer
        ),
    )
    check_calculations([row])
    broken = deepcopy(row)
    broken["expected_calculation"]["expected_result"] = "0"
    with pytest.raises(ValueError):
        check_calculations([broken])


def test_swapping_split_files_is_detected_even_with_original_membership(tmp_path):
    from src.utils.split_eval import read_splits

    sizes = {"dev": 1, "blind_test": 1}
    for name in sizes:
        other = next(k for k in sizes if k != name)
        (tmp_path / f"{name}.jsonl").write_text(
            json.dumps(dict(split=other, sample_id=other)), "utf8"
        )
    with pytest.raises(ValueError, match="Misplaced"):
        read_splits(tmp_path, sizes)
