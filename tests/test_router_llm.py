from collections import Counter
from datetime import date
import re
from types import SimpleNamespace

import pytest

from src.ingestion.manifest import load_legal_manifest
from src.training import router_fresh as fresh, router_llm as llm

TODAY = "2026-12-26"


def slots(**changes):
    base = dict(
        pham_vi="lao_dong", chu_de="leave", thoi_diem="hien_tai", loai="quy_dinh", thieu="khong"
    )
    return base | changes


@pytest.mark.parametrize(
    "changes,expected",
    [
        ({}, "answer"),
        (dict(pham_vi="khac"), "out_of_scope"),
        (dict(loai="phan_xu"), "escalate"),
        (dict(loai="tai_lieu_rieng"), "abstain"),
        (dict(thoi_diem="qua_khu_khong_ro"), "clarify"),
        (dict(thoi_diem="2019-05"), "abstain"),
        (dict(thoi_diem="2023-03"), "answer"),
        (dict(loai="ca_nhan", thieu="vùng làm việc"), "clarify"),
        (dict(loai="ca_nhan"), "answer"),
        (dict(loai="tinh_toan"), "calculate"),
        (dict(loai="tinh_toan", thieu="số giờ"), "clarify"),
        # A general rule needs no personal fact even if the model lists one.
        (dict(thieu="vùng làm việc"), "answer"),
    ],
)
def test_decide(changes, expected):
    assert llm.decide(slots(**changes), TODAY, load_legal_manifest())[0] == expected


def test_applicable_day():
    today = date(2026, 12, 26)
    change = {date(2024, 7, 1)}
    assert llm.applicable("hien_tai", today, change) == today
    assert llm.applicable("2026", today, change) == today
    assert llm.applicable("2023-12", today, change) == date(2023, 12, 1)
    assert llm.applicable("2024-06-30", today, change) == date(2024, 6, 30)
    # The law changes inside the year, so the day must be asked.
    assert llm.applicable("2024", today, change) is None
    assert llm.applicable("2024-13", today, change) is None


def test_locked_question_files():
    first = fresh.load()
    second = fresh.load(llm.CONFIRM, llm.CONFIRM_LOCK)
    assert (len(first), len(second)) == (118, 92)
    assert not {r["question"] for r in first} & {r["question"] for r in second}
    assert set(Counter(r["action"] for r in second)) == set(fresh.ACTIONS)
    shots = {s[0] for s in llm.SHOTS}
    assert not shots & {r["question"] for r in first + second}


def test_lock_rejects_edits(tmp_path):
    path = tmp_path / "cases.tsv"
    path.write_bytes(fresh.CASES.read_bytes() + b"answer\tx\ty\n")
    with pytest.raises(ValueError, match="Locked"):
        fresh.load(path)


def test_shots_follow_output_format():
    for _, *values in llm.SHOTS:
        assert len(values) == len(llm.KEYS)
        for value, rule in zip(values, ("scope", "topic", "when", "kind"), strict=False):
            line = re.search(rf"^{rule} ::= (.*)$", llm.GRAMMAR, re.M)[1]
            assert f'"{value}"' in line or re.fullmatch(r"\d{4}(-\d\d){0,2}", value)


def test_grounded_drops_unsupported_values():
    act = "Theo Luật Bảo hiểm xã hội 2024, tôi được tính thời gian đó không?"
    assert llm.grounded(slots(thoi_diem="2024"), act)["thoi_diem"] == "hien_tai"
    assert llm.grounded(slots(thoi_diem="2024"), "Năm 2024 thì sao?")["thoi_diem"] == "2024"
    bare = llm.grounded(slots(loai="tinh_toan"), "Khi tính phép có trừ ngày nghỉ không?")
    assert bare["loai"] == "quy_dinh"


@pytest.mark.parametrize(
    "changes,rule,reason,expected",
    [
        ({}, "clarify", "unknown_contract", "clarify"),
        ({}, "clarify", "unclear_request", "answer"),
        ({}, "out_of_scope", "unsupported_domain", "answer"),
        (dict(loai="tinh_toan", thieu="loại ngày"), "calculate", "", "calculate"),
        (dict(pham_vi="khac"), "clarify", "unknown_contract", "out_of_scope"),
        (dict(loai="phan_xu"), "answer", "in_scope", "escalate"),
    ],
)
def test_combine(changes, rule, reason, expected):
    plan = SimpleNamespace(action=rule, reason=reason, applicable_date=date(2026, 12, 26))
    got = llm.combine(slots(**changes), "Có 3 ngày", TODAY, load_legal_manifest(), plan)
    assert got[0] == expected
