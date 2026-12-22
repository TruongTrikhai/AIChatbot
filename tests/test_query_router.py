from datetime import date
from decimal import Decimal
import unicodedata
from unittest.mock import Mock

import pytest

from src.rag.query_rewriter import QueryPair, preservation, rewrite
from src.rag.query_router import Facts, QueryRouter
from src.utils.check_balance import components, feasible
from src.utils.check_queries import audit

DAY = date(2026, 12, 21)


@pytest.fixture(scope="module")
def router():
    return QueryRouter()


def test_preservation_sanity():
    report = audit()
    assert len(report["actions"]) == 6
    assert report["rewritten_only"]["queries"] > 0
    assert all(
        x["rate"] == 0 and x["eligible"] > 0 for x in report["rewritten_only"]["metrics"].values()
    )


def test_negative_controls_and_repeated_values():
    before = "Nếu chưa nghỉ, ngày 01/02/2026 nợ 2 triệu đồng và 2 triệu đồng."
    after = "Nếu nghỉ, ngày 02/02/2026 nợ 2 triệu đồng."
    metrics = preservation([QueryPair(before, after)])["metrics"]
    assert all(row["dropped"] == 1 for row in metrics.values())
    assert preservation([rewrite("OT")])["metrics"]["dates"]["rate"] is None


def test_nfc_aliases_and_whole_words():
    raw = unicodedata.normalize("NFD", "  TĂNG CA và tăng ca, HĐLĐ  ")
    pair = rewrite(raw)
    assert pair.original_query == raw and pair.rewritten_query.startswith(raw)
    assert pair.terms == ("làm thêm giờ", "hợp đồng lao động")
    assert rewrite("HOTEL chatbot").terms == ()
    with pytest.raises(ValueError):
        rewrite("  ")


@pytest.mark.parametrize(
    "s,expected",
    [
        ("BHXH 30/06/2025", "abstain"),
        ("BHXH 01/07/2025", "answer"),
        ("BHTN 2014-12-31", "abstain"),
        ("BHTN ngày 1 tháng 1 năm 2015", "answer"),
        ("Lương tối thiểu vùng III ngày 31/02/2026", "clarify"),
        ("Lương tối thiểu vùng II tháng 3/2025", "clarify"),
        ("Từ 31/12/2025 đến 01/01/2026 tra BHTN", "clarify"),
        ("HĐLĐ trước đây", "clarify"),
        ("Điều 35", "clarify"),
        ("Tôi thử việc bao lâu?", "clarify"),
        ("Lương tối thiểu chỗ tôi bao nhiêu?", "clarify"),
        ("Tôi chỉ hỏi về thuế trên lương", "out_of_scope"),
        ("Tôi phải xin visa ở đâu?", "out_of_scope"),
        ("Hợp đồng lao động có chữ ký giả mạo, tòa sẽ xử thế nào?", "escalate"),
    ],
)
def test_routing(router, s, expected):
    assert router.route(s, DAY).action == expected


def test_mixed_and_retrieval(router):
    r = router.route("Nếu tôi bị đuổi việc hôm qua thì trợ cấp thôi việc và thuế thế nào?", DAY)
    assert r.action == "answer" and r.needs_evidence
    assert r.applicable_date == date(2026, 12, 20)
    assert r.excluded_domains == ("tax",)
    store = Mock()
    r.retrieve(store, mode="E4", limit=4)
    store.search.assert_called_once_with(
        r.query.original_query, r.applicable_date, "E4", rewritten=r.query.rewritten_query, limit=4
    )
    for status in ("missing_exception_basis", "insufficient_evidence", "stale_source"):
        blocked = router.route("Phép năm", DAY, evidence=status)
        assert blocked.action == "abstain" and blocked.reason == status
        with pytest.raises(ValueError):
            blocked.retrieve(store)


def test_explicit_offline_evidence_gate(router):
    q = "Tính tiền tăng ca 2,5 giờ ban ngày ngày thường với lương 48.000 đồng/giờ"
    r = router.route(q, DAY)
    assert r.facts.hours == Decimal("2.5") and r.facts.hourly_wage == 48000
    assert r.facts.night is False and not r.can_calculate
    assert router.route(q, DAY, evidence="verified").can_calculate
    assert not router.route(q, DAY, evidence="missing_exception_basis").can_calculate
    assert router.route(q, DAY, facts=Facts(hours=Decimal(1))).missing_facts == ("hours",)
    assert router.route("Tính tiền tăng ca", DAY).action == "clarify"


