from collections import Counter
from copy import deepcopy

import numpy as np
import pytest

from src.training import retriever_mining as m
from src.utils.check_holdout import CORE, is_heldout


def test_seeds_and_review_coverage():
    seeds = m.table(m.SEEDS)
    assert Counter(r["topic"] for r in seeds) == {t: 10 for t in CORE}
    assert len({m.key(r["query"]) for r in seeds}) == 60
    roots = m.read(m.CONFIG)["heldout_provisions"]
    for r in seeds:
        for field in ("required", "alternatives", "support"):
            for code in r[field].replace("|", ",").split(","):
                if code != "-":
                    pid = m.SOURCES[code[0]] + "_D" + code[1:].replace(".", "_K")
                    assert not is_heldout(pid, roots)
    wanted = {"d27-" + s["group"] for s in seeds}
    for row in m.read(m.Path("configs/retriever_review_d27.json")):
        assert set(row["decisions"]) == wanted
        wanted = {
            k for k, (status, _) in row["decisions"].items() if status in {"support", "alternative"}
        }
    assert not wanted


def example():
    seed = dict(
        topic="leave",
        group="a",
        query="test",
        required="L1.1,L1.2",
        alternatives="L2|L3",
        support="L4",
    )
    active = {"45-2019-QH14_D" + k: "X_D" + k + "_v1" for k in ("1_K1", "1_K2", "2", "3", "4")}
    r = m.resolve(seed, active)
    r.update(
        candidate=dict(version_id="X_D6_v1", rank=2, rrf=0.01),
        ai_status="likely_negative",
        duplicate_flags=[],
    )
    q = dict(deepcopy(r), sample_id="b", duplicate_flags=["d17_cosine"])
    return dict(
        items=[r, q],
        extracts={
            v: [dict(chunk_id=v + "_" + str(i)) for i in range(2)]
            for v in [*r["source_version_ids"], r["candidate"]["version_id"]]
        },
    )


def signed(sheet, decision="wrong_contract"):
    return dict(
        sheet_sha256=m.digest(sheet),
        reviewer="test fixture",
        independent_review=True,
        decisions={"d27-a": dict(decision=decision, reason="fixture reason")},
    )


def test_protection_covers_versions_relatives_and_alternatives():
    r = example()["items"][0]
    assert (
        r["required_evidence_sets"][1:]
        == r["acceptable_alternative_evidence_sets"]
        == [["X_D2_v1"], ["X_D3_v1"]]
    )
    reason = m.exclusions(r, {"X_D4": {"X_D5"}})
    for v in r["source_version_ids"]:
        assert reason(v) == "known_evidence"
    for v in ["X_D1_v1", "X_D1_K1_v2", "X_D3_K1_v1", "X_D2_K1_v2"]:
        assert reason(v) == "same_article"
    assert reason("X_D5_K3_v2") == "reference"
    assert reason("X_D11_v1") is None
    with pytest.raises(ValueError):
        m.triplets(example(), {"X_D4": {"X_D6"}})


def test_review_is_bound_to_text_and_candidates():
    sheet = example()
    record = signed(sheet)
    sheet["items"][0]["candidate"]["rank"] = 1
    with pytest.raises(ValueError):
        m.human_labels(sheet, record)
    with pytest.raises(ValueError):
        m.review(sheet, record)


@pytest.mark.parametrize(
    "invalid",
    [
        {"reviewer": " "},
        {"independent_review": False},
        {"decisions": {}},
        {"decisions": {"d27-a": {"decision": "wrong_subject", "reason": ""}}},
        {"decisions": {"d27-a": {"decision": "likely_negative", "reason": "not human"}}},
        {"decisions": {"d27-a": {}, "b": {}}},
    ],
)
def test_reject_bad_reviews(invalid):
    s = example()
    with pytest.raises(ValueError):
        m.triplets(s, {}, signed(s) | invalid)


@pytest.mark.parametrize("decision", ["related", "uncertain", "bad_evidence", None])
def test_draft_and_rejected_never_confirm(decision):
    s = example()
    rows = m.triplets(s, {}, signed(s, decision) if decision else None)
    assert all(not r["confirmed_negative_version_ids"] and not r["training_enabled"] for r in rows)
    assert rows[-1]["review_status"] == "quarantined"
    assert all(not any(row) for row in m.batch_mask(rows, {})["negative_mask"].values())


def test_in_batch_deny_by_default():
    s = example()
    rows = m.triplets(s, {}, signed(s))
    mask = m.batch_mask(rows, {})
    assert sum(mask["negative_mask"]["d27-a"]) == 1
    assert not any(mask["negative_mask"]["b"])
    assert mask["cross_query_counts"]["known_evidence"] == 10
    assert not rows[0]["training_enabled"]
    assert len(rows[0]["chunk_ids"]["X_D2_v1"]) == 2
    rows[0]["confirmed_negative_version_ids"] = ["X_D2_v1"]
    with pytest.raises(ValueError):
        m.batch_mask(rows, {})


def test_cache_shape_and_nan_rejected():
    for value in (np.zeros((1, 1024)), np.full((1, 1024), np.nan), np.ones((1, 1))):
        with pytest.raises(ValueError):
            m.valid_vectors(value, 1)


def test_group_screen_propagates_duplicate(monkeypatch):
    s = example()["items"]
    s[1]["query_text"] = "different"
    unit = np.eye(2, 1024, dtype=np.float32)

    def values(path, **kw):
        return np.tile(unit[0], (16 if "extra_" in str(path) else 400, 1))

    monkeypatch.setattr(m.np, "load", values)
    monkeypatch.setattr(
        m,
        "read",
        lambda p: dict(model=m.MODEL, sha256=m.hashlib.sha256(values(p).tobytes()).hexdigest()),
    )
    m.screen(s, ["test", "different"], unit)
    assert all(r["duplicate_flags"] == ["d17_cosine"] for r in s)
    assert s[0]["scenario_group_id"] == s[1]["scenario_group_id"]


def test_duplicate_review_decision_rejected(tmp_path):
    path = tmp_path / "review.json"
    path.write_text('{"decisions":{"case":{"decision":"related","decision":"wrong_subject"}}}')
    with pytest.raises(ValueError, match="Repeated"):
        m.read_review(path)


@pytest.mark.parametrize("change", ["omit", "alternate", "role", "extract", "heldout", "duplicate"])
def test_invalid_sheet_cannot_promote_a_candidate(change):
    sheet = example()
    row = sheet["items"][0]
    if change == "omit":
        row["source_version_ids"].remove("X_D2_v1")
    elif change == "alternate":
        row["acceptable_alternative_evidence_sets"] = []
    elif change == "role":
        row["supporting_version_ids"].append("X_D2_v1")
    elif change == "extract":
        row["candidate"]["chunk_id"] = "X_D4_v1_c01"
    elif change == "heldout":
        vid = m.read(m.CONFIG)["heldout_provisions"][0] + "_K1_v1"
        row["candidate"]["version_id"] = vid
        sheet["extracts"][vid] = [{"chunk_id": vid + "_c01"}]
    else:
        sheet["items"].append(deepcopy(row))
    with pytest.raises(ValueError):
        m.triplets(sheet, {}, signed(sheet))


def test_batch_mask_checks_review_and_rejects_duplicate_ids():
    sheet = example()
    rows = m.triplets(sheet, {}, signed(sheet))
    with pytest.raises(ValueError, match="Duplicate"):
        m.batch_mask([rows[0], deepcopy(rows[0])], {})
    rows[0]["human_review"]["decision"] = "related"
    with pytest.raises(ValueError, match="allowlist"):
        m.batch_mask(rows, {})
