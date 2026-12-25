import pytest

from src.training import silver_merge as m


def row(uid, split="train", source="v1"):
    return dict(
        sample_id=uid,
        split=split,
        role="scenario",
        messages=[uid],
        author="Gemini",
        teacher_model_revision="g",
        validation_scores={"nli": True},
        source=source,
    )


def test_decide_requires_every_alias_and_keeps_training_closed():
    rows = {"s01": row("a"), "s02": row("b")}
    marks = {"s01": dict(decision="accept", reason="ok"), "s02": dict(decision="hold", reason="x")}
    crit = dict(suggest_hold={"s02": "x"})
    out = m.decide(rows, marks, crit, {"s01": [1], "s02": [1]}, "t")["records"]
    assert [r["review_status"] for r in out] == ["ai_reviewed", "hold"]
    assert not any(r["training_allowed"] or r["human_approved"] for r in out)
    m.review.validate(
        dict(records=out), {r["sample_id"]: r for r in rows.values()}, m.digest(dict(records=out))
    )
    with pytest.raises(ValueError):
        m.decide(rows, {"s01": marks["s01"]}, crit, {"s01": [1]}, "t")


def test_merge_refuses_source_shared_across_splits(monkeypatch):
    monkeypatch.setattr(m.release.screen.sc, "source_keys", lambda r: {r["source"]})
    prior = dict(train=[row("a")], val=[row("b", "val", "v2")])
    assert len(m.merge(prior, dict(train=[row("c")], val=[]))["train"]) == 2
    with pytest.raises(ValueError):
        m.merge(prior, dict(train=[], val=[row("d", "val", "v1")]))
    with pytest.raises(ValueError):
        m.merge(prior, dict(train=[row("a")], val=[]))


def draft(scores, **extra):
    failed = sorted(k for k, v in scores.items() if v is False)
    return (
        dict(
            sample_id="old",
            validation_scores=scores,
            failures=failed,
            duplicate_flags=[],
            sources=[1],
        )
        | extra
    )


def test_reselection_links_the_parent_and_clears_only_duplicates():
    old = draft({"nli": True, "duplicate_screen": False}, duplicate_flags=["similar_draft"])
    new = m.reselected(old, "t")
    assert new["parent_sample_id"] == "old" != new["sample_id"] and m.complete(new)
    assert new["parent_duplicate_flags"] == ["similar_draft"]
    assert old["failures"] == ["duplicate_screen"] and not m.complete(old)
    with pytest.raises(ValueError):
        m.reselected(draft({"nli": False, "duplicate_screen": False}), "t")


def test_only_unsourced_rows_skip_the_date_check():
    assert m.complete(draft({"temporal": None}, sources=[]))
    assert not m.complete(draft({"temporal": None}))
    assert not m.complete(draft({"nli": None}, sources=[]))
