"""Conservative six-action routing before retrieval and after evidence checks."""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
import re
from typing import Literal

from src.ingestion.manifest import load_legal_manifest
from src.rag import temporal
from src.rag.transitions import Case
from src.rag.bm25 import DOCUMENT, normalize as normalize_number
from src.rag.query_rewriter import QueryPair, normalize, rewrite

Action = Literal["answer", "calculate", "clarify", "out_of_scope", "escalate", "abstain"]
TOPICS = {
    "contract_probation": r"hđlđ|hợp đồng lao động|thử việc|tập nghề|đào tạo nghề|hợp đồng đào tạo|tuyển dụng|thuê lại lao động|nội quy lao động",
    "wage_overtime": r"lương|tăng ca|làm thêm|ot|khấu trừ lương|ngừng việc|làm đêm",
    "leave": r"nghỉ phép|phép năm|nghỉ hằng năm|nghỉ hàng năm|nghỉ việc riêng|nghỉ không lương|nghỉ lễ|nghỉ tết|nghỉ hằng tuần|giờ làm việc|thời giờ|chuyển ca|nghỉ bù|nghỉ hàng tuần|nghỉ giữa giờ|nghỉ ca",
    "termination": r"nghỉ ngang|nghỉ việc|đuổi việc|chấm dứt|sa thải|kỷ luật|thôi việc|mất việc|báo trước",
    "social_insurance": r"bhxh|bảo hiểm xã hội|ốm đau|thai sản|lương hưu|chốt sổ|tai nạn lao động",
    "unemployment_insurance": r"bhtn|bảo hiểm thất nghiệp|trợ cấp thất nghiệp|luật việc làm",
}
OUTSIDE = {
    "tax": r"thuế|giảm trừ gia cảnh",
    "family": r"ly hôn|giành quyền nuôi con|chia tài sản|đăng ký kết hôn",
    "land": r"đất đai|tách thửa|sổ đỏ|thuê nhà|thuê căn hộ",
    "criminal": r"hình sự|phạt tù|tội danh",
    "procedure": r"soạn đơn kiện|soạn đơn khởi kiện",
    "immigration": r"hộ chiếu|thị thực|visa",
}
DISPUTE = re.compile(
    r"giả mạo|giả chữ ký|giám định chữ ký|chứng cứ mâu thuẫn|chứng cứ trái ngược|"
    r"ai thắng kiện|tòa sẽ|bản nào (?:là )?thật|phán quyết|hồ sơ mâu thuẫn"
)
RULES = {
    "overtime": ("hourly_wage", "hours", "day_type", "night"),
    "annual_leave": ("credited_months", "category", "seniority_days"),
    "severance": ("eligible", "net_months", "average_salary_6_months"),
}
MAX_DECIMAL_DIGITS = 15
MAX_DECIMAL_PLACES = 4
PRIOR_MARKER = re.compile(
    r"\b(?:trước đó|trước đây|trước buổi|buổi sáng cùng ngày|sáng cùng ngày|"
    r"đầu ngày hôm đó|ban ngày trước đó)\b"
)
OVERTIME_ACTION = re.compile(r"\b(?:tăng ca|làm thêm(?:\s+giờ)?|ot)\b")
PRIOR_UNCERTAIN = re.compile(
    r"\b(?:không rõ|chưa rõ|không biết|chưa biết|chưa xác định|không nhớ)\b"
)
PRIOR_NEGATIVE = re.compile(
    r"\b(?:không|chưa|chẳng)(?:\s+(?:có|hề|từng)){0,2}\s+(?:\w+\s+){0,2}?"
    r"(?:tăng ca|làm thêm(?:\s+giờ)?|ot)\b"
)
GENERAL_NEGATIVE = re.compile(
    r"\b(?:không|chẳng|chưa)(?:\s+(?:hề|từng|có)){0,2}\s+"
    r"(?:tăng ca|làm thêm(?:\s+giờ)?|ot)\b"
)
SEVERANCE_NEGATIVE = re.compile(
    r"\b(?:không|chẳng|chưa)\s+đủ\s+(?:điều kiện|tiêu chuẩn)\b"
)
SENTENCE = re.compile(r"[^.;!?\n]+")


