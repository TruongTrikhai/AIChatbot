import pytest

from src.training import silver_wave as w


def test_parse_rejects_missing_or_reordered_topics():
    row = [0, "a", "b", "c", "d"]
    assert w.parse([row], 1) == [["a", "b", "c", "d"]]
    for bad in ([], [[1, "a", "b", "c", "d"]], [[0, "a", "", "c", "d"]]):
        with pytest.raises(ValueError):
            w.parse(bad, 1)


def test_attach_balances_context_and_keeps_topics_on_one_side():
    clauses = [("t", w.grams("lương tháng"), "train"), ("v", w.grams("lương tháng"), "val")]
    cases = w.attach("outside", ["x", "y", "z"], [["q1", "a1", "q2 lương", "a2"]] * 3, clauses)
    assert [bool(c["context"]) for c in cases] == [False, True] * 3
    for a, b in zip(cases[::2], cases[1::2]):
        assert a["split"] == b["split"]
        assert b["context"] == [dict(train="t", val="v")[b["split"]]]
