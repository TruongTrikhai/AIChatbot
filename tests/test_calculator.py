"""D24 deterministic calculator: metadata, arithmetic, boundaries and fail-closed evidence."""

from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
import re
from unittest.mock import Mock

import pytest

from src.ingestion.manifest import load_legal_manifest
from src.rag.baseline import Baseline
from src.rag.calculator import (
    RULE_SPECS,
    Calculator,
    CalculatorRefusal,
)
from src.rag.query_router import Facts
from src.rag.vector_store import VectorStore

DAY = date(2026, 12, 21)
MANIFEST = load_legal_manifest()


def _doc_number(version_id):
    if version_id.startswith("45-2019-QH14_"):
        return "45/2019/QH14"
    if version_id.startswith("145-2020-ND-CP_"):
        return "145/2020/NĐ-CP"
    raise AssertionError(version_id)


def basis_chunks():
    docs = {d.doc_number: d for d in MANIFEST.documents}
    chunks = {}
    for spec in RULE_SPECS.values():
        for vid in spec.legal_basis_ids:
            doc = docs[_doc_number(vid)]
            text = f"Văn bản giả lập cho mã phiên bản {vid}."
            chunk_id = vid + "_c01"
            chunks[chunk_id] = {
                "chunk_id": chunk_id,
                "version_id": vid,
                "provision_id": vid[:-3],
                "doc_number": doc.doc_number,
                "doc_title": doc.doc_title,
                "hierarchy_path": ["Điều giả lập"],
                "verbatim_text": text,
                "content_hash": sha256(text.encode()).hexdigest(),
                "valid_from": "2021-01-01",
                "valid_to": None,
                "source_url": doc.official_source_url,
                "last_verified_at": doc.last_verified_at.isoformat(),
                "transitional_rules": [],
                "topic_tags": list(doc.topics),
            }
    return chunks


@pytest.fixture()
def chunks():
    return basis_chunks()


@pytest.fixture()
def calc(chunks):
    return Calculator(chunks)


def overtime(calc, **kw):
    night = kw.get("night", False)
    day_type = kw.get("day_type", "ordinary")
    default_prior = False if night and day_type == "ordinary" else None
    facts = Facts(
        hourly_wage=kw.get("hourly_wage", Decimal("80000")),
        hours=kw.get("hours", Decimal("2.5")),
        day_type=day_type,
        night=night,
        prior_daytime_overtime=kw.get("prior_daytime_overtime", default_prior),
    )
    return calc.calculate("overtime", facts, kw.get("when", DAY), query_date=DAY)


def test_rule_dossiers_are_complete_and_allowlisted():
    assert set(RULE_SPECS) == {"overtime", "annual_leave", "severance"}
    for spec in RULE_SPECS.values():
        assert spec.rule_version and spec.valid_from <= DAY
        assert spec.legal_basis_ids and len(set(spec.legal_basis_ids)) == len(spec.legal_basis_ids)
        assert spec.required_inputs and spec.units["result"]
        assert spec.rounding_rule and spec.formula
        for name in spec.required_inputs:
            assert name in spec.units
    assert RULE_SPECS["overtime"].valid_from == date(2024, 7, 1)
    assert RULE_SPECS["annual_leave"].valid_from == date(2021, 2, 1)
    assert RULE_SPECS["severance"].valid_from == date(2021, 2, 1)


def test_unknown_rule_never_executes(calc):
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate("eval", Facts(), DAY)
    assert caught.value.reason_code == "unknown_calculation_rule"


@pytest.mark.parametrize(
    ("day_type", "night", "expected"),
    [
        ("ordinary", False, "300000"),
        ("weekly_rest", False, "400000"),
        ("holiday", False, "600000"),
        ("ordinary", True, "400000"),
        ("weekly_rest", True, "540000"),
        ("holiday", True, "780000"),
    ],
)
def test_overtime_rates(calc, day_type, night, expected):
    result = overtime(calc, day_type=day_type, night=night)
    assert result.rule_id == "overtime"
    assert result.unit == "VND" and Decimal(result.result) == Decimal(expected)
    assert "80000" in result.inputs["hourly_wage"]
    assert set(result.legal_basis_ids).issubset(RULE_SPECS["overtime"].legal_basis_ids)
    assert len(result.basis) == len(result.legal_basis_ids)
    assert all(b.quote and b.chunk_id for b in result.basis)


@pytest.mark.parametrize(
    ("prior_daytime_overtime", "expected"),
    [(False, "200000"), (True, "210000")],
)
def test_overtime_ordinary_night_depends_on_prior_daytime(
    calc, prior_daytime_overtime, expected
):
    result = overtime(
        calc,
        hourly_wage=Decimal("50000"),
        hours=Decimal("2"),
        day_type="ordinary",
        night=True,
        prior_daytime_overtime=prior_daytime_overtime,
    )
    assert result.result == expected
    assert result.inputs["prior_daytime_overtime"] == (
        "true" if prior_daytime_overtime else "false"
    )
    assert "Điều 57 khoản 1 điểm b1" in result.notes[0]