def bounded_positive_decimal(value):
    """Finite positive Decimal with bounded significant digits and scale."""
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        return False
    digits, exponent = value.as_tuple()[1], value.as_tuple()[2]
    if len(digits) > MAX_DECIMAL_DIGITS or value >= Decimal(10) ** MAX_DECIMAL_DIGITS:
        return False
    if exponent < -MAX_DECIMAL_PLACES:
        return False
    return True


def _sentences(text):
    for match in SENTENCE.finditer(text):
        yield match.start(), match.end(), match.group(0)


def _clauses(sentence, offset):
    for match in re.finditer(r"[^,;]+", sentence):
        start, stop = offset + match.start(), offset + match.end()
        yield start, stop, sentence[match.start() : match.end()]


def find_prior_daytime(text):
    """Return (value, start, stop) for prior daytime overtime clauses.

    value True/False when explicit; None when uncertain, interrogative, or
    conflicting inside the same turn. Only the prior clause is returned so
    wage/hours in another comma clause remain available to the router.
    """
    findings = []
    for start, stop, sentence in _sentences(text):
        if not PRIOR_MARKER.search(sentence) or not OVERTIME_ACTION.search(sentence):
            continue
        clauses = list(_clauses(sentence, start))
        consumed = set()
        for index, (c_start, c_stop, clause) in enumerate(clauses):
            if index in consumed or not PRIOR_MARKER.search(clause):
                continue
            target_start, target_stop, target = c_start, c_stop, clause
            consumed.add(index)
            if not OVERTIME_ACTION.search(target) and index + 1 < len(clauses):
                n_start, n_stop, next_clause = clauses[index + 1]
                target_stop = n_stop
                target = target + " " + next_clause
                consumed.add(index + 1)
            if not OVERTIME_ACTION.search(target) and not PRIOR_UNCERTAIN.search(target):
                continue
            interrogative = (
                "?" in sentence
                or text[stop : stop + 1] == "?"
                or bool(re.search(r"\b(?:phải\s+)?không\s*$", target.strip()))
            )
            if interrogative or PRIOR_UNCERTAIN.search(target):
                value = None
            elif PRIOR_NEGATIVE.search(target):
                value = False
            else:
                value = True
            findings.append((value, target_start, target_stop))
    if not findings:
        return []
    values = {value for value, _, _ in findings}
    value = values.pop() if len(values) == 1 else None
    return [(value, start, stop) for _, start, stop in findings]


def overtime_negation(text):
    """True when a non-prior clause asks to calculate OT but also denies doing OT."""
    for _, _, sentence in _sentences(text):
        for _, _, clause in _clauses(sentence, 0):
            if PRIOR_MARKER.search(clause):
                continue
            if GENERAL_NEGATIVE.search(clause):
                return True
    return False


