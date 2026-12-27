"""D24 deterministic legal calculator with explicit, date-bound rule dossiers.

Only the allow-listed rule ids below can be executed. Inputs are validated with
Pydantic models, money is calculated with Decimal (never float), and every result
carries the rule version, validity window, inputs, formula, rounding convention and
the exact corpus version ids that validate the legal basis on that date.

The rounding conventions are application-level choices, not statutory quotations.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from src.ingestion.manifest import load_legal_manifest
from src.rag.query_router import Facts, bounded_positive_decimal
from src.rag.verifier import Verifier

Money = Decimal


class CalculatorRefusal(ValueError):
    """The rule or its evidence is not safe to execute; the caller must stay blocked."""

    def __init__(self, reason_code: str, detail: str = ""):
        self.reason_code = reason_code
        self.detail = detail
        super().__init__(reason_code + (": " + detail if detail else ""))


class CalcModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class BasisCitation(CalcModel):
    version_id: str
    chunk_id: str
    doc_number: str
    quote: str
    source_url: str


class RuleSpec(CalcModel):
    """Rule dossier required before the tool can be used (D24 handover 5B)."""

    rule_id: str
    rule_version: str
    valid_from: date
    valid_to: date | None
    legal_basis_ids: tuple[str, ...]
    required_inputs: tuple[str, ...]
    units: dict[str, str]
    rounding_rule: str
    formula: str
    topic: str
    assumptions: tuple[str, ...] = ()


class CalculationResult(CalcModel):
    rule_id: str
    rule_version: str
    valid_from: date
    valid_to: date | None
    applicable_date: date
    inputs: dict[str, str]
    formula: str
    result: str
    unit: str
    rounding_rule: str
    legal_basis_ids: tuple[str, ...]
    basis: tuple[BasisCitation, ...]
    explanation: str
    notes: tuple[str, ...] = ()


class OvertimeInputs(CalcModel):
    hourly_wage: Decimal = Field(gt=0)
    hours: Decimal = Field(gt=0, le=24)
    day_type: Literal["ordinary", "weekly_rest", "holiday"]
    night: bool
    prior_daytime_overtime: bool | None = None

    @field_validator("hourly_wage", "hours")
    @classmethod
    def finite(cls, value):
        if not bounded_positive_decimal(value):
            raise ValueError("Expected a bounded finite positive Decimal")
        return value

    @model_validator(mode="after")
    def prior_daytime_known(self):
        if (
            self.night
            and self.day_type == "ordinary"
            and self.prior_daytime_overtime is None
        ):
            raise ValueError("Need prior_daytime_overtime for ordinary-day night overtime")
        return self


class AnnualLeaveInputs(CalcModel):
    credited_months: int = Field(ge=1, le=12)
    category: Literal[
        "normal", "hazardous", "especially_hazardous", "minor_or_disabled"
    ]
    seniority_days: int | None = Field(default=None, ge=0, le=60)
    completed_years: int | None = Field(default=None, ge=0, le=80)

    @model_validator(mode="after")
    def seniority(self):
        if self.seniority_days is None and self.completed_years is None:
            raise ValueError("Need seniority_days or completed_years")
        if self.completed_years is not None:
            derived = self.completed_years // 5
            if self.seniority_days is not None and self.seniority_days != derived:
                raise ValueError("seniority_days conflicts with completed_years // 5")
        return self

    @property
    def extra_days(self):
        if self.completed_years is not None:
            return self.completed_years // 5
        return self.seniority_days


class SeveranceInputs(CalcModel):
    eligible: bool
    net_months: int = Field(ge=0, le=600)
    average_salary_6_months: Decimal = Field(gt=0)

    @field_validator("average_salary_6_months")
    @classmethod
    def finite(cls, value):
        if not bounded_positive_decimal(value):
            raise ValueError("Expected a bounded finite positive Decimal")
        return value

    @model_validator(mode="after")
    def eligible_confirmed(self):
        if self.eligible is not True:
            raise ValueError("Severance eligibility must be confirmed first")
        return self


BASE_LEAVE_DAYS = {
    "normal": 12,
    "hazardous": 14,
    "especially_hazardous": 16,
    "minor_or_disabled": 14,
}
DAY_LABEL = {
    "ordinary": "ngày thường",
    "weekly_rest": "ngày nghỉ hằng tuần",
    "holiday": "ngày nghỉ lễ, tết hoặc ngày nghỉ có hưởng lương",
}
CATEGORY_LABEL = {
    "normal": "công việc trong điều kiện bình thường",
    "hazardous": "công việc nặng nhọc, độc hại, nguy hiểm",
    "especially_hazardous": "công việc đặc biệt nặng nhọc, độc hại, nguy hiểm",
    "minor_or_disabled": "người lao động chưa thành niên hoặc là người khuyết tật",
}
DAY_FACTOR = {
    "ordinary": Decimal("1.5"),
    "weekly_rest": Decimal("2.0"),
    "holiday": Decimal("3.0"),
}
DAYTIME_FACTOR = {
    "ordinary": Decimal("1.0"),
    "weekly_rest": Decimal("2.0"),
    "holiday": Decimal("3.0"),
}
LEAVE_POINT = {
    "normal": "45-2019-QH14_D113_K1_da_v1",
    "hazardous": "45-2019-QH14_D113_K1_db_v1",
    "especially_hazardous": "45-2019-QH14_D113_K1_dc_v1",
    "minor_or_disabled": "45-2019-QH14_D113_K1_db_v1",
}
OVERTIME_POINT = {
    "ordinary": "45-2019-QH14_D98_K1_da_v1",
    "weekly_rest": "45-2019-QH14_D98_K1_db_v1",
    "holiday": "45-2019-QH14_D98_K1_dc_v1",
}
OVERTIME_DAY_BASIS = (
    "45-2019-QH14_D98_K1_v1",
    "145-2020-ND-CP_D55_K1_v1",
    "145-2020-ND-CP_D55_K1_db_v1",
)
OVERTIME_NIGHT_BASIS = (
    "45-2019-QH14_D98_K2_v1",
    "45-2019-QH14_D98_K3_v1",
    "145-2020-ND-CP_D57_K1_v1",
    "145-2020-ND-CP_D57_K1_db_v1",
)
LEAVE_FULL_BASIS = ("45-2019-QH14_D113_K1_v1", "45-2019-QH14_D114_v1")
LEAVE_PART_BASIS = (
    "45-2019-QH14_D113_K2_v1",
    "145-2020-ND-CP_D66_K1_v1",
)
SEVERANCE_BASIS = (
    "45-2019-QH14_D46_K1_v1",
    "45-2019-QH14_D46_K2_v1",
    "45-2019-QH14_D46_K3_v1",
    "145-2020-ND-CP_D8_K1_v1",
    "145-2020-ND-CP_D8_K3_v1",
    "145-2020-ND-CP_D8_K3_dc_v1",
    "45-2019-QH14_D36_K1_de_v1",
)

ROUNDING = ("Không làm tròn trung gian; kết quả làm tròn ROUND_HALF_UP tới 0,01 đơn vị. "
             "Đây là quy ước của ứng dụng, không phải trích dẫn luật.")

RULE_SPECS: dict[str, RuleSpec] = {
    "overtime": RuleSpec(
        rule_id="overtime",
        rule_version="d24-2",
        valid_from=date(2024, 7, 1),
        valid_to=None,
        legal_basis_ids=(
            *OVERTIME_DAY_BASIS,
            *OVERTIME_POINT.values(),
            *OVERTIME_NIGHT_BASIS,
        ),
        required_inputs=("hourly_wage", "hours", "day_type", "night"),
        units={
            "hourly_wage": "VND/giờ",
            "hours": "giờ làm thêm ban đêm (hoặc ban ngày nếu không làm đêm)",
            "day_type": "ordinary|weekly_rest|holiday",
            "night": "bool",
            "prior_daytime_overtime": "bool|None (bắt buộc khi ban đêm ngày thường)",
            "result": "VND",
        },
        rounding_rule=ROUNDING,
        formula=("ban ngày: đơn giá giờ × 150%/200%/300% × số giờ; "
                 "ban đêm ngày thường: đơn giá giờ × (150% + 30% + 20% × mức làm thêm ban ngày "
                 "[100% nếu trước đó không làm thêm ban ngày, 150% nếu có]) × số giờ ban đêm; "
                 "ban đêm ngày nghỉ hằng tuần/lễ: đơn giá giờ × (mức ngày + 30% + 20% × mức ban ngày) × số giờ ban đêm"),
        topic="wage_overtime",
        assumptions=(
            "Mức tối thiểu theo Điều 98 Bộ luật Lao động 2019 và Điều 55, 57 Nghị định 145/2020/NĐ-CP.",
            "Với làm thêm ban đêm ngày thường, bắt buộc biết trước đó cùng ngày có làm thêm ban ngày hay không; không mặc định khi chưa rõ.",
            "Chưa gồm lương ngày nghỉ lễ, tết, ngày nghỉ có hưởng lương và các khoản thỏa thuận cao hơn.",
        ),
    ),
    "annual_leave": RuleSpec(
        rule_id="annual_leave",
        rule_version="d24-1",
        valid_from=date(2021, 2, 1),
        valid_to=None,
        legal_basis_ids=(
            "45-2019-QH14_D113_K1_v1",
            "45-2019-QH14_D113_K1_da_v1",
            "45-2019-QH14_D113_K1_db_v1",
            "45-2019-QH14_D113_K1_dc_v1",
            "45-2019-QH14_D114_v1",
            *LEAVE_PART_BASIS,
        ),
        required_inputs=("credited_months", "category", "seniority_days"),
        units={
            "credited_months": "tháng (1..12)",
            "category": "normal|hazardous|especially_hazardous|minor_or_disabled",
            "seniority_days": "ngày tăng thêm do thâm niên",
            "completed_years": "năm làm việc tròn (thay thế seniority_days)",
            "result": "ngày làm việc",
        },
        rounding_rule=ROUNDING,
        formula="đủ 12 tháng: ngày cơ bản + số ngày thâm niên; chưa đủ 12 tháng: (ngày cơ bản + thâm niên) × số tháng / 12",
        topic="leave",
        assumptions=(
            "Nghỉ hằng năm tăng thêm 1 ngày cho mỗi 5 năm làm việc cho một người sử dụng lao động (Điều 114).",
            "completed_years được dùng để tính completed_years // 5, hoặc truyền trực tiếp seniority_days.",
            "Chưa gồm ngày nghỉ hằng năm tăng thêm cho một số nhóm nghề đặc thù ngoài ba mức đã nêu.",
        ),
    ),
    "severance": RuleSpec(
        rule_id="severance",
        rule_version="d24-1",
        valid_from=date(2021, 2, 1),
        valid_to=None,
        legal_basis_ids=SEVERANCE_BASIS,
        required_inputs=("eligible", "net_months", "average_salary_6_months"),
        units={
            "eligible": "bool (bên gọi đã xác nhận đủ điều kiện)",
            "net_months": "tháng được tính trợ cấp sau khi trừ thời gian BHTN/đã chi trả",
            "average_salary_6_months": "VND/tháng",
            "result": "VND",
        },
        rounding_rule=ROUNDING,
        formula="số năm tính trợ cấp × 50% × tiền lương bình quân 6 tháng",
        topic="termination",
        assumptions=(
            "Chỉ chạy khi eligible=True đã được bên gọi xác nhận; không suy ra quyền hưởng từ lương hay thâm niên.",
            "net_months là thời gian làm việc để tính trợ cấp sau khi trừ thời gian tham gia BHTN và thời gian đã chi trả.",
            "Tháng lẻ ≤ 6 tháng tính 1/2 năm; trên 6 tháng tính 1 năm (Nghị định 145/2020/NĐ-CP Điều 8 khoản 3 điểm c).",
        ),
    ),
}


def _plain(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _money(value: Decimal) -> Decimal:
    try:
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, ArithmeticError) as exc:
        raise CalculatorRefusal(
            "invalid_calculation_inputs", "decimal result out of range"
        ) from exc


def _grouped(text: str) -> str:
    sign = "-" if text.startswith("-") else ""
    body = text[1:] if sign else text
    whole, _, frac = body.partition(".")
    chunks = []
    while whole:
        chunks.append(whole[-3:])
        whole = whole[:-3]
    grouped = ".".join(reversed(chunks))
    return sign + grouped + ("," + frac if frac else "")


def _num(value: Decimal) -> str:
    return _grouped(_plain(value))


def _decimals_from(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


class Calculator:
    """Execute only the three D24 rules against validated, active corpus basis."""

    def __init__(self, chunks, manifest=None, gate=None):
        self.chunks = chunks
        self.manifest = manifest if manifest is not None else load_legal_manifest()
        self.gate = gate
        self.verifier = Verifier(chunks)
        self.by_version = defaultdict(list)
        for row in chunks.values():
            self.by_version[row["version_id"]].append(row)

    def spec(self, rule_id):
        try:
            return RULE_SPECS[rule_id]
        except (KeyError, TypeError):
            raise CalculatorRefusal("unknown_calculation_rule", str(rule_id)) from None

    def _check_basis(self, ids, when, query_date):
        docs = {d.doc_number: d for d in self.manifest.get_effective_documents(when)}
        citations = []
        for vid in ids:
            rows = self.by_version.get(vid)
            if not rows:
                raise CalculatorRefusal("legal_basis_unavailable", vid)
            for row in rows:
                temporal = self.verifier._temporal(row, when)
                if temporal:
                    raise CalculatorRefusal("legal_basis_inactive", vid + ":" + temporal)
                doc = docs.get(row["doc_number"])
                if doc is None or doc.official_source_url != row["source_url"]:
                    raise CalculatorRefusal("legal_basis_source_mismatch", vid)
                if (
                    doc.last_verified_at is None
                    or doc.last_verified_at.isoformat() != row["last_verified_at"]
                    or doc.is_stale(query_date, self.manifest.stale_after_days)
                ):
                    raise CalculatorRefusal("legal_basis_stale", vid)
                if sha256(row["verbatim_text"].encode()).hexdigest() != row["content_hash"]:
                    raise CalculatorRefusal("legal_basis_hash_mismatch", vid)
                citations.append(
                    BasisCitation(
                        version_id=vid,
                        chunk_id=row["chunk_id"],
                        doc_number=row["doc_number"],
                        quote=row["verbatim_text"],
                        source_url=row["source_url"],
                    )
                )
        return tuple(citations)

    def _precondition(self, rule: RuleSpec, when: date, query_date: date) -> None:
        if type(when) is not date or type(query_date) is not date:
            raise CalculatorRefusal("invalid_calculation_date")
        if when < rule.valid_from or (rule.valid_to is not None and when >= rule.valid_to):
            raise CalculatorRefusal("rule_not_valid_for_date", rule.rule_id)
        ok, reason = self.manifest.check_topic_coverage(rule.topic, when)
        if not ok:
            raise CalculatorRefusal("rule_outside_topic_coverage", reason)

    def calculate(self, rule_id, facts: Facts, applicable_date, *, query_date=None):
        """Return a CalculationResult or raise CalculatorRefusal (fail closed)."""
        rule = self.spec(rule_id)
        when = applicable_date
        as_of = query_date if query_date is not None else when
        self._precondition(rule, when, as_of)
        if rule_id == "overtime":
            result = self._overtime(rule, facts, when, as_of)
        elif rule_id == "annual_leave":
            result = self._annual_leave(rule, facts, when, as_of)
        else:
            result = self._severance(rule, facts, when, as_of)
        if self.gate is not None:
            report = self.gate.review_versions(
                result.legal_basis_ids,
                {b.version_id: b.quote for b in result.basis},
                when,
            )
            if not report.ok:
                raise CalculatorRefusal(report.reason_code)
        return result.model_copy(
            update={"explanation": result.explanation + f"\nCăn cứ: {self._articles(result.basis)}."}
        )

    def _articles(self, basis):
        """The articles a user can look up, instead of internal version IDs."""
        found = {}
        for row in (self.chunks[b.chunk_id] for b in basis):
            title = row["doc_title"].split(" (")[0].split(" quy định")[0]
            number = next(h for h in row["hierarchy_path"] if h.startswith("Điều"))
            found.setdefault(title, {})[number.split(".")[0]] = None
        return "; ".join(f"{title}, {', '.join(numbers)}" for title, numbers in found.items())

    def _overtime(self, rule, facts, when, as_of):
        if any(getattr(facts, k) is None for k in rule.required_inputs):
            raise CalculatorRefusal("missing_calculation_inputs")
        if (
            facts.night is True
            and facts.day_type == "ordinary"
            and facts.prior_daytime_overtime is None
        ):
            raise CalculatorRefusal(
                "missing_calculation_inputs", "prior_daytime_overtime"
            )
        try:
            inp = OvertimeInputs(
                hourly_wage=facts.hourly_wage,
                hours=facts.hours,
                day_type=facts.day_type,
                night=facts.night,
                prior_daytime_overtime=facts.prior_daytime_overtime,
            )
        except ValidationError as exc:
            raise CalculatorRefusal("invalid_calculation_inputs", str(exc.errors()[0]["msg"])) from exc
        day = DAY_FACTOR[inp.day_type]
        if inp.night:
            if inp.day_type == "ordinary":
                daytime = Decimal("1.5") if inp.prior_daytime_overtime else Decimal("1.0")
                prior_label = "true" if inp.prior_daytime_overtime else "false"
                if inp.prior_daytime_overtime:
                    prior_note = (
                        "Trước đó cùng ngày có làm thêm ban ngày: mức ban ngày dùng 150%, "
                        "nên ban đêm ngày thường = 150% + 30% + 20% × 150% "
                        "(Nghị định 145/2020/NĐ-CP Điều 57 khoản 1 điểm b1)."
                    )
                else:
                    prior_note = (
                        "Trước đó cùng ngày không làm thêm ban ngày: mức ban ngày dùng 100%, "
                        "nên ban đêm ngày thường = 150% + 30% + 20% × 100% "
                        "(Nghị định 145/2020/NĐ-CP Điều 57 khoản 1 điểm b1)."
                    )
            else:
                daytime = DAYTIME_FACTOR[inp.day_type]
                prior_label = "not_required"
                prior_note = (
                    "Ngày nghỉ hằng tuần/lễ dùng mức ban ngày cố định "
                    f"{_pct(daytime)}; không cần dữ kiện làm thêm ban ngày trước đó."
                )
            factor = day + Decimal("0.3") + Decimal("0.2") * daytime
            formula = (
                f"đơn giá giờ × ({_pct(day)} + 30% + 20% × {_pct(daytime)}) × số giờ "
                f"= {_num(inp.hourly_wage)} × {_num(factor)} × {_num(inp.hours)}"
            )
            notes = (
                prior_note,
                "Kết quả đã gồm mức cộng thêm ít nhất 30% cho làm việc ban đêm theo Điều 98 khoản 2.",
            )
            basis = (*OVERTIME_DAY_BASIS, OVERTIME_POINT[inp.day_type], *OVERTIME_NIGHT_BASIS)
        else:
            factor = day
            prior_label = "not_required"
            formula = (
                f"đơn giá giờ × {_pct(day)} × số giờ = "
                f"{_num(inp.hourly_wage)} × {_num(day)} × {_num(inp.hours)}"
            )
            notes = ("Mức ít nhất theo Điều 98 khoản 1; người sử dụng lao động có thể trả cao hơn.",)
            basis = (*OVERTIME_DAY_BASIS, OVERTIME_POINT[inp.day_type])
        try:
            raw = inp.hourly_wage * factor * inp.hours
            result = _money(raw)
        except (InvalidOperation, ValueError, ArithmeticError) as exc:
            raise CalculatorRefusal(
                "invalid_calculation_inputs", "decimal result out of range"
            ) from exc
        citations = self._check_basis(basis, when, as_of)
        explanation = (
            f"Kết quả tính: {_num(result)} VND.\n"
            f"Công thức: tiền lương làm thêm giờ = {formula} = {_num(result)} VND.\n"
            f"Đầu vào: đơn giá giờ {_num(inp.hourly_wage)} VND/giờ; {_num(inp.hours)} giờ; "
            f"{DAY_LABEL[inp.day_type]}; " + ("ban đêm." if inp.night else "ban ngày.") + "\n"
            f"Quy tắc áp dụng từ {rule.valid_from:%d/%m/%Y}."
        )
        return CalculationResult(
            rule_id=rule.rule_id,
            rule_version=rule.rule_version,
            valid_from=rule.valid_from,
            valid_to=rule.valid_to,
            applicable_date=when,
            inputs={
                "hourly_wage": _plain(inp.hourly_wage),
                "hours": _plain(inp.hours),
                "day_type": inp.day_type,
                "night": "true" if inp.night else "false",
                "prior_daytime_overtime": prior_label,
                "factor": _plain(factor),
            },
            formula=formula,
            result=_plain(result),
            unit="VND",
            rounding_rule=rule.rounding_rule,
            legal_basis_ids=basis,
            basis=citations,
            explanation=explanation,
            notes=notes,
        )

    def _annual_leave(self, rule, facts, when, as_of):
        if facts.credited_months is None or facts.category is None:
            raise CalculatorRefusal("missing_calculation_inputs")
        if facts.seniority_days is None and facts.completed_years is None:
            raise CalculatorRefusal("missing_calculation_inputs")
        try:
            inp = AnnualLeaveInputs(
                credited_months=facts.credited_months,
                category=facts.category,
                seniority_days=facts.seniority_days,
                completed_years=facts.completed_years,
            )
        except ValidationError as exc:
            raise CalculatorRefusal("invalid_calculation_inputs", str(exc.errors()[0]["msg"])) from exc
        base = BASE_LEAVE_DAYS[inp.category]
        extra = inp.extra_days
        total = base + extra
        if inp.credited_months == 12:
            raw = Decimal(total)
            formula = f"{base} ngày cơ bản + {extra} ngày thâm niên = {_num(raw)} ngày"
            basis = (*LEAVE_FULL_BASIS, LEAVE_POINT[inp.category])
        else:
            raw = Decimal(total) * Decimal(inp.credited_months) / Decimal(12)
            formula = (
                f"({base} ngày cơ bản + {extra} ngày thâm niên) × {inp.credited_months} tháng / 12 "
                f"= {_num(_money(raw))} ngày"
            )
            basis = (*LEAVE_FULL_BASIS, LEAVE_POINT[inp.category], *LEAVE_PART_BASIS)
        result = _money(raw)
        citations = self._check_basis(basis, when, as_of)
        sen_inputs = {"completed_years": str(inp.completed_years)} if inp.completed_years is not None else {}
        sen_inputs["seniority_days"] = str(extra)
        explanation = (
            f"Kết quả tính: {_num(result)} ngày làm việc.\n"
            f"Công thức: {formula}.\n"
            f"Đầu vào: {inp.credited_months} tháng được tính; {CATEGORY_LABEL[inp.category]}; {extra} ngày thâm niên.\n"
            f"Quy tắc áp dụng từ {rule.valid_from:%d/%m/%Y}."
        )
        return CalculationResult(
            rule_id=rule.rule_id,
            rule_version=rule.rule_version,
            valid_from=rule.valid_from,
            valid_to=rule.valid_to,
            applicable_date=when,
            inputs={
                "credited_months": str(inp.credited_months),
                "category": inp.category,
                **sen_inputs,
            },
            formula=formula,
            result=_plain(result),
            unit="day",
            rounding_rule=rule.rounding_rule,
            legal_basis_ids=basis,
            basis=citations,
            explanation=explanation,
            notes=("Chưa gồm các ngày nghỉ tăng thêm theo quy định riêng của ngành, nghề nếu có.",),
        )

    def _severance(self, rule, facts, when, as_of):
        if facts.eligible is None or facts.net_months is None or facts.average_salary_6_months is None:
            raise CalculatorRefusal("missing_calculation_inputs")
        try:
            inp = SeveranceInputs(
                eligible=facts.eligible,
                net_months=facts.net_months,
                average_salary_6_months=facts.average_salary_6_months,
            )
        except ValidationError as exc:
            raise CalculatorRefusal("eligibility_not_established" if facts.eligible is not True else "invalid_calculation_inputs", str(exc.errors()[0]["msg"])) from exc
        years, extra = divmod(inp.net_months, 12)
        extra_years = Decimal(0) if extra == 0 else (Decimal("0.5") if extra <= 6 else Decimal(1))
        counted_years = Decimal(years) + extra_years
        raw = counted_years * (inp.average_salary_6_months / 2)
        result = _money(raw)
        formula = (
            f"{years} năm + {extra} tháng lẻ → {_num(counted_years)} năm tính trợ cấp; "
            f"{_num(counted_years)} × 50% × {_num(inp.average_salary_6_months)} VND "
            f"= {_num(result)} VND"
        )
        citations = self._check_basis(SEVERANCE_BASIS, when, as_of)
        explanation = (
            f"Kết quả tính: {_num(result)} VND.\n"
            f"Công thức: {formula}.\n"
            f"Đầu vào: đủ điều kiện hưởng trợ cấp thôi việc; {inp.net_months} tháng tính trợ cấp; "
            f"lương bình quân 6 tháng {_num(inp.average_salary_6_months)} VND.\n"
            f"Quy tắc áp dụng từ {rule.valid_from:%d/%m/%Y}."
        )
        return CalculationResult(
            rule_id=rule.rule_id,
            rule_version=rule.rule_version,
            valid_from=rule.valid_from,
            valid_to=rule.valid_to,
            applicable_date=when,
            inputs={
                "eligible": "true",
                "net_months": str(inp.net_months),
                "average_salary_6_months": _plain(inp.average_salary_6_months),
                "counted_years": _plain(counted_years),
            },
            formula=formula,
            result=_plain(result),
            unit="VND",
            rounding_rule=rule.rounding_rule,
            legal_basis_ids=SEVERANCE_BASIS,
            basis=citations,
            explanation=explanation,
            notes=("Chỉ áp dụng trợ cấp thôi việc (Điều 46), không phải trợ cấp mất việc làm (Điều 47).",),
        )


def _pct(value: Decimal) -> str:
    return _plain(value * 100) + "%"
