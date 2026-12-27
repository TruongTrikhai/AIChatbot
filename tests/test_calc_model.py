from datetime import date
from decimal import Decimal
import json

import pytest

from src.rag import calc_inputs, calc_model, calc_routing
from src.rag.conversation import Conversations
from src.rag.model_router import ModelRouter
from src.rag.router_slots import GRAMMAR as SLOTS
from src.rag.router_checklist import GRAMMAR as WANT

DAY = date(2026, 12, 27)
OVERTIME = "Lương giờ thực trả là 50.000 đồng. Em làm thêm 3 giờ ban đêm vào ngày nghỉ hằng tuần, tối thiểu cho 3 giờ này là bao nhiêu?"
SEVERANCE = "Tôi thỏa thuận nghỉ, làm 8 năm 8 tháng, đóng BHTN 6 năm, bình quân 6 tháng cuối 8 triệu. Trợ cấp thôi việc bao nhiêu?"

AGREED = "Tôi thỏa thuận nghỉ việc với công ty, thời gian tính hưởng là 19 tháng, bình quân lương 6 tháng cuối 8 triệu. Trợ cấp thôi việc bao nhiêu?"


def reply(kind, *values):
    return json.dumps(dict(zip(calc_model.FIELDS[kind], values, strict=True)), ensure_ascii=False)


def overtime(wage="50.000 đồng", hours="3 giờ", day="nghi_hang_tuan", time="ban_dem", prior="khong_noi"):
    return reply("overtime", wage, hours, day, time, prior)


def facts(question, kind, *values):
    return calc_model.facts(reply(kind, *values), question, kind)


def test_words_become_numbers():
    found = calc_model.facts(overtime(), OVERTIME, "overtime")
    assert (found.hourly_wage, found.hours, found.day_type, found.night) == (50000, 3, "weekly_rest", True)
    found = facts(SEVERANCE, "severance", "co", "8 năm 8 tháng", "6 năm", "", "8 triệu")
    assert (found.eligible, found.net_months, found.average_salary_6_months) == (True, 32, 8_000_000)
    leave = "Em mới vào công ty, năm nay làm 6 tháng, việc văn phòng, được mấy ngày phép?"
    found = facts(leave, "annual_leave", "6 tháng", "binh_thuong", "mới vào công ty")
    assert (found.credited_months, found.category, found.completed_years) == (6, "normal", 0)


def test_a_figure_the_user_did_not_write_is_dropped():
    assert calc_model.facts(overtime(wage="60.000 đồng"), OVERTIME, "overtime").hourly_wage is None
    assert calc_model.facts(overtime(hours="4 giờ"), OVERTIME, "overtime").hours is None


def test_choices_need_words_in_the_question():
    question = "Lương giờ ban ngày của tôi 50.000 đồng, tăng ca 3 giờ thì được bao nhiêu?"
    found = calc_model.facts(overtime(day="ngay_le", time="ban_ngay"), question, "overtime")
    assert found.day_type is None and found.night is None  # "ban ngày" describes the wage
    question = "Tôi làm 7 năm rồi nghỉ, chưa đóng BHTN 14 tháng, bình quân 6 tháng cuối 8 triệu, trợ cấp thôi việc bao nhiêu?"
    assert facts(question, "severance", "co", "7 năm", "", "14 tháng", "8 triệu").eligible is None


@pytest.mark.parametrize("wage", ["lương tháng 9.000.000 đồng", "đơn giá sản phẩm 5.000 đồng một cái", "lương 400.000 đồng một ngày"])
def test_only_an_hourly_wage_counts(wage):
    question = f"Tôi {wage}, tăng ca 3 giờ ban ngày ngày nghỉ hằng tuần thì được bao nhiêu?"
    written = wage.split("đồng")[0].split()[-1] + " đồng"
    assert calc_model.facts(overtime(wage=written, time="ban_ngay"), question, "overtime").hourly_wage is None


@pytest.mark.parametrize("extra", ["rồi thêm 2 giờ nữa", "và phụ cấp 20.000 đồng"])
def test_a_left_over_figure_stops_the_reading(extra):
    with pytest.raises(ValueError):
        calc_model.facts(overtime(), f"Lương giờ 50.000 đồng, làm thêm 3 giờ ban đêm ngày nghỉ tuần {extra}, được bao nhiêu?", "overtime")
    with pytest.raises(ValueError):
        facts(SEVERANCE + " Tôi nghỉ không lương 5 tháng.", "severance", "co", "8 năm 8 tháng", "6 năm", "", "8 triệu")


@pytest.mark.parametrize("bad", ["", "không rõ", "[]", "{}", None])
def test_unreadable_reply(bad):
    first = calc_inputs.read(AGREED, "severance")
    assert not first.ready
    assert calc_routing.second(AGREED, "severance", first, lambda *a: bad) == first
    good = reply("severance", "co", "", "", "19 tháng", "8 triệu")
    assert calc_routing.second(AGREED, "severance", first, lambda *a: good).ready


def test_model_never_gets_past_a_story_the_formula_excludes():
    def fail(*args):
        raise AssertionError("The model must not be asked")

    for question in ("Lương giờ 50k, tăng ca khoảng 3 giờ ban đêm ngày nghỉ tuần, bao nhiêu?",
                     "Lương giờ 50k, tăng ca 3 giờ ban đêm ngày nghỉ tuần, công ty đã trả 100k, còn thiếu bao nhiêu?"):
        first = calc_inputs.read(question, "overtime")
        assert first.doubt in calc_routing.STOPS
        assert calc_routing.second(question, "overtime", first, fail) is first


