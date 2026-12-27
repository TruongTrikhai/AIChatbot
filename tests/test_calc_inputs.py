from decimal import Decimal

import pytest

from src.rag import calc_inputs

GOOD = [
    ("overtime", "Tiền công một giờ của tôi là 41.000 đồng, tôi tăng ca ba tiếng ban ngày hôm nghỉ lễ.", (41000, 3, "holiday", False, None)),
    ("overtime", "Làm thêm 2,5 giờ ban ngày ngày bình thường, trả 38 nghìn một giờ thì được mấy đồng?", (38000, "2.5", "ordinary", False, None)),
    ("overtime", "Lương 95.000đ/h, OT 2h ban đêm ngày thường, ban ngày hôm ấy tôi không tăng ca.", (95000, 2, "ordinary", True, False)),
    ("overtime", "Lương giờ 40.000 đồng. Trước đó tôi đã tăng ca buổi chiều. Ban đêm ngày thường tôi tăng ca 3 tiếng.", (40000, 3, "ordinary", True, True)),
    ("overtime", "Đơn giá giờ 1.200.000 đồng, làm thêm bốn giờ ban ngày, ngày nghỉ tuần", (1200000, 4, "weekly_rest", False, None)),
    ("annual_leave", "Tôi làm trọn năm, việc nhẹ bình thường, không nặng nhọc, đã làm 20 năm ở đây", (12, "normal", 20)),
    ("annual_leave", "Năm nay em làm 4 tháng, nghề độc hại, mới vào làm, được mấy ngày phép?", (4, "hazardous", 0)),
    ("annual_leave", "Làm cả năm, việc bình thường, chưa đủ 5 năm. Mấy ngày phép?", (12, "normal", 0)),
    ("severance", "Đủ điều kiện hưởng, 1 năm 7 tháng chưa đóng BHTN, lương bình quân 6 tháng cuối là 6,5 triệu", (True, 19, 6500000)),
    ("severance", "Hợp đồng hết hạn, thời gian không tham gia bảo hiểm thất nghiệp là hai năm, bình quân 6 tháng lương 10 triệu đồng", (True, 24, 10000000)),
    ("severance", "Hết hạn hợp đồng, làm 7 năm, trong đó đóng BHTN 4 năm, lương bình quân 6 tháng 9 triệu.", (True, 36, 9000000)),
    ("severance", "Hết hạn hợp đồng, hai mươi bốn năm chưa đóng BHTN, lương trung bình 6 tháng cuối 9 củ", (True, 288, 9000000)),
    ("severance", "Hết hạn hợp đồng, 3 năm chưa đóng BHTN, lương bình quân 6 tháng cuối 10tr5/tháng, chưa được trả trợ cấp.", (True, 36, 10500000)),
    ("severance", "Tôi và công ty thỏa thuận chấm dứt, không ký tiếp, 3 năm chưa đóng BHTN, lương bình quân 6 tháng 9 triệu", (True, 36, 9000000)),
    ("overtime", "Luong gio 40k, lam them 2 gio 30 phut ban ngay ngay thuong.", (40000, "2.5", "ordinary", False, None)),
    ("overtime", "Chồng tôi lương giờ 40 nghìn, làm thêm mười hai tiếng ban ngày, ngày nghỉ tuần", (40000, 12, "weekly_rest", False, None)),
    ("annual_leave", "Tôi làm đủ năm, việc bình thường, thâm niên hai mươi lăm năm, không bị khuyết tật", (12, "normal", 25)),
    ("annual_leave", "Tôi làm đủ năm, không làm công việc đặc biệt nặng nhọc, chỉ nặng nhọc, thâm niên 4 năm 11 tháng", (12, "hazardous", 4)),
]
FIELDS = dict(
    overtime=("hourly_wage", "hours", "day_type", "night", "prior_daytime_overtime"),
    annual_leave=("credited_months", "category", "completed_years"),
    severance=("eligible", "net_months", "average_salary_6_months"),
)


@pytest.mark.parametrize("kind,question,expected", GOOD)
def test_reads_stated_inputs(kind, question, expected):
    reading = calc_inputs.read(question, kind)
    assert reading.ready, (reading.missing, reading.doubt)
    got = tuple(getattr(reading.facts, f) for f in FIELDS[kind])
    assert got == tuple(Decimal(e) if isinstance(e, str) and e[0].isdigit() else e for e in expected)


