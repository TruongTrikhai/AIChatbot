import pytest

from src.training import silver_pilot100 as p


def pair(i, text="Một quy tắc thông thường."):
    return dict(ids=[f"a{i}", f"b{i}"], groups=[f"g{i}"], split="train", texts=["Khác.", text])


def test_allocation_meets_quota_and_puts_the_exception_first():
    pairs = [
        pair(i, "Phải nộp, trừ trường hợp có lỗi." if i < 12 else "Quy tắc.") for i in range(70)
    ]
    plan = p.allocate(pairs)
    assert {k: len(v) for k, v in plan.items()} == p.QUOTA
    assert all("trừ " in x["texts"][0] and x["ids"][0][0] == "b" for x in plan["exception"])
    main = [x["ids"][0][1:] for k in ("both", "one", "exception") for x in plan[k]]
    assert len(set(main)) == len(main)
    assert not {str(x["ids"]) for x in plan["partial"]} & {str(x["ids"]) for x in plan["missing"]}


def test_quota_totals_one_hundred():
    assert sum(p.QUOTA.values()) + sum(p.OPEN.values()) == 100
    assert all(len(p.SETTINGS[k].split("|")) == n for k, n in p.OPEN.items())


def test_malformed_questions_are_refused():
    assert p.parse([[0, "Lương", " Hỏi? "]], 1, 3) == [["Lương", "Hỏi?"]]
    for bad in ([], [[1, "a", "b"]], [[0, "a"]], [[0, "a", "b\nc"]], [[0, "a", ""]]):
        with pytest.raises(ValueError):
            p.parse(bad, 1, 3)
