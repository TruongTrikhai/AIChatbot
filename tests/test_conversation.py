"""Public, synthetic multi-turn regressions. No benchmark labels or user records."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal

import pytest

from src.rag.conversation import Conversations, StaleTurn
from src.rag.query_router import Facts
from src.utils.check_queries import DAY, SAMPLES


@pytest.fixture
def ask():
    sessions = Conversations()
    key = sessions.open("a")

    def step(text, today=DAY, **kwargs):
        return sessions.turn("a", key, text, today, **kwargs)

    return step


@pytest.mark.parametrize(("expected", "query"), SAMPLES)
def test_six_actions_through_session(ask, expected, query):
    turn = ask(query)
    assert turn.utterance == query
    assert turn.decision.action == expected
    assert turn.state.missing_facts == turn.decision.missing_facts
    assert not turn.decision.can_calculate


def test_answer_contract_preserves_absolute_date_and_conditions(ask):
    text = "Nếu tôi nghỉ ngang hôm qua thì cần báo trước mấy ngày? Tôi làm 2 năm 3 tháng, lương 10 triệu."
    first = ask(text)
    assert first.state.missing_facts == ("contract_type",)
    assert first.state.facts.tenure_months == 27
    second = ask("HĐLĐ không xác định thời hạn", DAY + timedelta(days=1))
    assert second.decision.action == "answer"
    assert second.state.applicable_date == DAY - timedelta(days=1)
    q = second.decision.query.rewritten_query
    assert all(x in q for x in ("nếu", "không xác định thời hạn", "2026-12-20", "10000000", "27"))
    assert "hôm qua" not in q
    third = ask("Nhầm, lương là 12,5 triệu")
    assert third.state.facts.salary_vnd == 12500000
    assert first.state.facts.salary_vnd == 10000000
    again = ask("Tính lại")
    assert again.state.facts == third.state.facts
    assert "12500000" in again.decision.query.rewritten_query
    for field in vars(again.decision.query).values():
        assert "10000000" not in field and "10 triệu" not in field


def test_unconfirmed_conflict_blocks_retrieval_until_resolved(ask):
    first = ask("Hỏi về nghỉ phép. Tôi làm 2 năm, lương 10 triệu")
    conflict = ask("Tôi làm 6 tháng")
    assert conflict.state.facts == first.state.facts
    assert conflict.state.missing_facts == ("tenure_months",)
    assert not conflict.decision.needs_evidence
    assert ask("Nhầm, lương 12 triệu").decision.action == "clarify"
    resolved = ask("6 tháng")
    assert resolved.decision.action == "answer"
    assert resolved.state.facts == Facts(tenure_months=6, salary_vnd=12000000)


def test_unsupported_currency_cannot_reuse_vnd(ask):
    ask("Hỏi về lương 10 triệu")
    bad = ask("Nhầm, là 15.000 USD")
    assert bad.state.missing_facts == ("salary_vnd",)
    assert not bad.decision.needs_evidence
    assert ask("12.000.000 đồng").state.facts.salary_vnd == 12000000


def test_bad_or_multiple_values_do_not_modify_other_fields(ask):
    first = ask("Nghỉ việc báo trước bao lâu? Tôi làm 1 năm")
    for text in (
        "HĐLĐ xác định thời hạn hay không xác định thời hạn",
        "Sửa từ 10/12/2026 đến 05/12/2026",
        "Lương 10 hay 12 triệu",
    ):
        bad = ask(text)
        assert bad.state.facts == first.state.facts
        assert not bad.decision.needs_evidence
        assert bad.decision.action == "clarify"


def test_date_clear_no_fallback_and_no_old_override(ask):
    first = ask("Tra BHXH ngày 12/08/2025", updates={"applicable_date": date(2025, 9, 1)})
    assert first.state.applicable_date == date(2025, 9, 1)
    clear = ask("Bỏ ngày đó đi")
    assert clear.state.applicable_date is None and clear.state.facts.applicable_date is None
    assert clear.state.missing_facts == ("event_date",)
    assert ask("Xem lại").decision.action == "clarify"
    assert ask("31/02/2026").decision.action == "clarify"
    early = ask("30/06/2025")
    assert early.decision.action == "abstain"
    assert early.state.applicable_date == date(2025, 6, 30)
    new = ask("Sửa thành 01/07/2025")
    assert new.decision.action == "answer"
    assert new.state.applicable_date == date(2025, 7, 1)
    assert "30/06" not in new.decision.query.rewritten_query


def test_complete_interval_then_correct_one_endpoint(ask):
    assert ask("Nghỉ phép từ 03/12/2026 đến").state.missing_facts == ("event_end",)
    good = ask("15/12/2026")
    assert good.decision.filters == {"through": date(2026, 12, 15)}
    assert good.state.applicable_date == date(2026, 12, 3)
    bad = ask("Sửa ngày kết thúc 01/12/2026")
    assert bad.decision.action == "clarify" and bad.state.facts == good.state.facts
    fixed = ask("Sửa ngày kết thúc 18/12/2026")
    assert fixed.decision.filters == {"through": date(2026, 12, 18)}
    assert fixed.state.facts.event_start == good.state.facts.event_start


def test_crossing_versions_never_silently_selects_one():
    c = Conversations(change_dates=(date(2026, 12, 9),))
    k = c.open("x")
    p = c.turn("x", k, "Nghỉ phép từ 03/12/2026 đến 15/12/2026", DAY)
    assert len(p.decision.timing.periods) >= 2
    assert not p.decision.needs_evidence and p.state.applicable_date is None
    assert not c.turn("x", k, "Xem lại", DAY).decision.needs_evidence
    t = c.turn("x", k, "Sửa thành 10/12/2026", DAY)
    assert t.decision.needs_evidence and not t.decision.filters
    assert t.state.facts == Facts(event_date=date(2026, 12, 10))


def test_overtime_changes_require_a_fresh_evidence_check(ask):
    assert ask("Tính tiền OT 2 giờ ngày thường").state.missing_facts == ("hourly_wage", "night")
    ask("Đổi sang ngày nghỉ tuần, 4 giờ")
    ask("Bổ sung ca đêm")
    t = ask("60.000 đồng/giờ")
    assert t.state.facts == Facts(
        hourly_wage=Decimal(60000), hours=Decimal(4), day_type="weekly_rest", night=True
    )
    assert t.decision.action == "calculate"
    assert t.decision.needs_evidence and not t.decision.can_calculate
    q = t.decision.query.rewritten_query
    assert "ngày thường" not in q and "2 giờ" not in q
    assert ask("Bỏ đơn giá", updates={"hourly_wage": None}).state.missing_facts == ("hourly_wage",)


def test_no_inferred_inputs_or_stale_calculation(ask):
    first = ask("Tính trợ cấp thôi việc. Tôi làm 2 năm, lương 8 triệu")
    assert set(first.state.missing_facts) == {"eligible", "net_months", "average_salary_6_months"}
    confirmed = ask(
        "Tính lại",
        updates={"eligible": True, "net_months": 12, "average_salary_6_months": Decimal(8000000)},
    )
    assert confirmed.decision.action == "calculate"
    assert ask("Nhầm, lương 9 triệu").state.missing_facts == ("average_salary_6_months",)
    assert ask("Sửa thâm niên 1 năm").state.missing_facts == first.state.missing_facts


def test_followup_exact_lookup_dismissal_region_and_group(ask):
    assert ask("Điều 35").state.missing_facts == ("doc_number",)
    exact = ask("Bộ luật Lao động 2019")
    assert exact.decision.exact_lookup and "35" in exact.decision.query.original_query
    assert ask("Tôi bị sa thải có đúng luật không?").state.missing_facts == ("termination_ground",)
    assert ask("Vì nghỉ nhiều ngày").state.facts.termination_ground == "nghỉ nhiều ngày"
    assert ask("Mức lương tối thiểu bao nhiêu?").state.missing_facts == ("work_region",)
    assert ask("Vùng IV").state.facts == Facts(work_region=4)
    assert ask("Thử việc mấy ngày?").state.missing_facts == ("worker_group",)
    assert ask("Cao đẳng").state.facts == Facts(worker_group="cao đẳng")


def test_unrelated_topics_reset_and_dispute_stops_retrieval(ask):
    ask("Tính tiền OT 3 giờ ngày 10/10/2026")
    assert ask("Đổi sang quy trình nghỉ phép").state.facts == Facts()
    ask("Tôi hỏi về lương 12 triệu")
    assert ask("BHXH ngày 12/12/2026").state.facts == Facts(event_date=date(2026, 12, 12))
    assert ask("Chứng cứ mâu thuẫn, ai thắng kiện?").decision.action == "escalate"
    assert ask("Tôi cần làm hộ chiếu").decision.action == "out_of_scope"


def test_explicit_choice_of_case(ask):
    ask("Hỏi về HĐLĐ ngày 05/12/2026")
    linked = ask("Tôi có được nghỉ phép?", follow_up=True)
    assert linked.state.applicable_date == date(2026, 12, 5)
    assert "hđlđ" not in linked.state.intent
    assert ask("Hỏi về HĐLĐ", follow_up=False).state.facts == Facts()


@pytest.mark.parametrize(
    "patch",
    [
        dict(salary_vnd=True),
        dict(salary_vnd=0),
        dict(tenure_months=-1),
        dict(event_date="2026-01-01"),
        dict(worker_group=" "),
    ],
)
def test_invalid_typed_update_is_atomic(ask, patch):
    first = ask("Lương 10 triệu")
    with pytest.raises(ValueError):
        ask("Sửa", updates=patch)
    assert ask("Xem lại", expected_revision=first.state.revision).state.facts == first.state.facts


def test_sessions_isolated_even_for_one_user_timeout_and_close():
    now = [0]
    c = Conversations(ttl_seconds=10, capacity=2, clock=lambda: now[0])
    a, b = c.open("same"), c.open("same")
    c.turn("same", a, "Hỏi về lương 8 triệu", DAY)
    c.turn("same", b, "Hỏi về lương 11 triệu", DAY)
    for k, v in ((b, 11000000), (a, 8000000)):
        assert c.turn("same", k, "Xem lại", DAY).state.facts.salary_vnd == v
    with pytest.raises(RuntimeError):
        c.open("other")
    with pytest.raises(PermissionError):
        c.turn("other", a, "Xem lại", DAY)
    with pytest.raises(PermissionError):
        c.reset("other", a)
    assert c.reset("same", b).facts == Facts()
    c.close("same", b)
    with pytest.raises(PermissionError):
        c.state("same", b)
    now[0] = 10
    with pytest.raises(PermissionError):
        c.turn("same", a, "Xem lại", DAY)
    assert c.state("same", c.open("same")).facts == Facts()


def test_only_one_concurrent_edit_and_no_late_verdict():
    c = Conversations()
    key = c.open("x")
    c.turn("x", key, "Hỏi về lương 8 triệu", DAY)

    def edit(value):
        try:
            return c.turn("x", key, f"Sửa lương {value} triệu", DAY, expected_revision=1).state
        except StaleTurn:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = [x for x in pool.map(edit, [10, 12]) if x]
    assert winners == [c.state("x", key)]
    with pytest.raises(StaleTurn):
        c.finish("x", key, 1, ("event_date",))
    assert c.state("x", key) == winners[0]


def test_ambiguous_group_keeps_explicit_day_when_resolved(ask):
    first = ask("Ngày 15/12/2026 thử việc cao đẳng hay đại học bao lâu?")
    assert first.state.missing_facts == ("worker_group",)
    resolved = ask("Cao đẳng")
    assert resolved.state.applicable_date == date(2026, 12, 15)
    assert "đại học" not in resolved.decision.query.rewritten_query
    assert "cao đẳng" in resolved.decision.query.rewritten_query


def test_added_condition_is_visible_after_another_edit(ask):
    ask("Tôi nghỉ ngang cần báo trước bao lâu? HĐLĐ 12 tháng")
    second = ask("Còn nếu công ty nợ lương 8 triệu?")
    assert second.state.facts.salary_vnd is None
    assert "nợ lương 8 triệu" in second.decision.query.rewritten_query
    third = ask("Sửa thành không xác định thời hạn")
    assert "nợ lương 8 triệu" in third.decision.query.rewritten_query
    assert "12 tháng" not in third.decision.query.rewritten_query


def test_invalid_revision_and_boundaries(ask):
    with pytest.raises(ValueError):
        ask(" " * 3)
    with pytest.raises(ValueError):
        ask("x" * 4097)
    with pytest.raises(StaleTurn):
        ask("Nghỉ phép", expected_revision=False)
    assert ask("Nghỉ phép", expected_revision=0).state.revision == 1


def test_date_change_resets_day_dependent_overtime_facts(ask):
    first = ask(
        "Tính tiền tăng ca 2 giờ ban đêm ngày thường, lương 50.000 đồng/giờ. "
        "Trước đó tôi đã tăng ca buổi sáng cùng ngày.",
        updates={},
    )
    assert first.state.facts.prior_daytime_overtime is True
    assert first.decision.action == "calculate"
    changed = ask("Sửa ngày sự kiện thành 20/12/2026")
    assert changed.state.facts.prior_daytime_overtime is None
    assert changed.decision.action == "clarify"
    assert "prior_daytime_overtime" in changed.decision.missing_facts
