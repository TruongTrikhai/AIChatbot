from datetime import date
import json
from unittest.mock import Mock

import pytest

from src.ingestion.manifest import load_legal_manifest
from src.rag.baseline import Baseline, Response
from src.rag.exact import Lookup
from src.rag.expansion import Addition, Expansion
from src.rag.query_router import Facts
from src.rag.vector_store import Hit, VectorStore
from src.utils.verifier_cases import source

DAY = date(2026, 12, 21)
QUERY = "Tôi hỏi về tiền lương thử việc."


@pytest.fixture()
def pipeline():
    doc = next(d for d in load_legal_manifest().documents if d.doc_number == "45/2019/QH14")
    row = source(
        99, "Đây là câu thử nghiệm về tiền lương thử việc.", doc=doc.doc_number, start="2026-01-01"
    )
    row.update(
        source_url=doc.official_source_url,
        last_verified_at=doc.last_verified_at.isoformat(),
        temporal_scope="document",
        start=0,
    )
    store = VectorStore(rows=[row])
    store.search = Mock(return_value=[Hit(row, 1, {}, {})])
    expand = Mock()
    expand.count.return_value = 20
    expand.expand.return_value = Expansion((), (), "", 0, ())
    generate = Mock(return_value=json.dumps({"chunk_id": row["chunk_id"]}))
    return Baseline(store, expand, generate)


def test_happy_path_uses_only_verified_text_and_metadata(pipeline):
    result = pipeline.run(QUERY, DAY)
    assert result.action == "answer"
    assert result.answer == "Đây là câu thử nghiệm về tiền lương thử việc."
    assert result.attempts == ("verified_extract",)
    assert result.temporal_scope == "document"
    assert Response.model_validate_json(result.model_dump_json()) == result
    checked = result.claims[0]
    assert checked.evidence_version_ids == ("45-2019-QH14_D99_v1",)
    assert checked.verdict == "supported"
    assert checked.claim_text == checked.citations[0].quote
    assert pipeline.expander.expand.call_args.kwargs == dict(budget=1200, max_hops=1)
    assert not result.model_copy(update={"action": "abstain"}).answer


def test_work_reassignment_and_transition_provisions_are_distinct(pipeline):
    from src.rag.baseline import selection_candidates

    work = "Tôi bị chuyển sang công việc khác. Công ty chuyển tiếp có cần tôi đồng ý không?"
    legal = work + " Có quy định chuyển tiếp không?"
    for question, review in [(work, False), (legal, True)]:
        plan = pipeline.router.route(question, DAY)
        assert plan.action == "answer"
        candidates, _, reason = selection_candidates(
            plan,
            list(pipeline.store.chunks.values()),
            pipeline.store,
            pipeline.expander,
            pipeline.router.manifest,
        )
        assert (reason == "transition_requires_review") == review
        assert bool(candidates) != review
        result = pipeline.run(question, DAY)
        assert (result.reason_code == "transition_requires_review") == review
    assert pipeline.generate.call_count == 1


def test_exact_bypasses_ranking(pipeline):
    result = pipeline.run("Điều 99 Bộ luật Lao động 2019", DAY)
    assert result.answer
    pipeline.store.search.assert_not_called()


@pytest.mark.parametrize(
    ("text", "action"),
    [
        ("Tôi bị đuổi việc, chứng cứ mâu thuẫn, ai thắng kiện?", "escalate"),
        ("Điều 99", "clarify"),
        ("Tôi hỏi về hộ chiếu", "out_of_scope"),
        ("Tôi nghỉ ngang cần báo trước bao lâu?", "clarify"),
        ("Tính tiền OT 2 giờ ban ngày ngày thường, lương 60.000 đồng/giờ.", "abstain"),
        ("Chế độ chuyển tiếp tiền lương thế nào?", "abstain"),
    ],
)
def test_skip_generation_for_closed_routes(pipeline, text, action):
    result = pipeline.run(text, DAY)
    assert result.action == action and result.answer == ""
    pipeline.store.search.assert_not_called()
    pipeline.generate.assert_not_called()


@pytest.mark.parametrize(
    "bad",
    [
        "no json",
        '{"chunk_id":"unknown"}',
        '{"chunk_id":"45-2019-QH14_D99_v1_c01","answer":"extra"}',
        '{"chunk_id":"45-2019-QH14_D99_v1_c01","verdict":"supported"}',
    ],
)
def test_one_repair_only_and_no_unverified_prose(pipeline, bad):
    pipeline.generate.return_value = bad
    result = pipeline.run(QUERY, DAY)
    assert pipeline.generate.call_count == 2
    assert result.action == "abstain" and not result.answer and not result.claims
    assert "extra" not in result.model_dump_json()


def test_repair_runs_full_verification(pipeline):
    pipeline.generate.side_effect = ["{}", pipeline.generate.return_value]
    result = pipeline.run(QUERY, DAY)
    assert result.attempts == ("invalid_output", "verified_extract")
    assert result.answer and pipeline.expander.expand.called


@pytest.mark.parametrize(
    ("failure", "expected_reason"),
    [
        ("skipped", "expansion_skipped_reference"),
        ("condition", "missing_condition_basis"),
        ("deferred", "evidence_token_budget"),
        ("reading_link", "reading_link_requires_review"),
    ],
)
def test_incomplete_exception_basis_suppresses_rendering(pipeline, failure, expected_reason):
    edge = Addition("source", "target", "condition", 1, DAY)
    pipeline.expander.expand.return_value = Expansion(
        (edge,) if failure == "condition" else (),
        (),
        "",
        0,
        (("source", "ambiguous"),) if failure == "skipped" else (),
        (edge,) if failure == "deferred" else (),
        reading_links=(Mock(),) if failure == "reading_link" else (),
    )
    result = pipeline.run(QUERY, DAY)
    assert result.reason_code == expected_reason and not result.answer
    assert pipeline.generate.call_count == 1


