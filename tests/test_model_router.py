from datetime import date
from threading import Event, Thread

import pytest

from src.rag import router_checklist, router_private, router_slots
from src.rag.conversation import CALCULATION_CASES, Conversations, StaleTurn, clarify_reply
from src.rag.model_router import CACHE, ModelRouter
from src.rag.query_router import Facts, QueryRouter

DAY = date(2026, 12, 26)
RULES = QueryRouter()


class Model:
    """Fixed replies in place of the local model."""

    def __init__(self, want="khac", line="lao_dong|wage_overtime|hien_tai|quy_dinh|khong"):
        self.want, self.line, self.calls = want, line, 0

    def __call__(self, messages, grammar, max_tokens):
        self.calls += 1
        if grammar is router_private.GRAMMAR:
            return "luat"
        assert grammar in (router_slots.GRAMMAR, router_checklist.GRAMMAR)
        return self.line if grammar is router_slots.GRAMMAR else self.want


def talk(model, *turns):
    sessions = Conversations(router=ModelRouter(model, rules=RULES))
    key = sessions.open("a")
    return [sessions.turn("a", key, t, DAY) for t in turns]


def test_complete_inputs_go_to_the_calculator():
    model = Model("tinh_lam_them")
    plan = ModelRouter(model, rules=RULES).route("Lương giờ 40k, em OT 2 tiếng rưỡi ban ngày ngày thường, được bao nhiêu?", DAY)
    assert (plan.action, plan.calculation, plan.facts.hours) == ("calculate", "overtime", 2.5)
    assert plan.needs_evidence and plan.applicable_date == DAY


@pytest.mark.parametrize("line,want", [
    ("không đúng dạng", "khac"), ("a|b|c|d|e", "khac"), (None, "khac"), (5, "khac"),
    ("lao_dong|leave|2026-13|quy_dinh|khong", "khac"),
    ("lao_dong|leave|hien_tai|quy_dinh|khong", "không có mã này"),
    ("lao_dong|leave|hien_tai|quy_dinh|khong", None),
])
def test_bad_model_text_falls_back_to_the_rules(line, want):
    text = "Lao động thử việc được trả lương ít nhất bao nhiêu phần trăm?"
    assert ModelRouter(Model(want, line), rules=RULES).route(text, DAY) == RULES.route(text, DAY)


@pytest.mark.parametrize("problem", [ConnectionError, RuntimeError("decode failed"), TypeError])
def test_unavailable_model_falls_back_and_is_asked_again(problem):
    calls = []

    def down(*_):
        calls.append(1)
        raise problem

    router = ModelRouter(down, rules=RULES)
    text = "Thời gian thử việc của kế toán có bằng đại học là bao lâu?"
    assert router.route(text, DAY) == router.route(text, DAY) == RULES.route(text, DAY)
    assert len(calls) == 2


def test_replies_are_reused_and_bounded():
    model = Model()
    router = ModelRouter(model, rules=RULES)
    for _ in range(3):
        router.route("Tiền lương thử việc thế nào?", DAY)
    assert model.calls == 2
    for i in range(CACHE + 5):
        router.route(f"Tiền lương thử việc bậc {i} thế nào?", DAY)
    assert len(router._cache) == CACHE


def test_scope_comes_from_the_model():
    plan = ModelRouter(Model(line="khac|none|hien_tai|quy_dinh|khong"), rules=RULES).route("Lương hưu có phải chia khi ly hôn không?", DAY)
    assert plan.action == "out_of_scope" and not plan.needs_evidence


def test_exact_lookup_keeps_the_rules():
    model = Model(line="khac|none|hien_tai|quy_dinh|khong")
    text = "Điều 23 Bộ luật Lao động 2019"
    assert ModelRouter(model, rules=RULES).route(text, DAY) == RULES.route(text, DAY)
    assert model.calls == 0


def test_date_before_coverage_is_not_answered():
    plan = ModelRouter(Model(line="lao_dong|wage_overtime|2010|quy_dinh|khong"), rules=RULES).route("Năm 2010 lương thử việc bằng bao nhiêu?", DAY)
    assert plan.action == "abstain" and not plan.needs_evidence