def test_overtime_prior_clause_in_same_sentence_keeps_wage_and_hours(chunks):
    calc = Calculator(chunks)
    result = overtime(
        calc,
        hourly_wage=Decimal("50000"),
        hours=Decimal("2"),
        day_type="ordinary",
        night=True,
        prior_daytime_overtime=True,
    )
    assert result.result == "210000"
    pipeline = _pipeline(basis_chunks())
    parsed = pipeline.router.route(
        "Tính tiền tăng ca 2 giờ ban đêm ngày thường, lương 50.000 đồng/giờ, "
        "trước đó tôi đã tăng ca 1 giờ vào buổi sáng cùng ngày.",
        DAY,
    )
    assert parsed.action == "calculate"
    assert parsed.facts.hourly_wage == Decimal("50000")
    assert parsed.facts.hours == Decimal("2")
    assert parsed.facts.prior_daytime_overtime is True
    for prior_clause in (
        "Trước đó tôi đã tăng ca ban ngày cùng ngày.",
        "Trước đó tôi đã làm thêm ngày lễ cùng ngày.",
    ):
        response = pipeline.run(
            "Tính tiền tăng ca 2 giờ ban đêm ngày thường, lương 50.000 đồng/giờ. "
            + prior_clause,
            DAY,
        )
        assert response.action == "calculate"
        assert response.calculation.result == "210000"
        assert response.calculation.inputs["day_type"] == "ordinary"
        assert response.calculation.inputs["night"] == "true"
    sessions = pipeline.conversations()
    key = sessions.open("labels")
    base = "Tính tiền tăng ca 2 giờ ban đêm ngày thường, lương 50.000 đồng/giờ."
    pipeline.run_turn(sessions, "labels", key, base, DAY, expected_revision=0)
    follow = pipeline.run_turn(
        sessions,
        "labels",
        key,
        "Trước đó tôi đã tăng ca ban ngày cùng ngày.",
        DAY,
        expected_revision=sessions.state("labels", key).revision,
    )
    assert follow.action == "calculate" and follow.calculation.result == "210000"
    assert follow.calculation.inputs["night"] == "true"


def test_overtime_prior_daytime_interrogative_is_not_yes():
    from src.rag.query_router import QueryRouter

    router = QueryRouter()
    result = router.route(
        "Tính tiền tăng ca 2 giờ ban đêm ngày thường, lương 50.000 đồng/giờ. "
        "Trước đó tôi có tăng ca vào buổi sáng cùng ngày không?",
        DAY,
    )
    assert result.action == "clarify"
    assert "prior_daytime_overtime" in result.missing_facts
    conflict = router.route(
        "Tính tiền OT 2 giờ ban ngày ngày thường, lương 60.000 đồng/giờ. "
        "Tôi chưa từng làm thêm giờ.",
        DAY,
    )
    assert conflict.action == "clarify"
    assert conflict.reason == "contradictory_overtime_statement"


def test_overtime_ordinary_night_refuses_unknown_prior_daytime(calc):
    facts = Facts(
        hourly_wage=Decimal("50000"),
        hours=Decimal("2"),
        day_type="ordinary",
        night=True,
    )
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate("overtime", facts, DAY, query_date=DAY)
    assert caught.value.reason_code == "missing_calculation_inputs"


def test_overtime_weekly_rest_and_holiday_night_need_no_prior_fact(calc):
    rest = overtime(
        calc,
        hourly_wage=Decimal("50000"),
        hours=Decimal("2"),
        day_type="weekly_rest",
        night=True,
        prior_daytime_overtime=None,
    )
    holiday = overtime(
        calc,
        hourly_wage=Decimal("50000"),
        hours=Decimal("2"),
        day_type="holiday",
        night=True,
        prior_daytime_overtime=None,
    )
    assert rest.result == "270000" and holiday.result == "390000"
    assert rest.inputs["prior_daytime_overtime"] == "not_required"


def test_overtime_decimal_rounding_has_no_float_drift(calc):
    result = overtime(calc, hourly_wage=Decimal("33333"), hours=Decimal("1.333"))
    assert result.result == "66649.33"
    assert result.rounding_rule.startswith("Không làm tròn trung gian")
    assert "66.649,33" in result.explanation


def test_overtime_invalid_inputs_are_refused(calc):
    facts = Facts(
        hourly_wage=Decimal("80000"),
        hours=Decimal("24.5"),
        day_type="ordinary",
        night=False,
    )
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate("overtime", facts, DAY, query_date=DAY)
    assert caught.value.reason_code == "invalid_calculation_inputs"
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate("overtime", Facts(hourly_wage=Decimal("80000")), DAY, query_date=DAY)
    assert caught.value.reason_code == "missing_calculation_inputs"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"hourly_wage": Decimal("NaN")},
        {"hourly_wage": Decimal("0")},
        {"hours": Decimal("-1")},
        {"day_type": "weekday"},
        {"hourly_wage": Decimal("9" * 28)},
        {"hourly_wage": Decimal("1.12345")},
        {"average_salary_6_months": Decimal("9" * 28)},
        {"prior_daytime_overtime": "yes"},
    ],
)
def test_facts_rejects_bad_overtime_values(kwargs):
    with pytest.raises(ValueError):
        Facts(**kwargs)