BAD = [
    ("overtime", "Lương giờ 40.000 đồng, làm thêm 3 giờ ban ngày ngày thường và 3 giờ ban ngày hôm sau."),
    ("overtime", "Lương giờ 40.000 đồng, thứ hai và thứ ba tôi làm thêm 2 giờ ban ngày ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm ban ngày ngày thường từ 20 giờ đến 23 giờ."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm lúc 17 giờ ban ngày ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm 2 giờ 30 ban ngày ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm 2 giờ ban ngày trong 5 ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, mỗi ngày làm thêm 2 giờ ban ngày, đều là ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm khoảng 2 giờ ban ngày ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm hai ba tiếng ban ngày ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm 2 giờ buổi tối ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm 2 giờ ban ngày trước ngày lễ."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm 2 giờ ban ngày, không phải ngày lễ."),
    ("overtime", "Lương giờ 40.000 đồng, tôi không làm thêm 2 giờ ban ngày ngày thường."),
    ("overtime", "Lương 9.000.000 đồng/tháng, làm thêm 2 giờ ban ngày ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, à nhầm 45.000 đồng, làm thêm 2 giờ ban ngày ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, phụ cấp 20.000 đồng, làm thêm 2 giờ ban ngày ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm 2 giờ ban đêm ngày thường."),
    ("overtime", "Lương giờ 40.000 đồng, làm thêm 2 giờ ban đêm ngày thường, trước đó có làm thêm ban ngày không thì tôi quên."),
    ("annual_leave", "Tôi làm đủ năm, việc bình thường, có 10 năm kinh nghiệm."),
    ("annual_leave", "Tôi làm việc bình thường 9 tháng, thâm niên 6 năm, công ty nói tôi có 7 ngày."),
    ("annual_leave", "Tôi chưa làm đủ năm, việc bình thường, thâm niên 6 năm."),
    ("annual_leave", "Tôi làm đủ năm, việc bình thường và cả việc độc hại, thâm niên 6 năm."),
    ("annual_leave", "Tôi làm đủ năm, việc bình thường, thâm niên 6 năm, còn bao nhiêu ngày phép nếu đã nghỉ mấy hôm?"),
    ("severance", "Bị sa thải, 3 năm chưa đóng BHTN, lương bình quân 6 tháng 9 triệu."),
    ("severance", "Nghỉ không đúng luật, 3 năm chưa đóng BHTN, lương bình quân 6 tháng 9 triệu."),
    ("severance", "Hết hạn hợp đồng, 3 năm chưa đóng BHTN, lương cơ bản 9 triệu."),
    ("severance", "Hết hạn hợp đồng, 8 tháng chưa đóng BHTN, lương bình quân 6 tháng 9 triệu."),
    # Confirmed wrong amounts, most of them found by Codex.
    ("overtime", "Lương giờ 40k, OT 2 tiếng kém mười phút ban ngày ngày thường."),
    ("overtime", "Lương giờ 40k, làm thêm 2 giờ ban ngày ngày thường cho tôi và vợ, tính tổng tiền cả hai."),
    ("overtime", "Lương giờ 40k, làm thêm 2 giờ ban ngày ngày thường ngày 10/12/2026 và ngày 11/12/2026."),
    ("overtime", "Lương giờ 40k, làm thêm 2 giờ ban ngày ngày thường, công ty đã thanh toán một nửa, còn thiếu bao nhiêu?"),
    ("overtime", "Lương giờ 40k, làm thêm 2 tiếng ban ngày ngày lễ, hôm đó là lễ Giáng sinh."),
    ("overtime", "Lương giờ 40k, làm thêm 2 giờ ban ngày ngày thường, mức này đã gồm hệ số làm thêm."),
    ("overtime", "Lương giờ 40k, làm thêm 2 giờ ban ngày ngày thường ngày 10/12/2020."),
    ("overtime", "Lương giờ 40k, làm thêm 2 giờ ban đêm ngày thường. Vợ tôi đã làm thêm ban ngày."),
    ("overtime", "Lương giờ 40k, làm thêm 2 giờ ban đêm ngày thường. Tuần trước ban ngày tôi đã làm thêm."),
    ("annual_leave", "Tôi làm đủ năm, việc bình thường, thâm niên 6 năm, đã nghỉ năm ngày phép."),
    ("annual_leave", "Tôi làm đủ năm, việc bình thường, thâm niên 6 năm. Con tôi chưa thành niên."),
    ("annual_leave", "Năm nay tôi làm 6 tháng, nghỉ thai sản 6 tháng, việc bình thường, thâm niên 6 năm."),
    ("annual_leave", "Tôi làm đủ năm, việc không độc hại nhưng nặng nhọc, thâm niên 6 năm."),
    ("severance", "Hết hạn hợp đồng, 3 năm chưa đóng BHTN, lương bình quân 6 tháng cuối 9 triệu, đã được trả trợ cấp thôi việc đầy đủ."),
    ("severance", "Hết hạn hợp đồng, 3 năm chưa đóng BHTN, lương bình quân 6 tháng đầu 9 triệu."),
    ("severance", "Hết hạn hợp đồng, 3 năm chưa đóng BHTN, lương bình quân 6 tháng cuối 9 triệu/ngày."),
    ("severance", "Hết hạn hợp đồng, chưa đóng BHTN hai đợt là 3 năm và 3 năm, lương bình quân 6 tháng cuối 9 triệu."),
    ("severance", "Hết hạn hợp đồng nhưng công ty ký tiếp, 3 năm chưa đóng BHTN, lương bình quân 6 tháng 9 triệu."),
    ("overtime", "Lương giờ của sếp 90k, của tôi thấp hơn, tôi làm thêm 2 giờ ban ngày ngày thường."),
    ("annual_leave", "Tôi làm đủ năm, việc bình thường, làm 12 năm nhưng qua hai công ty con."),
    ("severance", "Hết hạn hợp đồng, 3 năm chưa đóng BHTN, lương bình quân 6 tháng cuối 9 triệu chưa gồm phụ cấp."),
    ("severance", "Hết hạn hợp đồng, 3 năm chưa đóng BHTN vì là thời gian học nghề, lương bình quân 6 tháng 9 triệu."),
    ("severance", "Hết hạn hợp đồng, 3 năm chưa đóng BHTN, lương bình quân cả công ty 9 triệu."),
    ("severance", "Nghỉ hưu đúng luật, 3 năm chưa đóng BHTN, lương bình quân 6 tháng 9 triệu."),
]


