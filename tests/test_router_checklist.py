from datetime import date
from types import SimpleNamespace

import pytest

from src.ingestion.manifest import load_legal_manifest
from src.training import router_checklist as c, router_fresh as fresh, router_llm as base

TODAY = "2026-12-26"
ANSWER = SimpleNamespace(
    action="answer", reason="in_scope", applicable_date=date(2026, 12, 26), missing_facts=()
)


def run(want, question, rule=ANSWER, **changes):
    slots = dict(
        pham_vi="lao_dong", chu_de="leave", thoi_diem="hien_tai", loai="ca_nhan", thieu="loại hôn"
    )
    return c.route(slots | changes, want, question, TODAY, load_legal_manifest(), rule)


@pytest.mark.parametrize(
    "want,question,missing",
    [
        ("bao_truoc", "Tôi nghỉ việc phải báo trước mấy ngày?", ("contract_type",)),
        ("bao_truoc", "Hợp đồng của tôi có thời hạn 20 tháng, báo trước mấy ngày?", ()),
        ("bao_truoc", "Tôi bị quấy rối, có cần báo trước không?", ()),
        ("luong_toi_thieu", "Lương 4 triệu có dưới sàn không?", ("region",)),
        ("luong_toi_thieu", "Ở vùng III lương 4 triệu có dưới sàn không?", ()),
        ("nghi_hieu_hy", "Người thân mất thì tôi nghỉ mấy ngày?", ("relation",)),
        ("nghi_hieu_hy", "Bà nội mất thì tôi nghỉ mấy ngày?", ()),
        ("so_ngay_nghi_om", "Tôi đã đóng 12 năm, nghỉ ốm tối đa mấy ngày?", ()),
        ("khac", "Giấy ủy quyền dùng được bao lâu?", ()),
    ],
)
def test_absent(want, question, missing):
    assert c.absent(want, question) == missing


def test_overtime_inputs():
    stated = "Tính tiền làm thêm 2 giờ ban ngày của ngày thường, lương giờ 50.000 đồng"
    assert run("tinh_lam_them", stated)[0] == "calculate"
    assert c.absent("tinh_lam_them", "Tính tiền làm thêm 2 giờ") == (
        "hourly_wage",
        "day_type",
        "night",
    )
    night = "Làm thêm 2 giờ ban đêm ngày thường, lương giờ 50.000 đồng"
    assert c.absent("tinh_lam_them", night) == ("prior_overtime",)


def test_invented_fact_no_longer_blocks_an_answer():
    # The first reader asked for a "type of marriage", which no rule depends on.
    assert run("khac", "Con nuôi kết hôn, tôi có phải báo công ty không?")[0] == "answer"


def test_route_priorities():
    assert run("khac", "x", pham_vi="khac")[0] == "out_of_scope"
    assert run("chung_cu", "Ai nói thật?", loai="phan_xu")[0] == "escalate"
    # One vote is not enough to hand a question to an expert.
    assert run("chung_cu", "Giữ bằng gốc có đúng luật không?")[0] == "answer"
    # "Is my dismissal lawful" needs the ground first, not an adjudicator.
    assert run("bi_cham_dut_dung_sai", "Tôi bị sa thải, đúng luật không?", loai="phan_xu")[0] == (
        "clarify"
    )
    assert run("tai_lieu", "Nội quy ghi gì?", loai="tai_lieu_rieng")[0] == "abstain"
    assert run("khac", "Tôi đã ký hợp đồng, có quyền gì?", loai="tai_lieu_rieng")[0] == "answer"
    assert run("khac", "Hồi đó luật quy định sao?")[2] == ("event_date",)
    assert run("khac", "Năm 2023, luật khi đó quy định sao?", thoi_diem="2023")[0] == "answer"


@pytest.mark.parametrize(
    "want,question",
    [
        ("so_thang_that_nghiep", "Phải đóng ít nhất bao nhiêu tháng để hưởng thất nghiệp?"),
        ("tinh_lam_them", "Tôi làm thêm ban đêm được trả bao nhiêu phần trăm?"),
        ("nghi_hieu_hy", "Kết hôn được nghỉ mấy ngày?"),
        ("tinh_phep_nam", "Tiền lương ngừng việc của tôi tính sao?"),
    ],
)
def test_general_question_is_not_a_personal_request(want, question):
    assert c.believed(want, question) == "khac"
    assert run(want, question)[0] == "answer"


def test_absent_document():
    text = "Thông báo ghi nghỉ từ ngày nào? Tôi chưa có thông báo."
    assert run("tai_lieu", text)[0] == "abstain"


def test_every_dependency_can_be_shown_to_the_user():
    for _, needs in c.WANTS.values():
        assert all(c.FACTS[n][0] for n in needs)
    assert {w for _, w in c.SHOTS} <= set(c.WANTS)


def test_confirmation_file_is_new():
    rows = fresh.load(c.CONFIRM, c.CONFIRM_LOCK)
    used = {r["question"] for r in fresh.load() + fresh.load(base.CONFIRM, base.CONFIRM_LOCK)}
    questions = {r["question"] for r in rows}
    assert len(questions) == len(rows) == 98
    assert not questions & (used | {q for q, _ in c.SHOTS})
