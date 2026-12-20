"""Synthetic provisions only. The label audit runs separately on the private snapshot."""

import json

import pytest

from src.ingestion.publish_corpus import DIGEST
from src.utils import check_holdout as h
from src.utils.compute_logger import check_planned_run

ROOT = "LAW_D3"


def sample(key, scenario, family, refs, **kwargs):
    return dict(
        sample_id=key,
        query_text=f"question {key}",
        scenario_group_id=scenario,
        paraphrase_family_id=family,
        required_evidence_sets=refs,
        pilot_only=False,
        split="unassigned",
        **kwargs,
    )


@pytest.mark.parametrize("suffix", ["", "_v1", "_K1_v2", "_K2_da_v5_c03"])
def test_descendants_excluded_from_training_only(suffix):
    chunks = [{"provision_id": ROOT + suffix}, {"provision_id": "LAW_D30_K1"}]
    assert h.training_pool(chunks, {ROOT}) == [chunks[1]]
    assert len(chunks) == 2


def test_alternatives_support_and_transitive_links():
    rows = [
        sample("1", "a", "x", [["other"], [ROOT + "_v1"]]),
        sample("2", "b", "x", []),
        sample("3", "b", "y", []),
        sample("4", "c", "z", [["other"]], supporting_version_ids=[ROOT + "_K1_v2"]),
        sample("5", "d", "t", [["LAW_D30_v1"]]),
    ]
    assert h.blind_only(rows, {ROOT}) == {"1", "2", "3", "4"}
    rows[2]["split"] = "dev"
    with pytest.raises(ValueError, match="Held-out"):
        h.validate_groups(rows, [], h.blind_only(rows, {ROOT}))


@pytest.mark.parametrize("field", ["scenario_group_id", "paraphrase_family_id"])
def test_pilot_and_group_exclusivity(field):
    a, b = sample("1", "x", "p", []), sample("2", "y", "q", [])
    b[field] = a[field]
    with pytest.raises(ValueError, match="pilot"):
        h.validate_groups([b], [a], set())
    a["split"] = "blind_test"
    b["split"] = "dev"
    with pytest.raises(ValueError, match="crosses"):
        h.validate_groups([a, b], [], set())


def test_exact_duplicate():
    a, b = sample("1", "a", "x", []), sample("2", "b", "y", [])
    b["query_text"] = "QUESTION 1!"
    with pytest.raises(ValueError, match="Duplicate"):
        h.validate_groups([a, b], [], set())


def test_floors_and_shortfall():
    config = json.loads(h.CONFIG.read_bytes())
    assert config["corpus_sha256"] == DIGEST
    assert len(set(config["heldout_provisions"])) == len(config["heldout_provisions"]) == 15
    assert config["split_sizes"] == dict(
        dev=120, blind_test=120, dev_adversarial=30, release_adversarial=30
    )
    assert config["blind_minimum_per_core_topic"] == 2
    rules = dict(h.quotas(config))
    assert set(h.CORE) <= rules["blind_test"]["topic"].keys()
    assert len(rules["blind_test"]["expected_action"]) == 6
    assert h.deficits([], config)["expected_action"]["escalate"] == 6
    config["minimum_per_split"]["adversarial"]["difficulty"]["hard"] = 31
    with pytest.raises(ValueError, match="minimum"):
        list(h.quotas(config))


def test_local_gpu_never_charges_colab(tmp_path):
    path = tmp_path / "ledger.csv"
    check_planned_run("local_gpu", 0, path)
    with pytest.raises(ValueError):
        check_planned_run("local_gpu", 1, path)