@pytest.mark.parametrize("kind,question", BAD)
def test_refuses_unclear_inputs(kind, question):
    reading = calc_inputs.read(question, kind)
    assert not reading.ready, reading.facts
    assert calc_inputs.ask(reading, kind).endswith(".")


def test_unknown_kind_is_rejected():
    with pytest.raises(ValueError):
        calc_inputs.read("Tính lương hưu", "pension")


@pytest.mark.parametrize("paid", [
    "đã nhận lương làm thêm một nửa", "đã trả lương tăng ca đầy đủ", "đã nhận lương của ca này",
    "công ty thanh toán được một nửa tiền tăng ca", "sếp đưa trước một nửa rồi",
])
def test_paid_overtime_wage_is_not_an_ordinary_salary(paid):
    text = f"Lương giờ 40k, tôi làm thêm 2 giờ ban ngày ngày thường, {paid}, được bao nhiêu?"
    assert calc_inputs.read(text, "overtime").doubt == "already paid"


def test_ordinary_salary_does_not_block_the_overtime_amount():
    text = "Lương giờ 40k, tôi làm thêm 2 giờ ban ngày ngày thường, đã trả lương tháng này, tiền làm thêm bao nhiêu?"
    assert calc_inputs.read(text, "overtime").ready


@pytest.mark.parametrize(
    "question, kind, field, value",
    [
        ("Lương giờ 62k5, tăng ca 2 tiếng ban ngày ngày thường, bao nhiêu?", "overtime", "hourly_wage", 62500),
        ("Lương giờ 40.000 đồng, làm thêm ban ngày ngày thường từ 17 giờ đến 20 giờ.", "overtime", "hours", 3),
        ("Lương giờ 40k, tăng ca từ 22h tới 1h sáng ngày nghỉ hằng tuần, bao nhiêu?", "overtime", "night", True),
        ("Luong gio 80k, tang ca nua tieng ban ngay ngay thuong, bao nhieu?", "overtime", "hours", Decimal("0.5")),
        ("Lương giờ bình thường ban ngày 48k, tăng ca 2 tiếng ngày lễ, bao nhiêu?", "overtime", "night", None),
        ("Tôi làm nghề nặng nhọc, không thuộc nhóm đặc biệt, năm nay làm 10 tháng, thâm niên 7 năm, mấy ngày phép?",
         "annual_leave", "category", "hazardous"),
        ("Công ty đã chốt tôi có 3 năm 4 tháng được tính trợ cấp thôi việc, bình quân lương 6 tháng cuối 7tr2, bao nhiêu?",
         "severance", "net_months", 40),
    ],
)
def test_wordings_found_after_the_ask_back_test(question, kind, field, value):
    reading = calc_inputs.read(question, kind)
    assert reading.doubt is None and getattr(reading.facts, field) == value