@pytest.mark.parametrize(
    "want,turns,facts",
    [
        ("tinh_lam_them", ("Lương giờ 40k, làm thêm 3 tiếng ngày thường thì được bao nhiêu?", "Ban ngày"), dict(hourly_wage=40000, hours=3, night=False)),
        ("tinh_lam_them", ("Tôi làm thêm 3 tiếng hôm lễ, ban ngày, được bao nhiêu tiền?", "đơn giá giờ 50.000 đồng"), dict(hourly_wage=50000, day_type="holiday")),
        ("tinh_phep_nam", ("Năm nay tôi làm đủ 12 tháng, thâm niên 6 năm, có mấy ngày phép?", "công việc bình thường"), dict(credited_months=12, completed_years=6)),
        ("tinh_thoi_viec", ("Hết hạn hợp đồng, lương bình quân 6 tháng cuối 10 triệu, trợ cấp thôi việc của tôi bao nhiêu?", "3 năm chưa đóng BHTN"), dict(net_months=36, eligible=True)),
    ],
)
def test_missing_input_can_follow_in_the_next_turn(want, turns, facts):
    first, second = talk(Model(want), *turns)
    assert first.decision.action == "clarify" and first.decision.missing_facts
    assert second.decision.action == "calculate"
    assert {k: getattr(second.decision.facts, k) for k in facts} == facts


def test_correction_changes_only_that_input():
    *_, last = talk(Model("tinh_lam_them"), "Lương giờ 40k, làm thêm 3 tiếng ngày thường thì được bao nhiêu?", "Ban ngày", "Sửa thành 5 giờ")
    assert (last.decision.action, last.decision.facts.hours, last.decision.facts.hourly_wage) == ("calculate", 5, 40000)


def test_doubtful_number_does_not_survive_into_the_next_turn():
    first, second = talk(Model("tinh_lam_them"), "Lương giờ 40k, làm thêm khoảng 2 tiếng ngày thường thì được bao nhiêu?", "Ban ngày")
    assert first.decision.action == second.decision.action == "clarify"
    assert first.state.facts.hours is None


def test_case_outside_the_formula_says_why():
    plan = ModelRouter(Model("tinh_lam_them"), rules=RULES).route("Lương giờ 40k, tôi làm thêm 2 giờ ban ngày ngày thường, công ty đã trả một nửa, còn thiếu bao nhiêu?", DAY)
    assert plan.reason == "calculation_already_paid"
    assert CALCULATION_CASES[plan.reason] in clarify_reply(plan.reason, plan.missing_facts)


def test_untyped_fact_joins_the_earlier_question():
    first, second = talk(Model("so_thang_that_nghiep"), "Tôi được hưởng trợ cấp thất nghiệp mấy tháng?", "Tôi đóng được 40 tháng")
    assert first.decision.action == "clarify" and second.decision.action == "answer"
    assert "40 tháng" in second.decision.query.original_query and "mấy tháng" in second.decision.query.original_query


def test_facts_given_by_the_caller_complete_the_question():
    facts = Facts(night=False)
    plan = ModelRouter(Model("tinh_lam_them"), rules=RULES).route("Lương giờ 40k, tôi làm thêm 2 giờ ngày lễ được bao nhiêu?", DAY, facts=facts, confirmed=True)
    assert plan.action == "calculate"


@pytest.mark.parametrize(
    "text,action,day",
    [
        ("Ngày 01/01/2010 lương thử việc bằng bao nhiêu?", "abstain", date(2010, 1, 1)),
        ("Từ ngày 01/01/2010 đến ngày 01/03/2010 lương thử việc bằng bao nhiêu?", "abstain", date(2010, 1, 1)),
        ("Hôm qua tôi thử việc, lương ít nhất bao nhiêu phần trăm?", "answer", date(2026, 12, 25)),
        ("Năm 2010 lương thử việc bằng bao nhiêu?", "clarify", None),
        ("Lương ngày 01/02/2022 và ngày 05/06/2023 trả chậm thì sao?", "clarify", None),
        ("Từ ngày 01/01/2010, lương thử việc được tính thế nào?", "abstain", date(2010, 1, 1)),
        ("Hôm kia tôi thử việc, lương ít nhất bao nhiêu phần trăm?", "answer", date(2026, 12, 24)),
        ("Tôi vào làm năm 2012, bị nợ lương thử việc năm 2013 thì sao?", "clarify", None),
        # These dates are background, so the model's "today" stands.
        ("Tôi vào làm ngày 01/03/2015, lương thử việc bằng bao nhiêu?", "answer", DAY),
        ("Tôi sinh ngày 02/03/1990, lương thử việc bằng bao nhiêu?", "answer", DAY),
        ("Theo Bộ luật Lao động năm 2019 lương thử việc bằng bao nhiêu?", "answer", DAY),
    ],
)
def test_written_date_is_never_replaced_by_today(text, action, day):
    plan = ModelRouter(Model(), rules=RULES).route(text, DAY)
    assert (plan.action, plan.applicable_date) == (action, day)