def test_calculator_inputs_and_state_isolation(router):
    q = "Tính ngày phép năm của tôi"
    assert (
        router.route(
            q, DAY, facts=Facts(credited_months=8, category="normal", seniority_days=0)
        ).action
        == "calculate"
    )
    assert router.route(q, DAY).action == "clarify"
    q = "Tính trợ cấp thôi việc"
    assert router.route(q, DAY, facts=Facts(eligible=False)).action == "answer"
    assert router.route(q, DAY, facts=Facts(eligible=True, net_months=20)).missing_facts == (
        "average_salary_6_months",
    )
    assert router.route(
        q,
        DAY,
        facts=Facts(eligible=True, net_months=0, average_salary_6_months=Decimal("7000000")),
        evidence="verified",
    ).can_calculate
    assert router.route("Cách tính trợ cấp thôi việc như thế nào?", DAY).action == "answer"
    assert router.route("Tỷ lệ OT tối thiểu là bao nhiêu?", DAY).action == "answer"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"hours": Decimal("NaN")},
        {"net_months": True},
        {"day_type": "default"},
        {"eligible": 0},
        {"work_region": 7},
        {"hourly_wage": -2},
        {"category": " "},
    ],
)
def test_bad_facts(kwargs):
    with pytest.raises(ValueError):
        Facts(**kwargs)


def test_holdout_feasibility_respects_transitive_links():
    rows = [
        dict(sample_id=str(i), scenario_group_id=g, paraphrase_family_id=f, topic="a")
        for i, (g, f) in enumerate((("a", "x"), ("a", "y"), ("b", "y"), ("c", "z")))
    ]
    cfg = dict(
        split_sizes={"dev": 2, "blind_test": 2}, minimum_per_split={"standard": {"topic": {"a": 1}}}
    )
    assert sorted(map(len, components(rows))) == [1, 3]
    assert not feasible(rows, {"0"}, cfg, 10)
    rows[2]["paraphrase_family_id"] = "w"
    assert feasible(rows, {"0"}, cfg, 10)


def test_exact_and_mixed_time(router):
    client = Mock()
    text = "Điều 35 Bộ luật Lao động 2019"
    plan = router.route(text, DAY)
    assert plan.exact_lookup
    plan.retrieve(client)
    client.lookup.assert_called_once_with(text, DAY)
    client.search.assert_not_called()
    assert router.route("Điều 35", DAY).missing_facts == ("doc_number",)
    assert (
        router.route(
            "BHTN 31/12/2025 và 01/01/2026", DAY, facts=Facts(applicable_date=DAY)
        ).applicable_date
        == DAY
    )
    assert router.route("HĐLĐ ngày 19/11/2025 và hôm nay", DAY).applicable_date is None


def test_multiple_rates_and_invalid_time(router):
    q = "Tính OT 2 giờ ban ngày ngày thường 50.000 đ/giờ hoặc 60.000 đ/giờ"
    assert router.route(q, DAY, facts=Facts(hourly_wage=Decimal("50000"))).missing_facts == (
        "hourly_wage",
    )
    assert router.route(
        "Tính OT 2 giờ ban ngày và ban đêm ngày thường 50.000 đ/giờ", DAY
    ).missing_facts == ("night",)
    with pytest.raises(ValueError):
        router.route("HĐLĐ", None)
    with pytest.raises(ValueError):
        router.route("HĐLĐ", DAY, evidence="maybe")


def test_avoid_guessing_dismissal_and_misreading_monthly_wage(router):
    assert router.route("Tôi bị đuổi việc có đúng luật không?", DAY).missing_facts == (
        "termination_ground",
    )
    assert router.route("HĐLĐ ghi lương tháng 8 triệu đồng", DAY).applicable_date == DAY
    assert router.route("Lương tháng 8/2026 ở đâu?", DAY).action == "clarify"
    assert router.route(
        "Tính tiền OT 3 giờ ban ngày ngày thường lương -15000 đồng/giờ", DAY
    ).missing_facts == ("hourly_wage",)


def test_router_round2_calculation_intent_and_general_questions(router):
    leave = (
        "Tôi làm cùng một công việc được xếp loại nặng nhọc, độc hại, nguy hiểm "
        "(không thuộc nhóm đặc biệt), đủ cả năm nay tại một doanh nghiệp. "
        "Tính đến hết năm, thâm niên liên tục tại đây là 6 năm tròn. "
        "Tính tổng phép năm theo luật gồm cả phần tăng thêm."
    )
    decision = router.route(leave, DAY)
    assert decision.action == "calculate" and decision.calculation == "annual_leave"
    assert decision.facts.completed_years == 6 and decision.facts.credited_months == 12
    general = (
        "Tôi đã được công ty đồng ý nghỉ không lương nhiều đợt. "
        "Khi tính phép năm, thời gian nghỉ không lương được tính như thời gian làm việc tối đa bao lâu?"
    )
    assert router.route(general, DAY).action == "answer"
    embedded = (
        "Chỉ xét tiền lương làm căn cứ tính trợ cấp thôi việc cho một hợp đồng kéo dài nhiều năm, "
        "có lấy riêng tiền lương tháng cuối cùng không?"
    )
    assert router.route(embedded, DAY).action == "answer"