@dataclass(frozen=True)
class Facts:
    """Validated case facts supplied by the caller, never copied between sessions."""

    applicable_date: date | None = None
    contract_type: str | None = None
    worker_group: str | None = None
    termination_ground: str | None = None
    work_region: int | None = None
    hourly_wage: Decimal | None = None
    hours: Decimal | None = None
    day_type: Literal["ordinary", "weekly_rest", "holiday"] | None = None
    night: bool | None = None
    prior_daytime_overtime: bool | None = None
    credited_months: int | None = None
    category: str | None = None
    seniority_days: int | None = None
    completed_years: int | None = None
    eligible: bool | None = None
    net_months: int | None = None
    average_salary_6_months: Decimal | None = None

    event_date: date | None = None
    event_start: date | None = None
    event_end: date | None = None
    transition: Case | None = None
    tenure_months: int | None = None
    salary_vnd: int | None = None

    def __post_init__(self):
        if self.transition is not None and not isinstance(self.transition, Case):
            raise ValueError("Expected a confirmed transition case")
        temporal.validate_dates(
            self.event_date, self.event_start, self.event_end, self.applicable_date
        )
        for value in (self.hourly_wage, self.hours, self.average_salary_6_months):
            if value is not None and not bounded_positive_decimal(value):
                raise ValueError("Expected a bounded finite positive Decimal")
        if self.salary_vnd is not None and (
            type(self.salary_vnd) is not int
            or self.salary_vnd <= 0
            or self.salary_vnd >= 10**MAX_DECIMAL_DIGITS
        ):
            raise ValueError("Expected positive bounded whole VND")
        for value in (
            self.credited_months,
            self.seniority_days,
            self.completed_years,
            self.net_months,
            self.work_region,
            self.tenure_months,
        ):
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("Invalid count")
        if self.work_region is not None and self.work_region not in range(1, 5):
            raise ValueError("Invalid region")
        if self.day_type not in {None, "ordinary", "weekly_rest", "holiday"}:
            raise ValueError("Invalid day type")
        if any(
            v is not None and type(v) is not bool
            for v in (self.night, self.prior_daytime_overtime, self.eligible)
        ):
            raise ValueError("Expected a boolean")
        for value in (
            self.contract_type,
            self.worker_group,
            self.termination_ground,
            self.category,
        ):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError("Invalid category")


@dataclass(frozen=True)
class Decision:
    query: QueryPair
    action: Action
    reason: str
    topics: tuple[str, ...]
    excluded_domains: tuple[str, ...]
    timing: temporal.Resolution
    missing_facts: tuple[str, ...] = ()
    calculation: str | None = None
    needs_evidence: bool = False
    facts: Facts = Facts()
    exact_lookup: bool = False
    excluded_topics: tuple[tuple[str, str], ...] = ()

    @property
    def applicable_date(self):
        return self.timing.applicable_date

    @property
    def filters(self):
        window = {}
        if self.timing.event_end:
            window["through"] = self.timing.event_end
        if self.excluded_topics:
            window["topics"] = self.topics
        return window

    @property
    def can_calculate(self):
        return self.action == "calculate" and not self.needs_evidence

    def retrieve(self, store, mode="E3", *, limit=None):
        if not self.needs_evidence or self.applicable_date is None:
            raise ValueError("No pending retrieval")
        if self.exact_lookup:
            return store.lookup(self.query.original_query, self.applicable_date, **self.filters)
        return store.search(
            self.query.original_query,
            self.applicable_date,
            mode,
            rewritten=self.query.rewritten_query,
            limit=limit,
            **self.filters,
        )


def _matches(text, patterns):
    return tuple(k for k, p in patterns.items() if re.search(rf"\b(?:{p})\b", text))


def _scope(text):
    return text.replace("lương hưu", "hưu trí bhxh").replace("nghỉ việc riêng", "phép năm")


def _supported_part(text, accepted, excluded):
    """Only isolate independent requests. Never drop a condition from a combined question."""
    if excluded and re.search(r"\b(?:nếu|trừ khi|với điều kiện|phụ thuộc|do đó|để tính)\b", text):
        return None
    parts = re.split(r"\s*(?:[;?]|\bvà\b|\bcòn\b)\s*", text)
    kept = []
    for part in parts:
        if not part:
            continue
        topics = set(_matches(_scope(part), TOPICS))
        if not topics and not _matches(part, OUTSIDE):
            return None
        if _matches(part, OUTSIDE) and re.search(r"\b(?:nếu|trừ khi|phụ thuộc|để tính)\b", part):
            return None
        if topics.intersection(excluded):
            continue
        if topics.intersection(accepted) and not _matches(part, OUTSIDE):
            kept.append(part)
    scoped = " và ".join(kept)
    if set(_matches(_scope(scoped), TOPICS)) != set(accepted):
        return None
    return scoped


