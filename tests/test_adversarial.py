import pytest

from src.utils.check_adversarial import POOLS, check_pools


@pytest.fixture
def candidates():
    rows = [
        dict(sample_id=str(i), scenario_group_id=f"s{i}", paraphrase_family_id=f"p{i}")
        for i in range(30)
    ]
    pools = {name: [r["sample_id"] for r in rows[i : i + 15]] for name, i in zip(POOLS, (0, 15))}
    return rows, pools


def test_isolated_and_not_frozen(candidates):
    rows, pools = candidates
    rows[1]["scenario_group_id"] = rows[0]["scenario_group_id"]
    result = check_pools([], rows, pools, set())
    assert result["0"] == POOLS[0] and result["29"] == POOLS[1]
    assert all("split" not in row for row in rows)


@pytest.mark.parametrize("field", ["scenario_group_id", "paraphrase_family_id"])
def test_family_isolation(candidates, field):
    rows, pools = candidates
    previous = [dict(scenario_group_id="old", paraphrase_family_id="prior")]
    rows[-1][field] = previous[0][field]
    with pytest.raises(ValueError):
        check_pools(previous, rows, pools, set())
    rows[-1][field] = rows[0][field]
    with pytest.raises(ValueError):
        check_pools([], rows, pools, set())


def test_reserved_and_duplicate_ids(candidates):
    rows, pools = candidates
    with pytest.raises(ValueError):
        check_pools([], rows, pools, {"29"})
    pools[POOLS[1]][0] = "0"
    with pytest.raises(ValueError):
        check_pools([], rows, pools, set())