def test_calculator_refuses_out_of_range_decimal_without_invalid_operation(calc):
    facts = Facts(
        eligible=True,
        net_months=12,
        average_salary_6_months=Decimal("7000000"),
    )
    object.__setattr__(facts, "average_salary_6_months", Decimal("9" * 28))
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate("severance", facts, DAY, query_date=DAY)
    assert caught.value.reason_code == "invalid_calculation_inputs"


def test_overtime_missing_field_is_refused(calc):
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate("overtime", Facts(hours=Decimal("2")), DAY, query_date=DAY)
    assert caught.value.reason_code == "missing_calculation_inputs"


def test_overtime_date_boundary(calc):
    assert overtime(calc, when=date(2024, 7, 1)).result == "300000"
    with pytest.raises(CalculatorRefusal) as caught:
        overtime(calc, when=date(2024, 6, 30))
    assert caught.value.reason_code == "rule_not_valid_for_date"


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"credited_months": 12, "category": "normal", "completed_years": 0}, "12"),
        ({"credited_months": 12, "category": "hazardous", "completed_years": 0}, "14"),
        ({"credited_months": 12, "category": "especially_hazardous", "completed_years": 0}, "16"),
        ({"credited_months": 12, "category": "hazardous", "completed_years": 6}, "15"),
        ({"credited_months": 12, "category": "hazardous", "completed_years": 11}, "16"),
        ({"credited_months": 12, "category": "normal", "completed_years": 5}, "13"),
        ({"credited_months": 8, "category": "normal", "seniority_days": 0}, "8"),
        ({"credited_months": 8, "category": "normal", "completed_years": 0}, "8"),
        ({"credited_months": 6, "category": "hazardous", "completed_years": 0}, "7"),
        ({"credited_months": 4, "category": "normal", "completed_years": 0}, "4"),
        ({"credited_months": 1, "category": "hazardous", "completed_years": 0}, "1.17"),
        ({"credited_months": 12, "category": "normal", "completed_years": 5}, "13"),
    ],
)
def test_annual_leave_values_and_boundaries(calc, kwargs, expected):
    facts = Facts(**kwargs)
    result = calc.calculate("annual_leave", facts, DAY, query_date=DAY)
    assert result.unit == "day"
    assert Decimal(result.result) == Decimal(expected)


def test_annual_leave_requires_seniority_input_and_rejects_conflicts(calc):
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate(
            "annual_leave", Facts(credited_months=12, category="normal"), DAY, query_date=DAY
        )
    assert caught.value.reason_code == "missing_calculation_inputs"
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate(
            "annual_leave",
            Facts(credited_months=12, category="normal", completed_years=6, seniority_days=0),
            DAY,
            query_date=DAY,
        )
    assert caught.value.reason_code == "invalid_calculation_inputs"


@pytest.mark.parametrize("months", [0, 13])
def test_annual_leave_bad_month_count(calc, months):
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate(
            "annual_leave",
            Facts(credited_months=months, category="normal", seniority_days=0),
            DAY,
            query_date=DAY,
        )
    assert caught.value.reason_code == "invalid_calculation_inputs"


@pytest.mark.parametrize(
    ("months", "result_vnd"),
    [
        (0, "0"),
        (6, "1750000"),
        (7, "3500000"),
        (12, "3500000"),
        (20, "7000000"),
        (19, "7000000"),
        (32, "10500000"),
    ],
)
def test_severance_thresholds(calc, months, result_vnd):
    facts = Facts(
        eligible=True, net_months=months, average_salary_6_months=Decimal("7000000")
    )
    result = calc.calculate("severance", facts, DAY, query_date=DAY)
    assert result.unit == "VND" and Decimal(result.result) == Decimal(result_vnd)


def test_severance_requires_confirmed_eligibility(calc):
    facts = Facts(
        eligible=False, net_months=20, average_salary_6_months=Decimal("7000000")
    )
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate("severance", facts, DAY, query_date=DAY)
    assert caught.value.reason_code == "eligibility_not_established"
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate("severance", Facts(eligible=True, net_months=20), DAY, query_date=DAY)
    assert caught.value.reason_code == "missing_calculation_inputs"


def test_severance_rounds_only_at_the_end(calc):
    facts = Facts(
        eligible=True, net_months=6, average_salary_6_months=Decimal("7000001")
    )
    result = calc.calculate("severance", facts, DAY, query_date=DAY)
    assert result.result == "1750000.25"


