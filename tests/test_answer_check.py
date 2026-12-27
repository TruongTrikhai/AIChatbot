import json

import pytest

from src.rag import answer_cases, answer_check as check



def reply(clause="Người thuê kho trả phí 500.000 đồng một tháng", verdict="dung"):
    return json.dumps(dict(khoan=clause, ly_do="Sai mức.", ket_luan=verdict), ensure_ascii=False)


def test_agreement_is_read_from_the_verdict():
    assert check.read(reply()) == check.read("<think>x</think>\n" + reply()) == ""
    assert check.read(reply("Một khoản được rút gọn...")) == ""


@pytest.mark.parametrize("verdict", ["sai", "khong_co_can_cu"])
def test_fault_gives_its_reason(verdict):
    assert check.read(reply(verdict=verdict)) == "Sai mức."


@pytest.mark.parametrize("text", ["", "dung", "{}", '{"khoan": 1, "ly_do": "", "ket_luan": "dung"}', "[1]"])
def test_unreadable_check_is_not_agreement(text):
    assert check.read(text) == check.UNREADABLE


SHOWN = "Kho dưới 10 m2 trả 200.000 đồng, kho từ 10 m2 trả 500.000 đồng."


def cases(said="", number=0, second="500.000 đồng", when="kho từ 10 m2"):
    each = [dict(khi="kho dưới 10 m2", thi="200.000 đồng"), dict(khi=when, thi=second)]
    return json.dumps([dict(dieu="diện tích", truong_hop=each, loi_nguoi_hoi=said, so=number)], ensure_ascii=False)


def test_note_lists_the_cases_only_when_the_figure_is_open():
    question = "Tôi thuê kho trả bao nhiêu?"
    assert answer_cases.note(cases(), question, SHOWN).endswith("- Kho từ 10 m2: 500.000 đồng")
    assert answer_cases.note(cases("thuê kho", 2), question, SHOWN)  # these words settle nothing
    assert not answer_cases.note(cases("25 m2", 2), "Tôi thuê kho 25 m2 trả bao nhiêu?", SHOWN)
    assert not answer_cases.note(cases(second="200.000 đồng"), question, SHOWN)
    assert not answer_cases.note(cases(second="900.000 đồng"), question, SHOWN)  # not in the law
    assert not answer_cases.note(cases(when="kho theo khoản 2"), question, SHOWN)
    assert answer_cases.note("[]", question, SHOWN) == ""
    with pytest.raises(ValueError):
        answer_cases.note('[{"dieu": "x"}]', question, SHOWN)