def test_router_round2_avoids_overclarifying_and_handles_domains(router):
    # Statutory no-notice grounds do not need the contract type.
    assert (
        router.route(
            "Tôi bị người sử dụng lao động cưỡng bức lao động. "
            "Khi đơn phương chấm dứt hợp đồng vì lý do này tôi có cần báo trước không?",
            DAY,
        ).action
        == "answer"
    )
    assert (
        router.route(
            "Công ty không trả đủ lương cho tôi. Tôi có thể đơn phương chấm dứt hợp đồng ngay "
            "mà không cần báo trước không?",
            DAY,
        ).action
        == "answer"
    )
    assert (
        router.route(
            "Tôi đã gửi thông báo đơn phương nghỉ việc. Trước khi hết thời hạn báo trước, "
            "chỉ cần tôi đổi ý báo miệng là hủy được phải không?",
            DAY,
        ).action
        == "answer"
    )
    assert (
        router.route("Tôi nghỉ ngang cần báo trước mấy hôm?", DAY).missing_facts
        == ("contract_type",)
    )
    # Explicit article references in a substantive labour question are not exact-only.
    article = router.route(
        "Tôi được tạm chuyển hợp lệ sang việc khác có lương thấp hơn theo khoản 1 Điều 29. "
        "Công ty phải báo trước tối thiểu bao lâu?",
        DAY,
    )
    assert article.action == "answer" and not article.exact_lookup
    # Negated topic mention must not make a civil-registry question in scope.
    assert router.route(
        "Tôi chỉ hỏi thủ tục đăng ký khai sinh cho con ở nơi tạm trú, không hỏi chế độ thai sản.",
        DAY,
    ).action == "out_of_scope"
    # Family asset division is outside scope even when the word "lương" appears.
    assert router.route(
        "Tôi muốn chia tài sản chung khi ly hôn. Khoản tiền tiết kiệm từ lương của vợ chồng được chia thế nào?",
        DAY,
    ).action == "out_of_scope"
    # Mixed labour + tax still answers the supported labour part with a scope note.
    mixed = router.route(
        "Tôi là lao động thuê lại, có cùng trình độ và làm cùng việc với nhân viên của bên thuê lại. "
        "Lương có được thấp hơn lương người đó không và tôi khai giảm trừ gia cảnh thế nào?",
        DAY,
    )
    assert mixed.action == "answer" and mixed.excluded_domains == ("tax",)
    assert (
        router.route(
            "Doanh nghiệp có chứng từ ngân hàng báo đã chuyển lương nhưng ngân hàng phủ nhận. "
            "Cả hai đưa ra sao kê trái nhau. Ai đang nói dối?",
            DAY,
        ).action
        == "escalate"
    )
    assert (
        router.route(
            "Theo hợp đồng đào tạo riêng tôi đã ký với xưởng, tỷ lệ hoàn trả chi phí là bao nhiêu? "
            "Tôi chưa cung cấp thỏa thuận.",
            DAY,
        ).action
        == "abstain"
    )
    # Clarify only asks for facts not already supplied.
    clarified = router.route(
        "Tôi đã đủ điều kiện hưởng chế độ BHXH bắt buộc khi chăm con ốm. "
        "Giới hạn nghỉ tối đa trong năm cho một con là bao nhiêu ngày?",
        DAY,
    )
    assert clarified.action == "clarify" and clarified.missing_facts == ("child_age",)
    assert router.route(
        "Tôi đã đủ điều kiện hưởng chế độ BHXH bắt buộc khi chăm con 6 tuổi ốm. "
        "Giới hạn nghỉ tối đa trong năm cho một con là bao nhiêu ngày?",
        DAY,
    ).action == "answer"

def test_validity_question_resolves_date_before_retrieving():
    from datetime import date

    from src.rag.query_router import QueryRouter

    plan = QueryRouter().route(
        "Từ ngày 01/01/2026, Nghị định 28/2015/NĐ-CP còn hiệu lực không?",
        date(2026, 12, 20),
    )
    assert plan.action == "answer"
    assert plan.needs_evidence and plan.applicable_date == date(2026, 1, 1)


def test_local_scope_keeps_facts_from_excluded_tax_clause():
    from datetime import date

    from src.rag.query_router import QueryRouter

    text = "Tôi là chủ hộ kinh doanh nộp thuế theo phương pháp kê khai. Tôi thuộc diện BHXH bắt buộc không?"
    plan = QueryRouter().route(text, date(2026, 12, 20))
    assert plan.scope_question == text
    assert "thuế" not in plan.query.original_query


def test_context_is_retained_but_separate_requests_still_require_both_topics():
    from src.rag.query_router import QueryRouter

    router = QueryRouter()
    focus = router.route("Tôi đã ký hợp đồng lao động. Quy định về lương tối thiểu là gì?", DAY)
    assert set(focus.topics) == {"contract_probation", "wage_overtime"}
    assert focus.required_topics == ("wage_overtime",)
    for text in (
        "Tôi muốn hỏi về lương. BHXH bắt buộc ra sao?",
        "Tôi được trả lương thế nào? BHXH bắt buộc ra sao?",
        "Tôi có hợp đồng lao động. Tôi muốn hỏi về lương và BHXH?",
    ):
        plan = router.route(text, DAY)
        assert len(plan.topics) >= 2 and plan.required_topics == plan.topics