def test_annual_leave_and_severance_audit_bounds_and_contradiction(chunks):
    calc = Calculator(chunks)
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate(
            "annual_leave",
            Facts(credited_months=10**30, category="normal", seniority_days=0),
            DAY,
            query_date=DAY,
        )
    assert caught.value.reason_code == "invalid_calculation_inputs"
    huge = Facts(eligible=True, net_months=12, average_salary_6_months=Decimal("1"))
    object.__setattr__(huge, "average_salary_6_months", Decimal("9" * 28))
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate("severance", huge, DAY, query_date=DAY)
    assert caught.value.reason_code == "invalid_calculation_inputs"
    pipeline = _pipeline(chunks)
    contradictory = pipeline.run(
        "Tính trợ cấp thôi việc. Tôi không đủ điều kiện.",
        DAY,
        facts=Facts(
            eligible=True, net_months=12, average_salary_6_months=Decimal("7000000")
        ),
    )
    assert contradictory.action == "clarify"
    assert contradictory.reason_code == "contradictory_severance_statement"
    assert contradictory.calculation is None


def test_missing_basis_blocks_calculation(chunks):
    chunks.pop("45-2019-QH14_D98_K1_da_v1_c01")
    calc = Calculator(chunks)
    with pytest.raises(CalculatorRefusal) as caught:
        overtime(calc)
    assert caught.value.reason_code == "legal_basis_unavailable"


def test_changed_hash_blocks_calculation(chunks):
    chunks["45-2019-QH14_D98_K1_da_v1_c01"]["content_hash"] = "0" * 64
    with pytest.raises(CalculatorRefusal) as caught:
        overtime(Calculator(chunks))
    assert caught.value.reason_code == "legal_basis_hash_mismatch"


def test_wrong_source_url_blocks_calculation(chunks):
    chunks["45-2019-QH14_D98_K1_da_v1_c01"]["source_url"] = "https://example.invalid/fake"
    with pytest.raises(CalculatorRefusal) as caught:
        overtime(Calculator(chunks))
    assert caught.value.reason_code == "legal_basis_source_mismatch"


def test_outdated_verification_blocks_calculation(calc):
    with pytest.raises(CalculatorRefusal) as caught:
        calc.calculate(
            "overtime",
            Facts(
                hourly_wage=Decimal("80000"),
                hours=Decimal("1"),
                day_type="ordinary",
                night=False,
            ),
            DAY,
            query_date=DAY + timedelta(days=31),
        )
    assert caught.value.reason_code == "legal_basis_stale"


def test_inactive_basis_version_blocks_calculation(chunks):
    chunks["45-2019-QH14_D98_K1_da_v1_c01"]["valid_to"] = "2025-01-01"
    with pytest.raises(CalculatorRefusal) as caught:
        overtime(Calculator(chunks))
    assert caught.value.reason_code == "legal_basis_inactive"


def _pipeline(chunks):
    store = VectorStore(rows=list(chunks.values()))
    expander = Mock()
    generate = Mock(side_effect=AssertionError("calculator must not call the model"))
    return Baseline(store, expander, generate)


def test_baseline_natural_question_runs_calculator_without_llm(chunks):
    pipeline = _pipeline(chunks)
    result = pipeline.run(
        "Tính tiền tăng ca 2,5 giờ ban ngày ngày thường với lương 48.000 đồng/giờ", DAY
    )
    assert result.action == "calculate" and result.reason_code == "calculated_overtime"
    assert result.calculation.result == "180000"
    assert "180.000" in result.answer and "Căn cứ" in result.answer
    assert result.attempts == ("calculated_overtime",)
    assert result.claims and all(c.verdict == "supported" for c in result.claims)
    pipeline.generate.assert_not_called()
    assert result.model_validate_json(result.model_dump_json()) == result


def test_baseline_overtime_night_asks_or_uses_prior_daytime_status(chunks):
    pipeline = _pipeline(chunks)
    base = "Tính tiền tăng ca 2 giờ ban đêm ngày thường, lương 50.000 đồng/giờ."
    unknown = pipeline.run(base, DAY)
    assert unknown.action == "clarify"
    assert unknown.reason_code == "missing_calculation_inputs"
    assert unknown.missing_facts == ("prior_daytime_overtime",)
    assert unknown.calculation is None and "200.000" not in unknown.answer
    assert "trước đó" in unknown.clarification
    no_prior = pipeline.run(base + " Trước đó tôi không tăng ca vào buổi sáng cùng ngày.", DAY)
    assert no_prior.action == "calculate" and no_prior.calculation.result == "200000"
    assert "Trước đó cùng ngày không làm thêm ban ngày" in no_prior.answer
    prior = pipeline.run(
        base + " Trước đó tôi đã tăng ca vào buổi sáng cùng ngày.", DAY
    )
    assert prior.action == "calculate" and prior.calculation.result == "210000"
    assert prior.calculation.inputs["prior_daytime_overtime"] == "true"
    assert "Trước đó cùng ngày có làm thêm ban ngày" in prior.answer
    pipeline.generate.assert_not_called()