def _negated_at(text, start):
    prefix = text[max(0, start - 30) : start]
    return bool(
        re.search(
            r"\b(?:không|chẳng|chưa)"
            r"(?:\s+(?:phải|là|uống|làm|làm thêm|làm việc|tăng ca))?\s*$",
            prefix,
        )
    )


def _in_spans(start, stop, spans):
    return any(start < e and stop > s for s, e in spans)


def _parse_bounded_decimal(raw):
    try:
        value = Decimal(raw)
    except Exception:
        return None
    return value if bounded_positive_decimal(value) else None


def _overtime_facts(text, facts):
    """Extract only explicit quantities. Leave conflicting or absent values unresolved."""
    updates = {}
    prior = find_prior_daytime(text)
    prior_spans = [(start, stop) for _, start, stop in prior]
    if prior:
        updates["prior_daytime_overtime"] = prior[0][0]
    amounts = [
        match
        for match in re.finditer(
            r"(?<![\d.,-])(\d{1,3}(?:[ .]\d{3})+|\d+)\s*(?:đồng|đ|vnd|vnđ)\s*(?:/|mỗi|một)\s*giờ\b",
            text,
        )
        if not _in_spans(match.start(), match.end(), prior_spans)
    ]
    hours = [
        match
        for match in re.finditer(
            r"\b(?:tăng ca|làm thêm(?: giờ)?|ot)\s+(\d+(?:[.,]\d+)?)\s*(?:giờ|h)\b", text
        )
        if not _in_spans(match.start(), match.end(), prior_spans)
    ]
    if len(amounts) > 1:
        updates["hourly_wage"] = None
    if len(hours) > 1:
        updates["hours"] = None
    if len(amounts) == 1:
        updates["hourly_wage"] = _parse_bounded_decimal(
            re.sub(r"[ .]", "", amounts[0].group(1))
        )
    if len(hours) == 1:
        updates["hours"] = _parse_bounded_decimal(hours[0].group(1).replace(",", "."))
    for name, mapping in (
        (
            "day_type",
            {
                "ngày thường": "ordinary",
                "ngày làm việc bình thường": "ordinary",
                "ngày nghỉ hằng tuần": "weekly_rest",
                "ngày nghỉ hàng tuần": "weekly_rest",
                "ngày lễ": "holiday",
            },
        ),
        ("night", {"ban đêm": True, "ban ngày": False}),
    ):
        positive, negative = set(), set()
        for label, value in mapping.items():
            for match in re.finditer(r"\b" + re.escape(label) + r"\b", text):
                if _in_spans(match.start(), match.end(), prior_spans):
                    continue
                if _negated_at(text, match.start()):
                    negative.add(value)
                else:
                    positive.add(value)
        if name == "night":
            choices = positive | {not value for value in negative}
        else:
            choices = positive - negative
            if negative:
                choices = choices if positive and not (positive & negative) else set()
                if not choices:
                    updates[name] = None
        if len(choices) == 1:
            updates[name] = choices.pop()
        elif len(choices) > 1 or (name == "day_type" and positive and negative):
            updates[name] = None
    for name, value in list(updates.items()):
        if name == "prior_daytime_overtime":
            updates[name] = value
            continue
        if value is None or (name in ("hours", "hourly_wage") and value <= 0):
            updates[name] = None
        elif getattr(facts, name) not in (None, value):
            updates[name] = None
    return replace(facts, **updates)


