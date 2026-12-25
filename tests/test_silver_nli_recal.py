from src.training import silver_nli_recal as n


def test_cut_sits_above_every_calibration_error():
    assert n.choose([(0.99, False), (0.999, True)]) == 0.995
    assert n.choose([(0.1, False)]) == n.RULES["floor"]


def test_one_false_accept_fails_the_test_half():
    good = [(0.999, True)] * 9 + [(0.5, True)]
    assert n.outcome(good + [(0.9, False)], 0.99)["passed"]
    assert not n.outcome(good + [(0.995, False)], 0.99)["passed"]
    assert not n.outcome(good[1:-1] + [(0.5, True)] * 2, 0.99)["passed"]


def test_label_mix_is_fixed():
    rows = n.assign([dict(k=i) for i in range(100)], "test")
    assert sum(r["type"] == "faithful" for r in rows) == 40
    assert {sum(r["type"] == t for r in rows) for t in n.TYPES if t != "faithful"} == {15}