def test_baseline_rejects_contradictory_negation_and_huge_amount(chunks):
    pipeline = _pipeline(chunks)
    contradictory = pipeline.run(
        "Tính tiền OT 2 giờ ban ngày ngày thường, lương 60.000 đồng/giờ. Tôi không làm thêm giờ.",
        DAY,
    )
    assert contradictory.action == "clarify"
    assert contradictory.reason_code == "contradictory_overtime_statement"
    assert contradictory.calculation is None and not contradictory.answer
    huge = pipeline.run(
        "Tính tiền OT 2 giờ ban ngày ngày thường, lương " + "9" * 28 + " đồng/giờ.",
        DAY,
    )
    assert huge.action == "clarify"
    assert huge.reason_code == "missing_calculation_inputs"
    assert "hourly_wage" in huge.missing_facts and huge.calculation is None
    pipeline.generate.assert_not_called()


def test_baseline_blocks_calculation_when_basis_is_absent(chunks):
    chunks.pop("45-2019-QH14_D98_K1_da_v1_c01")
    pipeline = _pipeline(chunks)
    result = pipeline.run(
        "Tính tiền tăng ca 2,5 giờ ban ngày ngày thường với lương 48.000 đồng/giờ", DAY
    )
    assert result.action == "abstain" and result.reason_code == "legal_basis_unavailable"
    assert not result.answer and result.calculation is None
    pipeline.generate.assert_not_called()


def test_dialogue_session_isolation_and_correction(chunks):
    pipeline = _pipeline(chunks)
    sessions = pipeline.conversations()
    one, two = sessions.open("one"), sessions.open("two")
    common = dict(
        hours=Decimal("2"), day_type="ordinary", night=False
    )
    first = pipeline.run_turn(
        sessions, "one", one, "Tính tiền tăng ca 2 giờ ngày thường ban ngày", DAY,
        updates={"hourly_wage": Decimal("50000"), **common},
        expected_revision=0,
    )
    other = pipeline.run_turn(
        sessions, "two", two, "Tính tiền tăng ca 2 giờ ngày thường ban ngày", DAY,
        updates={"hourly_wage": Decimal("70000"), **common},
        expected_revision=0,
    )
    assert first.calculation.result == "150000"
    assert other.calculation.result == "210000"
    corrected = pipeline.run_turn(
        sessions, "one", one, "Nhầm, đơn giá giờ là 60000 đồng/giờ", DAY,
        expected_revision=sessions.state("one", one).revision,
    )
    assert corrected.action == "calculate"
    assert corrected.calculation.result == "180000"


def test_dialogue_prior_daytime_unknown_then_answer_and_correction(chunks):
    pipeline = _pipeline(chunks)
    sessions = pipeline.conversations()
    key = sessions.open("one")
    base = "Tính tiền tăng ca 2 giờ ban đêm ngày thường, lương 50.000 đồng/giờ."
    first = pipeline.run_turn(sessions, "one", key, base, DAY, expected_revision=0)
    assert first.action == "clarify" and first.missing_facts == ("prior_daytime_overtime",)
    second = pipeline.run_turn(
        sessions, "one", key, "Trước đó tôi không tăng ca vào buổi sáng cùng ngày.", DAY,
        expected_revision=sessions.state("one", key).revision,
    )
    assert second.action == "calculate" and second.calculation.result == "200000"
    third = pipeline.run_turn(
        sessions, "one", key, "Sửa: trước đó tôi đã tăng ca vào buổi sáng cùng ngày.", DAY,
        expected_revision=sessions.state("one", key).revision,
    )
    assert third.action == "calculate" and third.calculation.result == "210000"
    assert third.calculation.inputs["prior_daytime_overtime"] == "true"
    fourth = pipeline.run_turn(
        sessions, "one", key, "Sửa lại: trước đó tôi không tăng ca buổi sáng cùng ngày.", DAY,
        expected_revision=sessions.state("one", key).revision,
    )
    assert fourth.calculation.result == "200000"
    assert sessions.state("one", key).facts.prior_daytime_overtime is False
    # Short natural answers after the clarification also resolve the prior slot.
    for reply in ("Không", "Không có", "Tôi không làm thêm giờ."):
        key_short = sessions.open("short")
        first_short = pipeline.run_turn(sessions, "short", key_short, base, DAY)
        assert first_short.action == "clarify"
        second_short = pipeline.run_turn(
            sessions, "short", key_short, reply, DAY,
            expected_revision=sessions.state("short", key_short).revision,
        )
        assert second_short.action == "calculate"
        assert second_short.calculation.result == "200000"
        assert sessions.state("short", key_short).facts.prior_daytime_overtime is False
    key_yes = sessions.open("yes")
    pipeline.run_turn(sessions, "yes", key_yes, base, DAY)
    yes = pipeline.run_turn(
        sessions, "yes", key_yes, "Có", DAY,
        expected_revision=sessions.state("yes", key_yes).revision,
    )
    assert yes.action == "calculate" and yes.calculation.result == "210000"
    key_unknown = sessions.open("unknown")
    pipeline.run_turn(sessions, "unknown", key_unknown, base, DAY)
    unknown = pipeline.run_turn(
        sessions, "unknown", key_unknown, "Không rõ", DAY,
        expected_revision=sessions.state("unknown", key_unknown).revision,
    )
    assert unknown.action == "clarify" and unknown.missing_facts == ("prior_daytime_overtime",)