def _calculation(text):
    if re.search(
        r"\b(?:cách tính|công thức|phương pháp tính|tính thế nào|tính như thế nào)\b", text
    ):
        return None
    if not re.search(
        r"\b(?:tính(?! theo| như| từ| để| vào)|bao nhiêu tiền|được mấy tiền|tổng cộng bao nhiêu|được bao nhiêu đồng|nhận bao nhiêu)\b",
        text,
    ):
        return None
    if re.search(r"tăng ca|làm thêm|(?:\bot\b)", text):
        return "overtime"
    if re.search(r"phép năm|nghỉ (?:hằng|hàng) năm", text):
        return "annual_leave"
    if "trợ cấp thôi việc" in text:
        return "severance"
    return None


class QueryRouter:
    def __init__(self, manifest=None):
        self.manifest = manifest if manifest is not None else load_legal_manifest()

    def route(
        self,
        text: str,
        query_date: date,
        *,
        facts=Facts(),
        change_dates=(),
        evidence: Literal[
            "pending",
            "verified",
            "insufficient_evidence",
            "missing_exception_basis",
            "stale_source",
        ] = "pending",
    ) -> Decision:
        """Answer/calculate are intents until the caller supplies an evidence verdict."""
        if type(query_date) is not date or evidence not in {
            "pending",
            "verified",
            "insufficient_evidence",
            "missing_exception_basis",
            "stale_source",
        }:
            raise ValueError("Invalid query date or evidence verdict")
        pair = rewrite(text)
        s = normalize(text)
        scope = _scope(s)
        topics = _matches(scope, TOPICS)
        domains = _matches(s, OUTSIDE)
        if domains and (
            re.search(
                r"\bchỉ (?:hỏi|muốn hỏi|cần|quan tâm) (?:về )?(?:thuế|thủ tục tách thửa|ly hôn|hộ chiếu)",
                s,
            )
            or (
                len(topics) == 1 and re.search(r"^(?:cách |mức )?thuế (?:tncn|thu nhập cá nhân)", s)
            )
        ):
            topics = ()
        timing = temporal.Resolution(query_date, reason="not_requested")
        excluded = ()
        exact = False

        def decision(action, reason, missing=(), rule=None):
            return Decision(
                pair,
                action,
                reason,
                topics,
                domains,
                timing,
                tuple(missing),
                rule,
                action in {"answer", "calculate"} and evidence == "pending",
                facts,
                exact,
                excluded,
            )

        article = bool(re.search(r"\bđiều\s*\d+", s))
        document = bool(
            DOCUMENT.search(s)
            or re.search(
                r"\b(?:bllđ|bộ luật lao động|luật việc làm|luật bhxh|luật bảo hiểm xã hội)\b", s
            )
        )
        if article and not document and not domains:
            return decision("clarify", "missing_document", ("doc_number",))
        exact = document and (article or (not topics and not domains))
        if not topics and not exact:
            if domains or not re.search(
                r"lao động|bllđ|công ty|người làm công|công nhân|việc làm", s
            ):
                return decision("out_of_scope", "unsupported_domain")
            return decision("clarify", "unclear_request", ("topic",))
        if DISPUTE.search(s):
            return decision("escalate", "case_specific_evidence")
        changes = {
            day for doc in self.manifest.documents for day in (doc.valid_from, doc.valid_to) if day
        }
        changes.update(change_dates)
        timing = temporal.resolve(
            s,
            query_date,
            event_date=facts.event_date,
            event_start=facts.event_start,
            event_end=facts.event_end,
            applicable_date=facts.applicable_date,
            changes=changes,
        )
        when = timing.applicable_date
        if when is None:
            if timing.reason == "multiple_effective_periods":
                if facts.event_start:
                    return decision("abstain", timing.reason)
                return decision("clarify", timing.reason, ("applicable_period",))
            if timing.reason == "incomplete_event_interval":
                missing = "event_start" if facts.event_end else "event_end"
                return decision("clarify", timing.reason, (missing,))
            return decision("clarify", timing.reason, ("event_date",))
        if exact and not topics:
            numbers = {normalize_number(m[0]) for m in DOCUMENT.finditer(s)}
            documents = [
                d for d in self.manifest.documents if normalize_number(d.doc_number) in numbers
            ]
            if len(documents) == 1:
                doc = documents[0]
                if len(doc.topics) == 1:
                    topics = doc.topics
                elif normalize(doc.doc_title).startswith("luật bảo hiểm xã hội"):
                    # The act also carries secondary leave and termination tags.
                    topics = ("social_insurance",)
                elif not all(self.manifest.check_topic_coverage(t, when)[0] for t in doc.topics):
                    return decision("clarify", "ambiguous_document_topic", ("topic",))
        topics, excluded = temporal.coverage(self.manifest, topics, timing)
        if excluded or (domains and topics):
            if not topics:
                return decision("abstain", excluded[0][1])
            part = _supported_part(s, topics, {k for k, _ in excluded})
            if not part or exact:
                return decision("clarify", "separate_topics", ("topic",))
            pair = rewrite(part)
            s = part
        if evidence not in {"pending", "verified"}:
            return decision("abstain", evidence)
        if exact:
            return decision("answer", "exact_lookup")
        if (
            re.search(r"\b(?:tôi|em|mình) bị (?:sa thải|đuổi việc)", s)
            and re.search(r"đúng luật|hợp pháp|trái luật", s)
            and facts.termination_ground is None
            and not re.search(r"\b(?:vì|do|lý do)\b", s)
        ):
            return decision("clarify", "missing_dismissal_ground", ("termination_ground",))
        rule = _calculation(s)
        if rule == "overtime":
            facts = _overtime_facts(s, facts)
            if overtime_negation(s):
                return decision(
                    "clarify",
                    "contradictory_overtime_statement",
                    ("overtime_conflict",),
                    rule,
                )
        if rule:
            if rule == "severance" and facts.eligible is True and SEVERANCE_NEGATIVE.search(s):
                return decision(
                    "clarify",
                    "contradictory_severance_statement",
                    ("eligible_conflict",),
                    rule,
                )
            if rule == "severance" and facts.eligible is False:
                return decision("answer", "ineligible_for_calculation")
            missing = [k for k in RULES[rule] if getattr(facts, k) is None]
            if rule == "annual_leave" and facts.completed_years is not None:
                missing = [k for k in missing if k != "seniority_days"]
            if (
                rule == "overtime"
                and facts.night is True
                and facts.day_type == "ordinary"
                and facts.prior_daytime_overtime is None
            ):
                missing.append("prior_daytime_overtime")
            if missing:
                return decision("clarify", "missing_calculation_inputs", missing, rule)
            return decision("calculate", "calculator_inputs_present", rule=rule)
        if (
            "lương tối thiểu" in s
            and facts.work_region is None
            and not re.search(r"\bvùng (?:i{1,3}|iv|[1-4])\b", s)
            and re.search(r"bao nhiêu|mức nào|của tôi|chỗ tôi|nơi tôi", s)
        ):
            return decision("clarify", "unknown_wage_region", ("work_region",))
        if (
            re.search(r"nghỉ ngang|đơn phương|nghỉ việc", s)
            and "báo trước" in s
            and facts.contract_type is None
            and not re.search(
                r"không xác định thời hạn|(?:hđlđ|hợp đồng(?: lao động)?)(?: có thời hạn)? \d+ (?:tháng|năm)",
                s,
            )
        ):
            return decision("clarify", "unknown_contract", ("contract_type",))
        if (
            "thử việc" in s
            and re.search(r"bao lâu|mấy ngày|bao nhiêu ngày", s)
            and facts.worker_group is None
            and not re.search(
                r"quản lý doanh nghiệp|cao đẳng|đại học|trung cấp|công nhân kỹ thuật", s
            )
        ):
            return decision("clarify", "unknown_job", ("worker_group",))
        return decision("answer", "partial_coverage" if excluded or domains else "in_scope")