def test_two_readings_that_differ_are_not_used():
    question = "Lương giờ 50k, tăng ca 3 giờ ngày nghỉ hằng tuần, bao nhiêu?"
    first = calc_inputs.read(question, "overtime")
    assert first.missing == ("night",)
    changed = calc_inputs.Reading(calc_inputs.Facts(hours=Decimal(4)), ("night",))
    question += " Tôi làm ban đêm."
    assert calc_routing.second(question, "overtime", first, lambda *a: overtime(wage="50k")).ready
    assert calc_routing.second(question, "overtime", changed, lambda *a: overtime(wage="50k")) == changed


class Reader:
    def __init__(self, want, words, when="hien_tai"):
        self.want, self.words, self.when, self.calls = want, words, when, []

    def __call__(self, messages, grammar, tokens):
        self.calls.append(grammar)
        if grammar == SLOTS:
            return f"lao_dong|wage_overtime|{self.when}|quy_dinh|khong"
        return self.want if grammar == WANT else self.words


def test_router_calculates_what_the_model_read():
    words = reply("severance", "co", "", "", "19 tháng", "8 triệu")
    reader = Reader("tinh_thoi_viec", words)
    router = ModelRouter(reader)
    plan = router.route(AGREED, DAY, confirmed=True)
    assert (plan.action, plan.calculation, plan.facts.net_months) == ("calculate", "severance", 19)
    calls = len(reader.calls)
    assert router.route(AGREED, DAY, confirmed=True) == plan and len(reader.calls) == calls
    # The item is missing, but the question names one calculation and asks for its amount.
    assert ModelRouter(Reader("khac", words)).route(AGREED, DAY).action == "calculate"
    plain = "Toi du dieu kien nhan tro cap thoi viec, thoi gian tinh huong la 19 thang. Luong binh quan 6 thang cuoi 8 trieu. Duoc bao nhieu?"
    assert ModelRouter(Reader("khac", words)).route(plain, DAY).action == "calculate"
    assert ModelRouter(Reader("tinh_thoi_viec", "?")).route(AGREED, DAY).action == "clarify"


@pytest.mark.parametrize("text, action", [("", "calculate"), (" Tôi chưa nhận trợ cấp trước đây.", "calculate"), (" Việc này từ hồi trước.", "clarify"), (" Tôi nghỉ năm ngoái.", "clarify")])
def test_an_unclear_day_means_today_unless_the_past_is_named(text, action):
    words = reply("severance", "co", "8 năm 8 tháng", "6 năm", "", "8 triệu")
    plan = ModelRouter(Reader("tinh_thoi_viec", words, "qua_khu_khong_ro")).route(SEVERANCE + text, DAY)
    assert plan.action == action


@pytest.mark.parametrize("day", ["thứ Bảy", "Chủ nhật"])
def test_a_weekday_name_does_not_say_which_day_is_off(day):
    question = f"Lương giờ 50.000 đồng, {day} tăng ca 3 giờ ban đêm, được bao nhiêu?"
    assert calc_model.facts(overtime(), question, "overtime").day_type is None


def test_a_start_month_is_not_a_whole_year():
    question = "Tôi làm từ tháng 3, việc bình thường, thâm niên chưa đủ năm, đến hết năm được mấy ngày phép?"
    assert facts(question, "annual_leave", "", "binh_thuong", "chưa đủ năm").credited_months is None


def test_rule_questions_are_not_sums():
    assert not calc_routing.is_sum("Làm thêm ban đêm thì hệ số trả lương thế nào?")
    assert calc_routing.is_sum("Lương giờ 40k, tăng ca 3 giờ thì tính thế nào?")


def test_any_other_number_stops_the_model_reading():
    question = "Tôi việc bình thường, tròn 2 năm, nghỉ rải rác 49 ngày. Lấy 12 tháng tính phép thì được mấy ngày?"
    with pytest.raises(ValueError):
        facts(question, "annual_leave", "12 tháng", "binh_thuong", "2 năm")


def test_a_shift_across_night_and_day_is_not_one_rate():
    question = "Lương giờ 50.000 đồng, ngày lễ tôi làm thêm 3 giờ từ lúc còn ban đêm tới ban ngày, được bao nhiêu?"
    assert calc_model.facts(overtime(day="ngay_le"), question, "overtime").night is None


@pytest.mark.parametrize("words, years", [("chưa tròn một năm", 0), ("chưa đủ 5 năm", 0)])
def test_a_denied_length_is_not_a_length(words, years):
    question = f"Em mới vào làm, việc bình thường, {words} ở đây. Tính tới hết năm 2026 em có mấy ngày phép?"
    found = facts(question, "annual_leave", words, "binh_thuong", words)
    assert (found.credited_months, found.completed_years) == (None, years)


def talk(reader, *turns):
    sessions = Conversations(router=ModelRouter(reader))
    key = sessions.open("a")
    return [sessions.turn("a", key, t, DAY).decision for t in turns]


def test_a_whole_sum_is_calculated_in_a_conversation_too():
    text = "Hôm lễ 2/9 tôi tăng ca từ 22h tới 24h, lương giờ 60k, được bao nhiêu tiền?"
    plan = talk(Reader("tinh_lam_them", "?"), text)[0]
    assert (plan.action, plan.facts.hours, plan.facts.day_type) == ("calculate", 2, "holiday")


def test_a_short_reply_completes_the_sum():
    first = "Lương giờ em 52.500đ, tăng ca 3 tiếng ban đêm, được bao nhiêu vậy?"
    asked, done = talk(Reader("tinh_lam_them", "?"), first, "Hôm đó là ngày nghỉ hằng tuần của em.")
    assert (asked.action, asked.missing_facts) == ("clarify", ("day_type",))
    assert (done.action, done.facts.day_type, done.facts.hourly_wage) == ("calculate", "weekly_rest", 52500)