class _Graph:
    def __init__(self, edges):
        self.edges = edges

    def resolve(self, version_id, when):
        return self.edges.get(version_id, ())


def _edge(kind="condition", target="B", status="resolved", start=0):
    return {
        "reference_type": kind,
        "target_version_id": target,
        "resolve_status": status,
        "normalized_start": start,
    }


def test_l4_gate_requires_condition_target_to_be_covered():
    from src.rag.l4 import L4Gate

    gate = L4Gate(_Graph({"A": [_edge()]}), count=lambda text: 1, max_steps=5, token_budget=100)
    assert gate.review_versions(("A", "B"), {"A": "a", "B": "b"}, DAY).ok
    report = gate.review_versions(("A",), {"A": "a"}, DAY)
    assert not report.ok and report.reason_code == "missing_exception_basis"


def test_l4_gate_detects_lexical_condition_and_ignores_plain_edges():
    from src.rag.l4 import L4Gate

    text = "Nếu người lao động đủ điều kiện thì phải có giấy xác nhận."
    start = text.index("giấy")
    edges = {
        "A": [_edge(kind="internal_clause", start=start)],
        "C": [_edge(kind="internal_clause", start=0)],
    }
    gate = L4Gate(_Graph(edges), count=lambda text: 1, max_steps=5, token_budget=100)
    report = gate.review_versions(("A",), {"A": text}, DAY)
    assert report.reason_code == "missing_exception_basis"
    assert gate.review_versions(("C",), {"C": "không điều kiện"}, DAY).ok


def test_l4_gate_fails_closed_on_unresolved_and_budgets():
    from src.rag.l4 import L4Gate

    unresolved = L4Gate(
        _Graph({"A": [_edge(target=None, status="located")]}), count=lambda text: 1
    )
    assert unresolved.review_versions(("A",), {"A": "a"}, DAY).reason_code == "missing_exception_basis"
    repeated = L4Gate(
        _Graph({"A": [_edge(), _edge(), _edge()]}), count=lambda text: 1, max_steps=2
    )
    assert repeated.review_versions(("A", "B"), {"A": "a", "B": "b"}, DAY).reason_code == "l4_step_budget"
    cheap = L4Gate(_Graph({"A": []}), count=lambda text: 99, token_budget=4)
    assert cheap.review_versions(("A",), {"A": "a"}, DAY).reason_code == "l4_token_budget"


def test_l4_gate_missing_or_empty_source_text_has_distinct_error():
    from src.rag.l4 import L4Gate

    gate = L4Gate(_Graph({"A": [_edge()]}), count=lambda text: 1)
    missing = gate.review_versions(("A",), {}, DAY)
    assert (missing.ok, missing.reason_code, missing.edges_checked, missing.tokens) == (
        False,
        "l4_source_missing",
        0,
        0,
    )
    empty = gate.review_versions(("A",), {"A": "   "}, DAY)
    assert (empty.ok, empty.reason_code, empty.edges_checked, empty.tokens) == (
        False,
        "l4_source_empty",
        0,
        0,
    )


@pytest.mark.parametrize("cue", ["trừ khi", "miễn là", "với điều kiện", "ngoại trừ"])
def test_l4_gate_discovers_added_condition_cues(cue):
    from src.rag.l4 import L4Gate

    text = f"Áp dụng {cue} có xác nhận của cơ quan"
    start = len(text)
    gate = L4Gate(_Graph({"A": [_edge(kind="internal_clause", start=start)]}), count=lambda t: 1)
    report = gate.review_versions(("A",), {"A": text}, DAY)
    assert report.reason_code == "missing_exception_basis"
    assert report.conditions == (("A", "B"),)


def test_calculator_gate_blocks_uncovered_condition_and_passes_covered(chunks):
    from src.rag.l4 import L4Gate

    missing = L4Gate(
        _Graph({"45-2019-QH14_D98_K1_v1": [_edge(target="REF-NOT-INCLUDED")]}),
        count=lambda text: 1,
        max_steps=100,
        token_budget=10000,
    )
    with pytest.raises(CalculatorRefusal) as caught:
        overtime(Calculator(chunks, gate=missing))
    assert caught.value.reason_code == "missing_exception_basis"
    covered = L4Gate(
        _Graph({"45-2019-QH14_D98_K1_v1": [_edge(target="45-2019-QH14_D98_K1_da_v1")]}),
        count=lambda text: 1,
        max_steps=100,
        token_budget=10000,
    )
    assert overtime(Calculator(chunks, gate=covered)).result == "300000"


