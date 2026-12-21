"""D20. Synthetic date, coverage and retrieval fixtures, independent of evaluation labels."""

from dataclasses import replace
from datetime import date, datetime
from unittest.mock import Mock

import pytest

from src.ingestion.manifest import load_legal_manifest
from src.rag import temporal
from src.rag.query_router import Facts, QueryRouter

TODAY = date(2026, 12, 21)
START = date(2025, 12, 31)
END = date(2026, 1, 1)


@pytest.fixture(scope="module")
def router():
    return QueryRouter()


@pytest.mark.parametrize(
    "text,day",
    [
        ("BHTN ngày 31 tháng 12 năm 2025", START),
        ("Trợ cấp thất nghiệp 2025-12-31", START),
        ("BHTN 31.12.2025", START),
        ("BHXH ngày mai", date(2026, 12, 22)),
        ("Lương hôm qua", date(2026, 12, 20)),
        ("BHTN 31/12/2025, tôi nghỉ 31/12/2025", START),
    ],
)
def test_clocks(router, text, day):
    d = router.route(text, TODAY)
    assert d.timing.query_date == TODAY and d.timing.event_date == day
    assert d.applicable_date == day and d.timing.reason == "event_date"


def test_no_event_default_and_confirmed_override(router):
    d = router.route("BHTN theo 74/2025/QH15", TODAY)
    assert d.timing.event_date is None and d.timing.reason == "query_date"
    assert d.applicable_date == TODAY
    rule = router.route("BHTN", TODAY, facts=Facts(event_date=START, applicable_date=END))
    assert rule.timing.event_date == START and rule.timing.query_date == TODAY
    assert rule.applicable_date == END and rule.timing.reason == "confirmed_application"
    assert (
        router.route("BHTN ngày 01/01/2026", TODAY, facts=Facts(event_date=START)).action
        == "clarify"
    )


@pytest.mark.parametrize(
    "text",
    [
        "BHTN 31/12/2025 hoặc 01/01/2026",
        "BHXH 29/02/2025",
        "BHXH tháng 1/2026",
        "BHTN từ 03/01/2026 đến 02/01/2026",
        "Tôi nghỉ việc năm ngoái",
        "BHXH trước ngày 01/07/2025",
        "BHTN từ 2024 đến 2026",
        "Nghỉ phép từ 01/01 đến 03/02/2026",
        "Nghỉ phép từ 01/01/2026 đến khi nào",
    ],
)
def test_ambiguous_or_invalid_does_not_default_to_today(router, text):
    d = router.route(text, TODAY)
    assert d.action == "clarify" and d.applicable_date is None
    with pytest.raises(ValueError):
        d.retrieve(Mock())


@pytest.mark.parametrize(
    "facts",
    [
        dict(event_date=START, event_end=END),
        dict(event_start=END, event_end=START),
        dict(event_date=datetime.now()),
        dict(event_end="2026-01-01"),
    ],
)
def test_invalid_typed_facts(facts):
    with pytest.raises(ValueError):
        Facts(**facts)


@pytest.mark.parametrize(
    "facts,missing",
    [(Facts(event_end=END), "event_start"), (Facts(event_start=START), "event_end")],
)
def test_partial_typed_window(router, facts, missing):
    d = router.route("BHTN", TODAY, facts=facts)
    assert d.action == "clarify" and d.missing_facts == (missing,)


def test_single_period_rewrite_and_exact_lookup(router):
    store = Mock()
    d = router.route("Từ ngày 01/01/2026 đến hết ngày 05/01/2026 tôi hỏi BHTN", TODAY)
    end = date(2026, 1, 5)
    assert d.timing.periods == (temporal.Period(END, end),)
    assert d.timing.event_date is None and d.applicable_date == END
    d.retrieve(store, "E4")
    store.search.assert_called_once_with(
        d.query.original_query,
        END,
        "E4",
        rewritten=d.query.rewritten_query,
        limit=None,
        through=end,
    )
    exact = router.route("Điều 1 Luật Việc làm", TODAY, facts=Facts(event_start=END, event_end=end))
    exact.retrieve(store)
    store.lookup.assert_called_once_with(exact.query.original_query, END, through=end)


def test_split_exactly_at_change_never_answer_for_whole_period(router):
    split = router.route("BHTN từ 31/12/2025 đến 01/01/2026", TODAY)
    assert split.timing.periods == (temporal.Period(START, START), temporal.Period(END, END))
    assert not split.needs_evidence and split.applicable_date is None
    typed = router.route("BHTN", TODAY, facts=Facts(event_start=START, event_end=END))
    assert typed.timing.periods == split.timing.periods and typed.action == "abstain"
    with pytest.raises(ValueError):
        typed.retrieve(Mock())
    d = router.route(
        "BHTN",
        TODAY,
        facts=Facts(event_start=END, event_end=date(2026, 1, 12)),
        change_dates=(date(2026, 1, 7),),
    )
    assert d.timing.periods[0].end == date(2026, 1, 6) and not d.needs_evidence


def test_partial_history_keeps_only_independent_supported_clause(router):
    d = router.route("Ngày 01/02/2025 hỏi BHTN và BHXH", TODAY)
    assert d.action == "answer" and d.reason == "partial_coverage"
    assert d.topics == ("unemployment_insurance",)
    assert d.excluded_topics == (("social_insurance", "out_of_temporal_coverage"),)
    assert "bhxh" not in d.query.rewritten_query.casefold()
    store = Mock()
    d.retrieve(store)
    assert store.search.call_args.kwargs["topics"] == d.topics
    assert d.applicable_date == date(2025, 2, 1)
    coupled = router.route("Nếu BHXH thay đổi thì BHTN ngày 01/02/2025 ra sao?", TODAY)
    assert coupled.reason == "separate_topics" and not coupled.needs_evidence


def test_inclusive_coverage_and_disabled_topic():
    manifest = load_legal_manifest()
    topics = dict(manifest.topics)
    topics["leave"] = replace(topics["leave"], supported_from=END, supported_to=date(2026, 1, 7))
    topics["social_insurance"] = replace(topics["social_insurance"], enabled=False)
    router = QueryRouter(replace(manifest, topics=topics))
    assert router.route("Nghỉ phép từ 01/01/2026 đến 07/01/2026", TODAY).needs_evidence
    d = router.route("Nghỉ phép từ 01/01/2026 đến 08/01/2026", TODAY)
    assert d.action == "abstain" and d.reason == "out_of_temporal_coverage"
    assert router.route("Điều 1 41/2024/QH15", TODAY).reason == "topic_disabled"
    partial = router.route("Nghỉ phép ngày 01/01/2026 và BHXH", TODAY)
    assert partial.needs_evidence and partial.excluded_topics == (
        ("social_insurance", "topic_disabled"),
    )