OVERTIME = "Lương giờ 40k, tôi làm thêm 2 giờ ngày thường được bao nhiêu?"
BONUS = "Lương giờ 40k, tôi làm thêm 2 giờ ngày thường, cộng thêm 500k được bao nhiêu?"


@pytest.mark.parametrize(
    "turns,reason",
    [
        ((OVERTIME, "Vợ tôi làm ban ngày"), "calculation_several_people"),
        ((OVERTIME, "Đồng nghiệp làm ban ngày"), "calculation_several_people"),
        ((OVERTIME, "Chị Lan làm ban ngày"), "calculation_several_people"),
        ((OVERTIME, "Người yêu tôi làm ban ngày"), "calculation_several_people"),
        ((OVERTIME, "Ban ngày, công ty đã trả một nửa"), "calculation_already_paid"),
        ((OVERTIME, "Ban ngày, cộng thêm 500k"), "calculation_unread_number"),
        # The same value as the wage is still a separate sum.
        ((OVERTIME, "Ban ngày, thêm phụ cấp 40k"), "calculation_unread_number"),
        ((BONUS.replace("500k", "40k"), "Ban ngày"), "calculation_unread_number"),
        ((BONUS, "Ban ngày"), "calculation_unread_number"),
    ],
)
def test_later_message_is_checked_like_the_question(turns, reason):
    *_, last = talk(Model("tinh_lam_them"), *turns)
    assert (last.decision.action, last.decision.reason) == ("clarify", reason)
    assert last.state.facts.night is None
    assert CALCULATION_CASES[reason] in clarify_reply(reason, last.decision.missing_facts)


@pytest.mark.parametrize(
    "turns,facts",
    [
        ((OVERTIME, "Vợ tôi làm ban ngày", "Tôi làm ban ngày"), dict(hours=2, night=False)),
        ((OVERTIME, "Dạ em làm ban ngày ạ"), dict(night=False)),
        ((OVERTIME, "Công ty cho tôi làm ban ngày"), dict(night=False)),
        ((BONUS, "Ban ngày", "Lương giờ 40.000 đồng, tôi làm 2 giờ, ngày thường, ban ngày"), dict(hours=2, night=False)),
        (("Tôi làm thêm 2 giờ ngày thường, 40k, được bao nhiêu?", "40k một giờ, ban ngày"), dict(hourly_wage=40000)),
        ((OVERTIME, "Ban ngày", "Sửa lương giờ thành 50k"), dict(hourly_wage=50000, hours=2)),
        (("Lương giờ 40k, tôi làm thêm 2 giờ ban đêm ngày thường được bao nhiêu?", "Không"), dict(night=True, prior_daytime_overtime=False)),
    ],
)
def test_calculation_can_still_be_completed(turns, facts):
    *_, last = talk(Model("tinh_lam_them"), *turns)
    assert last.decision.action == "calculate"
    assert {k: getattr(last.decision.facts, k) for k in facts} == facts


def test_new_topic_is_not_added_to_a_waiting_calculation():
    *_, last = talk(Model("tinh_lam_them"), OVERTIME, "Tôi muốn nghỉ việc")
    assert last.decision.calculation is None and "làm thêm" not in last.state.intent


def test_fact_about_someone_else_keeps_its_owner():
    *_, last = talk(Model("luong_toi_thieu"), "Lương tối thiểu của tôi là bao nhiêu?", "Vợ tôi ở vùng 2")
    assert "Vợ tôi" in last.decision.query.original_query


@pytest.mark.parametrize("text,stale", [("Tôi đóng được 40 tháng", True), ("Lương thử việc thấp nhất là bao nhiêu?", False)])
def test_reply_is_not_moved_to_a_newer_question(text, stale):
    waiting, go = Event(), Event()

    class Slow(Model):
        def __call__(self, messages, grammar, max_tokens):
            if text in messages[-1]["content"]:
                waiting.set()
                assert go.wait(10)
            return super().__call__(messages, grammar, max_tokens)

    sessions = Conversations(router=ModelRouter(Slow("so_thang_that_nghiep"), rules=RULES))
    key = sessions.open("a")
    sessions.turn("a", key, "Tôi được hưởng trợ cấp thất nghiệp mấy tháng?", DAY)
    result = []

    def late():
        try:
            result.append(sessions.turn("a", key, text, DAY))
        except StaleTurn as problem:
            result.append(problem)

    worker = Thread(target=late)
    worker.start()
    assert waiting.wait(10)
    newer = sessions.turn("a", key, "Tôi được nghỉ ốm tối đa mấy ngày?", DAY)
    go.set()
    worker.join(10)
    assert isinstance(result[0], StaleTurn) == stale
    if stale:
        assert sessions.state("a", key) == newer.state
    else:
        assert "nghỉ ốm" not in result[0].state.intent