BASE_NIGHT = "Tính tiền tăng ca 2 giờ ban đêm ngày thường, lương 50.000 đồng/giờ."


def _calc_outcome(response):
    if response.calculation is not None:
        return ("calculate", response.calculation.result)
    return (response.action, response.missing_facts)


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        (
            "Trước đó tôi đã tăng ca buổi sáng cùng ngày nhưng không tăng ca buổi chiều.",
            ("calculate", "210000"),
        ),
        (
            "Trước đó tôi đã tăng ca buổi sáng nhưng không làm thêm buổi chiều.",
            ("calculate", "210000"),
        ),
        (
            "Trước đó tôi không tăng ca buổi sáng và không tăng ca buổi chiều.",
            ("calculate", "200000"),
        ),
        (
            "Trước đó tôi đã tăng ca ban ngày với mức lương 40.000 đồng/giờ.",
            ("calculate", "210000"),
        ),
        (
            "Trước đó tôi không tăng ca ban đêm nhưng có tăng ca ban ngày.",
            ("calculate", "210000"),
        ),
        (
            "Trước đó tôi có tăng ca ban ngày nhưng không tăng ca ban đêm.",
            ("calculate", "210000"),
        ),
        (
            "Trước đó buổi sáng tôi làm thêm, chiều thì không.",
            ("calculate", "210000"),
        ),
        (
            "Trước đó tôi đã tăng ca buổi sáng cùng ngày, sửa lại là không tăng ca buổi sáng.",
            ("calculate", "200000"),
        ),
        (
            "Trước đó tôi đã tăng ca 1 giờ ban đêm.",
            ("clarify", ("prior_daytime_overtime",)),
        ),
        (
            "Trước đó tôi có thể đã tăng ca ban ngày.",
            ("clarify", ("prior_daytime_overtime",)),
        ),
        (
            "Trước đó tôi có lẽ đã tăng ca ban ngày.",
            ("clarify", ("prior_daytime_overtime",)),
        ),
        (
            "Trước đó tôi đã tăng ca ban đêm hôm qua.",
            ("clarify", ("prior_daytime_overtime",)),
        ),
        (
            "Trước đó tôi tăng ca buổi sáng hôm qua.",
            ("clarify", ("prior_daytime_overtime",)),
        ),
        (
            "Giả sử trước đó tôi đã tăng ca ban ngày cùng ngày.",
            ("clarify", ("prior_daytime_overtime",)),
        ),
        (
            "Trước đó tôi không tăng ca ban đêm.",
            ("clarify", ("prior_daytime_overtime",)),
        ),
    ],
)
def test_overtime_audit_round2_cases_both_flows(chunks, extra, expected):
    pipeline = _pipeline(chunks)
    day = DAY
    direct = pipeline.run(BASE_NIGHT + " " + extra, day)
    sessions = pipeline.conversations()
    key = sessions.open("u")
    dialog = pipeline.run_turn(sessions, "u", key, BASE_NIGHT + " " + extra, day)
    assert _calc_outcome(direct) == expected
    assert _calc_outcome(dialog) == expected


def test_prior_event_hours_and_rate_never_override_current_event(chunks):
    pipeline = _pipeline(chunks)
    response = pipeline.run(
        BASE_NIGHT + " Trước đó tôi đã tăng ca 1 giờ ban ngày với mức lương 40.000 đồng/giờ.",
        DAY,
    )
    assert response.action == "calculate"
    assert response.calculation.result == "210000"
    assert response.calculation.inputs["hours"] == "2"
    assert response.calculation.inputs["hourly_wage"] == "50000"
    # A prior rate alone must not be used when the current rate is missing.
    missing = pipeline.run(
        "Tính tiền tăng ca 2 giờ ban đêm ngày thường. "
        "Trước đó tôi đã tăng ca ban ngày với mức lương 40.000 đồng/giờ.",
        DAY,
    )
    assert missing.action == "clarify"
    assert "hourly_wage" in missing.missing_facts


def test_annual_leave_natural_language_extraction_both_flows(chunks):
    pipeline = _pipeline(chunks)
    question = (
        "Tôi làm cùng một công việc được xếp loại nặng nhọc, độc hại, nguy hiểm "
        "(không thuộc nhóm đặc biệt), đủ cả năm nay tại một doanh nghiệp. "
        "Tính đến hết năm, thâm niên liên tục tại đây là 6 năm tròn. "
        "Tính tổng phép năm theo luật gồm cả phần tăng thêm."
    )
    direct = pipeline.run(question, DAY)
    sessions = pipeline.conversations()
    key = sessions.open("leave")
    dialog = pipeline.run_turn(sessions, "leave", key, question, DAY)
    for response in (direct, dialog):
        assert response.action == "calculate"
        assert response.calculation.result == "15"
        assert response.calculation.inputs["category"] == "hazardous"
        assert response.calculation.inputs["completed_years"] == "6"