def test_a_corrected_figure_is_still_not_used():
    question = "Tôi làm thêm 3 giờ ban ngày ngày thường, lương giờ 50k, à nhầm 60k, bao nhiêu?"
    assert calc_inputs.read(question, "overtime").doubt == "hedged value"


@pytest.mark.parametrize(
    "question, kind, field, value",
    [
        ("Lương giờ 50k. Hôm qua là ngày thường, tôi tăng ca 1 giờ ban ngày rồi thêm 2 giờ ban đêm; riêng 2 giờ ban đêm được bao nhiêu?",
         "overtime", "prior_daytime_overtime", True),
        ("Năm 2026 tôi được chốt 9 tháng tính phép, việc bình thường, thử việc 2 tháng rồi ký tiếp, chưa tròn năm thâm niên. Mấy ngày phép?",
         "annual_leave", "credited_months", 9),
        ("Lương giờ 60k, tăng ca 90 phút ban ngày ngày thường, bao nhiêu?", "overtime", "hours", Decimal("1.5")),
        ("Lương giờ 60k, tăng ca từ 22h đến 23h30 đêm Quốc khánh 2/9, bao nhiêu?", "overtime", "hours", Decimal("1.5")),
        ("Tôi mới vào, làm từ tháng 4 đến hết năm 2026, nghề nặng nhọc, không thuộc mức đặc biệt, mấy ngày phép?",
         "annual_leave", "credited_months", 9),
        ("Nghề nặng nhọc, độc hại, không thuộc mức đặc biệt; đủ 12 tháng tính phép 2026, tròn 5 năm. Mấy ngày phép?",
         "annual_leave", "category", "hazardous"),
        ("Tôi hết HĐ đúng luật, không bị sa thải, chưa đủ điều kiện hưu, làm 5 năm, đóng BHTN 3 năm, bình quân 6 tháng cuối 7tr8, bao nhiêu?",
         "severance", "net_months", 24),
    ],
)
def test_wordings_found_after_the_first_calculation_test(question, kind, field, value):
    reading = calc_inputs.read(question, kind)
    assert reading.ready and getattr(reading.facts, field) == value


@pytest.mark.parametrize(
    "question, kind",
    [
        ("Lương giờ 50k, tôi làm thêm 2 giờ ban ngày ngày thường, riêng 2 giờ ban đêm hôm sau được bao nhiêu?", "overtime"),
        ("Lương giờ 5.250.000đ, tăng ca 2 tiếng ban ngày ngày thường, được bao nhiêu?", "overtime"),
        ("Tôi bị sa thải, làm 5 năm, đóng BHTN 2 năm, bình quân 6 tháng cuối 8 triệu, trợ cấp bao nhiêu?", "severance"),
        ("Em thử việc 2 tháng rồi làm chính thức 5 tháng năm nay, việc bình thường, mới vào làm, mấy ngày phép?", "annual_leave"),
        ("Năm nay tôi làm 10 tháng, việc bình thường rồi chuyển sang nặng nhọc, thâm niên 6 năm, mấy ngày phép?", "annual_leave"),
        ("Lương giờ 55k, máy ghi tôi tăng ca 22 tiếng ban ngày ngày nghỉ hằng tuần, được bao nhiêu?", "overtime"),
        ("Phiếu lương ghi 120.000đ/giờ, chắc dư số. Tôi tăng ca 2 tiếng ban ngày ngày thường, được bao nhiêu?", "overtime"),
        ("Tôi tăng ca 4 giờ ban ngày ngày lễ. Đồng nghiệp hưởng 62k/giờ, tính phần tôi được bao nhiêu?", "overtime"),
        ("Lương giờ 53k, tăng ca 4 tiếng chiều ngày thường, giữa ca em xin nghỉ ko lương, được bao nhiêu?", "overtime"),
        ("Em làm đủ 5 năm, năm nay đủ 12 tháng. Anh cạnh máy làm nghề nặng nhọc, em được mấy ngày phép?", "annual_leave"),
        ("Tôi làm đủ 6 năm, 12 tháng tính phép 2026, nghề nặng nhọc hay đặc biệt nặng nhọc thì chưa chốt, mấy ngày?", "annual_leave"),
        ("Tôi làm suốt năm, việc bình thường, tròn 5 năm, có nghỉ ko lương. Cứ lấy đủ 12 tháng thì được mấy ngày phép?", "annual_leave"),
    ],
)
def test_loosened_wordings_do_not_open_unsafe_sums(question, kind):
    assert not calc_inputs.read(question, kind).ready