@pytest.mark.parametrize(
    "question,line,want,action",
    [
        # Only one reading saw a dispute, and nothing in the words is contested.
        ("Cai thầu bỏ trốn không trả lương. Tôi đòi ai được?", "phan_xu", "khac", "answer"),
        ("Tôi bị khiển trách mà thấy oan. Tôi có thể làm gì?", "phan_xu", "chung_cu", "answer"),
        ("Tôi và tổ trưởng khai khác nhau. Tôi nên làm gì?", "phan_xu", "chung_cu", "escalate"),
        ("Hai bên đưa bảng lương lệch nhau, bảng nào đúng?", "phan_xu", "khac", "escalate"),
        ("Ai nói thật trong vụ này?", "phan_xu", "chung_cu", "escalate"),
        ("Đăng ký nội quy lao động cần giấy tờ gì?", "tai_lieu_rieng", "tai_lieu", "answer"),
        ("Nội quy công ty tôi quy định phải gửi đơn trước mấy ngày?", "tai_lieu_rieng", "tai_lieu", "abstain"),
        ("Đăng ký phép trước mấy ngày? Tôi không có bản quy chế.", "tai_lieu_rieng", "tai_lieu", "abstain"),
    ],
)
def test_refusal_needs_both_readings_or_the_user_s_own_words(question, line, want, action):
    replies = iter([f"lao_dong|wage_overtime|hien_tai|{line}|khong", want])
    router = ModelRouter(lambda *_: next(replies))
    assert router.route(question, date(2026, 12, 26)).action == action


def test_pension_rate_does_not_need_the_wage():
    replies = iter(["lao_dong|social_insurance|hien_tai|quy_dinh|khong", "tien_bao_hiem"])
    router = ModelRouter(lambda *_: next(replies))
    question = "Tôi là nam, đóng BHXH 25 năm. Tỷ lệ hưởng lương hưu của tôi là bao nhiêu?"
    assert router.route(question, date(2026, 12, 26)).action == "answer"


@pytest.mark.parametrize(
    "question,line,want,action",
    [
        # The second call picked a nearby item that would ask for facts nobody needs.
        ("Tôi bị khiển trách, sau mấy tháng thì hết kỷ luật?", "quy_dinh", "bi_cham_dut_dung_sai", "answer"),
        ("Công ty sa thải tôi trái luật thì phải đền gì?", "quy_dinh", "bi_cham_dut_dung_sai", "answer"),
        ("Tôi bị cho nghỉ trái luật nhưng không muốn quay lại, được đền gì?", "quy_dinh", "bi_cham_dut_dung_sai", "answer"),
        ("Công ty cắt lương tôi thay cho kỷ luật. Làm vậy được không?", "phan_xu", "bi_cham_dut_dung_sai", "answer"),
        ("Bố tôi mất khi còn hai tháng lương hưu chưa lĩnh. Gia đình có được nhận không?", "quy_dinh", "tuoi_nghi_huu", "answer"),
        ("Đang nhận trợ cấp thất nghiệp mà tôi đi học nghề thì được hỗ trợ mấy tháng?", "quy_dinh", "so_thang_that_nghiep", "answer"),
        ("Tôi xin bản sao hồ sơ thì ai trả tiền photo?", "phan_xu", "chung_cu", "answer"),
        # The same items when the question does ask for them.
        ("Sếp nói mai tôi khỏi đi làm. Như thế có trái luật không?", "quy_dinh", "bi_cham_dut_dung_sai", "clarify"),
        ("Công ty sa thải tôi như vậy là đúng hay sai?", "phan_xu", "bi_cham_dut_dung_sai", "clarify"),
        ("Mẹ tôi tới tuổi hưu chưa?", "ca_nhan", "tuoi_nghi_huu", "clarify"),
        ("Tôi được hưởng trợ cấp thất nghiệp mấy tháng?", "ca_nhan", "so_thang_that_nghiep", "clarify"),
        # The user's own paper, and the law on such papers.
        ("Theo hợp đồng đào tạo tôi đã ký thì phải làm lại bao nhiêu năm?", "ca_nhan", "khac", "abstain"),
        ("Thưởng Tết của công ty em năm nay là bao nhiêu?", "tinh_toan", "khac", "abstain"),
        ("Hợp đồng của tôi ghi 12 tháng, muốn nghỉ thì báo trước mấy ngày?", "quy_dinh", "bao_truoc", "answer"),
        ("Nội quy công ty tôi phạt tiền người đi trễ, có được không?", "quy_dinh", "khac", "answer"),
    ],
)
def test_item_is_kept_only_when_the_question_asks_for_it(question, line, want, action):
    replies = iter([f"lao_dong|termination|hien_tai|{line}|khong", want])
    assert ModelRouter(lambda *_: next(replies)).route(question, DAY).action == action