def test_event_time_and_freshness_use_different_clocks(pipeline):
    result = pipeline.run(QUERY, DAY, facts=Facts(applicable_date=date(2025, 12, 31)))
    assert result.reason_code == "inactive_version" and not result.answer
    pipeline.expander.expand.assert_not_called()
    stale = pipeline.run(QUERY, date(2027, 5, 10), facts=Facts(applicable_date=DAY))
    assert stale.reason_code == "stale_source" and not stale.answer


def test_no_context_and_no_partial_exact_answer(pipeline):
    pipeline.store.search.return_value = []
    assert pipeline.run(QUERY, DAY).reason_code == "insufficient_evidence"
    pipeline.store.lookup = Mock(return_value=Lookup("found", ({}, {})))
    assert pipeline.run("Điều 99 Bộ luật Lao động 2019", DAY).reason_code == "multi_passage_lookup"
    pipeline.generate.assert_not_called()


def test_no_silent_truncation(pipeline):
    pipeline.expander.count.return_value = 3600
    assert pipeline.run(QUERY, DAY).reason_code == "context_budget"
    pipeline.generate.assert_not_called()


def test_decline_and_outage_fail_closed(pipeline):
    pipeline.generate.return_value = '{"chunk_id":"NONE"}'
    assert pipeline.run(QUERY, DAY).reason_code == "insufficient_evidence"
    pipeline.generate.side_effect = TimeoutError()
    assert pipeline.run(QUERY, DAY).reason_code == "generator_unavailable"


def test_expose_supported_window_and_keep_excluded_clause_out_of_prompt(pipeline):
    from dataclasses import replace

    manifest = pipeline.router.manifest
    topics = dict(manifest.topics)
    topics["social_insurance"] = replace(topics["social_insurance"], enabled=False)
    pipeline.router.manifest = replace(manifest, topics=topics)
    start = date(2026, 2, 1)
    end = date(2026, 2, 4)
    result = pipeline.run(
        "Tôi hỏi về lương và BHXH", DAY, facts=Facts(event_start=start, event_end=end)
    )
    assert result.periods == ((start, end),) and result.query_date == DAY
    assert result.applicable_date == result.event_start == start and result.event_end == end
    assert result.excluded_topics == (("social_insurance", "topic_disabled"),)
    assert "Chưa hỗ trợ" in result.answer
    assert "bhxh" not in pipeline.store.search.call_args.args[0].casefold()
    assert "bhxh" not in pipeline.generate.call_args.args[0][1]["content"].casefold()
    assert pipeline.expander.expand.call_args.kwargs["through"] == end
    assert Response.model_validate_json(result.model_dump_json()) == result


def test_block_multi_period_and_out_of_history_before_generation(pipeline):
    result = pipeline.run(
        "BHTN", DAY, facts=Facts(event_start=date(2025, 12, 31), event_end=date(2026, 1, 2))
    )
    assert result.action == "abstain" and len(result.periods) == 2 and not result.answer
    result = pipeline.run("BHXH 30/06/2025", DAY)
    assert result.action == "abstain" and "01/07/2025" in result.scope_note
    pipeline.generate.assert_not_called()
    pipeline.store.search.assert_not_called()


def test_do_not_generalize_one_document_to_two_distinct_topics(pipeline):
    result = pipeline.run("Tôi muốn hỏi về lương và BHXH", DAY)
    assert result.action == "abstain" and result.reason_code == "incomplete_topic_coverage"
    pipeline.generate.assert_not_called()


def test_scope_notice_names_outside_domain(pipeline):
    result = pipeline.run("Cách trả lương và thuế thu nhập cá nhân", DAY)
    assert result.answer and "thuế" in result.scope_note
    assert "thuế" not in pipeline.store.search.call_args.args[0]


def test_dialogue_only_current_case_and_current_values_reach_model(pipeline):
    sessions = pipeline.conversations()
    a, b = sessions.open("one"), sessions.open("two")
    run = pipeline.run_turn
    run(sessions, "one", a, "Hỏi về lương 8 triệu hôm qua", DAY)
    run(sessions, "two", b, "Hỏi về lương 16 triệu", DAY)
    result = run(sessions, "one", a, "Nhầm, lương 12 triệu", DAY)
    assert result.applicable_date == date(2026, 12, 20)
    messages = pipeline.generate.call_args.args[0]
    payload = json.loads(messages[1]["content"])
    search = pipeline.store.search.call_args
    assert search.args[1] == result.applicable_date
    for text in (payload["question"], search.kwargs["rewritten"]):
        assert "12000000" in text and "2026-12-20" in text
        assert all(v not in text for v in (a, b, "8 triệu", "16 triệu", "8000000", "16000000"))
    pipeline.store.search.return_value = []
    assert run(sessions, "one", a, "Xem lại", DAY).action == "abstain"
    assert not sessions.state("one", a).missing_facts


def test_dialogue_calculator_stays_blocked_without_valid_basis(pipeline):
    sessions = pipeline.conversations()
    key = sessions.open("one")
    first = pipeline.run_turn(sessions, "one", key, "Tính tiền OT 2 giờ ngày thường ban ngày", DAY)
    assert first.missing_facts == ("hourly_wage",)
    assert "đơn giá giờ" in first.clarification and not first.answer
    full = pipeline.run_turn(sessions, "one", key, "60.000 đồng/giờ", DAY)
    assert full.reason_code == "legal_basis_unavailable" and not full.answer
    assert full.calculation is None and not full.claims
    pipeline.generate.assert_not_called()
    pipeline.store.search.assert_not_called()
