import pytest

from src.training import silver_wave_merge as m


def row(uid, author="Gemini"):
    return dict(
        sample_id=uid,
        role="scenario",
        split="train",
        messages=[uid],
        author=author,
        teacher_model_revision="g",
        validation_scores={"chatml": True},
    )


def notes(reviewer="Claude", **marks):
    return dict(reviewer=reviewer, reviewed_at="t", marks=marks)


OK = dict(decision="accept", reason="đúng nguồn")


def test_author_cannot_review_and_every_row_needs_a_decision():
    versions = {"a": [], "b": []}
    ledger = m.ledger_for([row("a")], notes(a=OK), versions)
    assert ledger["records"][0]["reviewer"] == "Claude"
    assert not ledger["records"][0]["training_allowed"]
    for rows, given in (
        ([row("a", "Claude")], notes(a=OK)),
        ([row("a"), row("b")], notes(a=OK)),
        ([row("a")], notes("Someone", a=OK)),
        ([row("a")], notes(a=dict(decision="accept", reason=" "))),
    ):
        with pytest.raises(ValueError):
            m.ledger_for(rows, given, versions)
