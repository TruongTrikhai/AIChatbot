import pytest

from src.training import pre_d34_forecast as f


def test_wilson_and_supply():
    low, high = f.wilson(5, 10)
    assert low == pytest.approx(0.2366, abs=1e-3) and high == pytest.approx(0.7634, abs=1e-3)
    assert f.supply(500, 1000, 0.5, dict(a=0.4)) == dict(a=700)


def test_cost_uses_the_slower_half_and_rounds_steps_up():
    config = dict(micro_batch=4, accumulation=2, epochs=3, eval_every=25)
    probe = [dict(tokens=1000, step_seconds=1), dict(tokens=2000, step_seconds=1)]
    out = f.cost(9, 10, 1000, config, probe, 10)
    assert out["steps"] == 6
    # 27 s of training, 10 s of validation and 600 s of setup.
    assert out["cu"] == pytest.approx(637 / 3600 * 10, abs=0.01)