@pytest.mark.parametrize(
    "question,scope,line,want,action",
    [
        ("Tôi vừa thuê người giúp việc. Có phải báo phường không?", "khac", "quy_dinh", "khac", "answer"),
        ("Tôi giúp việc theo tháng, muốn nghỉ thì báo chủ nhà trước mấy ngày?", "khac", "ca_nhan", "bao_truoc", "answer"),
        ("Tôi kiện công ty nợ tiền thưởng, khả năng thắng là bao nhiêu?", "khac", "phan_xu", "chung_cu", "escalate"),
        ("Hàng xóm kiện tôi vụ ranh đất, khả năng tôi thắng bao nhiêu?", "khac", "phan_xu", "chung_cu", "out_of_scope"),
        ("Chủ nhà cho tôi thuê phòng đòi tăng giá, có được không?", "khac", "quy_dinh", "khac", "out_of_scope"),
        ("Lương tôi 20 triệu thì đóng thuế thu nhập cá nhân bao nhiêu?", "lao_dong", "tinh_toan", "khac", "out_of_scope"),
    ],
)
def test_household_work_and_wage_cases_are_in_scope(question, scope, line, want, action):
    replies = iter([f"{scope}|none|hien_tai|{line}|khong", want])
    assert ModelRouter(lambda *_: next(replies)).route(question, DAY).action == action


@pytest.mark.parametrize(
    "question,place,action,calls",
    [
        ("Theo danh sách của công ty thì tôi lên xe tuyến nào?", "giay_to", "abstain", 3),
        ("Phụ lục hợp đồng của tôi có gì mới không?", "luat", "answer", 3),
        ("Phụ lục hợp đồng của tôi có gì mới không?", "không rõ", "answer", 3),
        ("Phu luc hop dong cua toi tang luong tu ngay nao? Toi chua gui phu luc.", "giay_to", "abstain", 3),
        # The third call is wrong about one in five ordinary questions, so these never reach it.
        ("Lương thử việc bằng bao nhiêu phần trăm lương chính thức?", "giay_to", "answer", 2),
        ("Nội quy công ty tôi phạt tiền người đi trễ, có được không?", "giay_to", "answer", 2),
        ("Tôi có phải trả tiền xe khi chị giúp việc hết hợp đồng không?", "giay_to", "answer", 2),
    ],
)
def test_third_call_reads_only_questions_about_a_paper(question, place, action, calls):
    asked = []

    def read(messages, grammar, max_tokens):
        asked.append(grammar)
        return {router_slots.GRAMMAR: "lao_dong|contract_probation|hien_tai|quy_dinh|khong",
                router_checklist.GRAMMAR: "khac"}.get(grammar, place)

    router = ModelRouter(read)
    assert router.route(question, DAY).action == action
    assert len(asked) == calls
    if place in ("luat", "giay_to"):
        router.route(question, DAY)
        assert len(asked) == calls  # all replies are kept


@pytest.mark.parametrize(
    "question,want",
    [
        ("Lương công việc tôi đang thử là 12 triệu. Lương thử việc tối thiểu là bao nhiêu?", "luong_toi_thieu"),
        ("Tôi triệt sản tại bệnh viện thì được nghỉ tối đa bao nhiêu ngày?", "so_ngay_nghi_om"),
        ("Giới hạn làm thêm mỗi ngày của tôi là mấy tiếng?", "tinh_lam_them"),
    ],
)
def test_limits_and_shares_need_no_personal_facts(question, want):
    replies = iter(["lao_dong|leave|hien_tai|ca_nhan|khong", want])
    assert ModelRouter(lambda *_: next(replies)).route(question, DAY).action == "answer"