def test_annual_leave_does_not_ask_for_already_supplied_facts(chunks):
    pipeline = _pipeline(chunks)
    question = (
        "Làm liên tục đủ 11 năm cho một chủ, trọn 12 tháng của năm cuối tôi vẫn làm nghề "
        "nặng nhọc, độc hại, nguy hiểm, không phải loại đặc biệt. "
        "Cộng phần thâm niên thì riêng năm cuối có tổng cộng bao nhiêu ngày nghỉ hằng năm?"
    )
    response = pipeline.run(question, DAY)
    assert response.action == "calculate" and response.calculation.result == "16"
    assert response.missing_facts == ()


def test_annual_leave_minor_or_disabled_category_and_basis(chunks):
    calc = Calculator(chunks)
    result = calc.calculate(
        "annual_leave",
        Facts(
            credited_months=12,
            category="minor_or_disabled",
            completed_years=0,
        ),
        DAY,
        query_date=DAY,
    )
    assert result.result == "14"
    assert "45-2019-QH14_D113_K1_db_v1" in result.legal_basis_ids
    assert "45-2019-QH14_D113_K1_dc_v1" not in result.legal_basis_ids


def test_natural_responses_do_not_leak_internal_reason_codes(chunks):
    pipeline = _pipeline(chunks)
    clarify = pipeline.run("Tính tiền tăng ca 2 giờ ngày thường", DAY)
    assert clarify.action == "clarify" and "missing_calculation_inputs" not in clarify.user_reply
    out = pipeline.run("Tôi cần làm hộ chiếu", DAY)
    assert out.action == "out_of_scope" and "unsupported_domain" not in out.user_reply
    assert "ngoài phạm vi" in out.user_reply
    esc = pipeline.run("Tôi bị đuổi việc, chứng cứ mâu thuẫn, ai thắng kiện?", DAY)
    assert esc.action == "escalate" and "case_specific_evidence" not in esc.user_reply


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ("đủ 12 tháng, chưa đủ 5 năm thâm niên", "12"),
        ("đủ 12 tháng, thâm niên tại công ty 10 năm", "14"),
        ("đủ 12 tháng, thâm niên tại công ty chưa đủ 5 năm", "12"),
        ("đủ 12 tháng, chưa làm đủ 5 năm", "12"),
        ("thâm niên 6 năm, đủ 12 tháng, không làm công việc nặng nhọc", "13"),
        ("thâm niên 6 năm, đủ 12 tháng, tôi không phải người khuyết tật", "13"),
        ("thâm niên 6 năm, đủ 12 tháng, không làm việc trong điều kiện đặc biệt nặng nhọc", "13"),
        ("thâm niên 6 năm, không đủ 12 tháng, chỉ có 6 tháng được tính phép", "6.5"),
        ("thâm niên 6 năm, chưa đủ 12 tháng, tôi chỉ làm 6 tháng", "6.5"),
    ],
)
def test_leave_negation_and_duration_in_both_flows(chunks, facts, expected):
    bot = _pipeline(chunks)
    text = "Tính phép năm. Tôi làm công việc bình thường, " + facts + "."
    sessions = bot.conversations()
    key = sessions.open("test")
    for result in (bot.run(text, DAY), bot.run_turn(sessions, "test", key, text, DAY)):
        assert _calc_outcome(result) == ("calculate", expected)
        assert result.calculation.inputs["category"] == "normal"


@pytest.mark.parametrize(
    ("suffix", "expected"),
    [
        ("Trước đó tôi tăng ca 0 giờ ban ngày.", ("calculate", "200000")),
        (
            "Trước đó tôi không nghĩ mình đã tăng ca ban ngày.",
            ("clarify", ("prior_daytime_overtime",)),
        ),
        (
            "Trước đó đồng nghiệp tôi đã tăng ca ban ngày còn tôi thì không.",
            ("clarify", ("prior_daytime_overtime",)),
        ),
    ],
)
def test_overtime_subject_zero_and_uncertainty(chunks, suffix, expected):
    bot = _pipeline(chunks)
    sessions = bot.conversations()
    key = sessions.open("test")
    text = BASE_NIGHT + " " + suffix
    for result in (bot.run(text, DAY), bot.run_turn(sessions, "test", key, text, DAY)):
        assert _calc_outcome(result) == expected


def test_explanations_have_no_internal_labels(calc):
    given = (
        ("overtime", Facts(hourly_wage=Decimal(50000), hours=Decimal(2), day_type="holiday", night=True)),
        ("annual_leave", Facts(credited_months=7, category="especially_hazardous", completed_years=6)),
        ("severance", Facts(eligible=True, net_months=31, average_salary_6_months=Decimal(9_000_000))),
    )
    for rule, facts in given:
        text = calc.calculate(rule, facts, date(2026, 12, 21)).explanation
        assert not re.search(r"[a-z]+_[a-z]+|\b(?:true|false|None|normal|hazardous|eligible|d24-\d)\b", text), text
