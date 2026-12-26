"""Conservative six-action routing before retrieval and after evidence checks."""

from dataclasses import dataclass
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
    "contract_probation": r"hđlđ|hợp đồng lao động|thử việc|tập nghề|đào tạo nghề|hợp đồng đào tạo|tuyển dụng|thuê lại lao động|cho thuê lại lao động|nội quy lao động|tạm hoãn(?: thực hiện)? hợp đồng|tạm hoãn|tạm chuyển|chuyển sang công việc khác|giao kèo|hình thức hợp đồng|nội dung hợp đồng|thỏa thuận miệng|lao động cao tuổi|người lao động chưa thành niên|không trọn thời gian|bán thời gian|phân biệt đối xử",
    "wage_overtime": r"lương|tăng ca|làm thêm|ot|khấu trừ lương|ngừng việc|làm đêm|tiền lương|trả lương|tạm ứng lương|chậm trả lương|không trả đủ lương|bảng chấm công|trả theo giờ|mức lương tối thiểu|lương tối thiểu|tiền lương tháng|mức trần tiền lương|mức tối thiểu(?: tháng| giờ| vùng)?",
    "leave": r"nghỉ phép|phép năm|nghỉ hằng năm|nghỉ hàng năm|nghỉ việc riêng|nghỉ không lương|nghỉ lễ|nghỉ tết|nghỉ hằng tuần|nghỉ hàng tuần|giờ làm việc|thời giờ|chuyển ca|nghỉ bù|nghỉ giữa giờ|nghỉ ca|nghỉ giữa hai ca|ca làm việc|ca của tôi|chuyển sang một ca|thời gian đi đường|nghỉ ốm|con ốm|chế độ nghỉ|nghỉ hưu|tuổi nghỉ hưu|nghỉ thai sản|kỳ nghỉ|yếu tố có hại|thời gian tiếp xúc",
    "termination": r"nghỉ ngang|nghỉ việc|đuổi việc|chấm dứt|sa thải|kỷ luật|thôi việc|mất việc|báo trước|đơn phương|trợ cấp thôi việc|trợ cấp mất việc|hết hạn hợp đồng|tạm hoãn|phương án sử dụng lao động",
    "social_insurance": r"bhxh|bảo hiểm xã hội|ốm đau|thai sản|lương hưu|hưu trí|chốt sổ|tai nạn lao động|bệnh nghề nghiệp|chế độ ốm đau|nghỉ ốm|con ốm|khám chữa bệnh|chế độ thai sản|bảo hiểm y tế|bhy t|hồ sơ đề nghị hưởng trợ cấp ốm đau|hồ sơ hưởng chế độ thai sản|hồ sơ hưởng lương hưu",
    "unemployment_insurance": r"bhtn|bảo hiểm thất nghiệp|trợ cấp thất nghiệp|luật việc làm|hồ sơ trợ cấp thất nghiệp|thu hồi trợ cấp thất nghiệp|bảo lưu thời gian đóng",
}
OUTSIDE = {
    "tax": r"thuế|giảm trừ gia cảnh",
    "family": r"ly hôn|giành quyền nuôi con|chia tài sản|đăng ký kết hôn",
    "land": r"đất đai|tách thửa|sổ đỏ|thuê nhà|thuê căn hộ",
    "criminal": r"hình sự|phạt tù|tội danh",
    "procedure": r"soạn đơn kiện|soạn đơn khởi kiện|thủ tục đăng ký khai sinh|đăng ký khai sinh|khai sinh|hộ tịch",
    "immigration": r"hộ chiếu|thị thực|visa|giấy phép lao động cho người nước ngoài|xuất cảnh|nhập cảnh",
    "intellectual_property": r"sáng chế|nhãn hiệu|bản quyền|sở hữu trí tuệ",
    "civil": r"vay tiền|đòi lãi|hợp đồng vay|thừa kế|bồi thường dân sự",
    "traffic": r"vượt đèn đỏ|vi phạm giao thông|mức phạt giao thông|biên bản giao thông|xe máy",
    "commercial_insurance": r"bảo hiểm vật chất|bảo hiểm ô tô|bảo hiểm xe|bồi thường bảo hiểm",
}
DISPUTE = re.compile(
    r"giả mạo|giả chữ ký|giám định chữ ký|chứng cứ mâu thuẫn|chứng cứ trái ngược|"
    r"ai thắng kiện|tòa sẽ|bản nào (?:là )?thật|phán quyết|hồ sơ mâu thuẫn|"
    r"trái nhau|trái ngược|phủ nhận|nói dối|hai hồ sơ|hai địa điểm khác nhau|"
    r"quyết định hộ tôi|kết luận chắc chắn|chứng từ.*phủ nhận|hồ sơ.*khác nhau"
)
LABOR_CONTEXT = re.compile(
    r"người lao động|người sử dụng lao động|doanh nghiệp|công ty|xí nghiệp|"
    r"người làm công|công nhân|việc làm|lao động|hợp đồng|tiền lương|trả lương|"
    r"bảo hiểm xã hội|bhxh|bảo hiểm thất nghiệp|bhtn|nghỉ phép|phép năm|"
    r"làm thêm|tăng ca|chấm dứt hợp đồng|nghỉ việc|kỷ luật|sa thải|hưu trí|lương hưu"
)
NEGATED_TOPIC = re.compile(
    r"\bkhông\s+(?:hỏi|quan tâm|muốn hỏi|cần hỏi|bàn về|tính)\s*"
    r"(?:(?:về|đến)\s+)?([^,.;!?]*)"
)
RULES = {
    "overtime": ("hourly_wage", "hours", "day_type", "night"),
    "annual_leave": ("credited_months", "category", "seniority_days"),
    "severance": ("eligible", "net_months", "average_salary_6_months"),
}
from src.rag.fact_extraction import (  # noqa: E402
    MAX_DECIMAL_DIGITS,
    MAX_DECIMAL_PLACES,
    SEVERANCE_NEGATIVE,
    bounded_positive_decimal,
    extract_annual_leave,
    extract_overtime,
    extract_severance,
    find_prior_daytime,
    merge_leave_observations,
    merge_observations,
    overtime_negation,
)

# Kept as module-level names for existing imports and tests.
__all__ = [
    "MAX_DECIMAL_DIGITS",
    "MAX_DECIMAL_PLACES",
    "bounded_positive_decimal",
    "find_prior_daytime",
    "overtime_negation",
]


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
    # Local applicability checks also need facts in clauses omitted from retrieval.
    scope_question: str = ""

    @property
    def applicable_date(self):
        return self.timing.applicable_date

    @property
    def required_topics(self):
        """Keep all topics unless a single final question follows declarative background."""
        if len(self.topics) < 2 or self.exact_lookup or self.excluded_topics or self.excluded_domains:
            return self.topics
        text = normalize(self.query.original_query)
        background, _, question = text.rpartition(". ")
        if not background or not question.endswith("?") or text.count("?") != 1:
            return self.topics
        if re.search(
            r"\b(?:hỏi|hãy|muốn biết|giải thích|tư vấn|cho biết|tính giúp|đề nghị|"
            r"bao nhiêu|bao lâu|thế nào|khi nào|ra sao|được không|hay không)\b",
            background,
        ):
            return self.topics
        requested = _matches(_scope(_mask_negated_topics(question)), TOPICS)
        if len(requested) == 1 and requested[0] in self.topics:
            return requested
        return self.topics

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


def _mask_negated_topics(text):
    return NEGATED_TOPIC.sub(" ", text)


def _outside_dominant(text, topics, domains):
    """Treat an explicit non-labour subject as out of scope when no labour relation is asked."""
    if not domains or not topics:
        return False
    strong_labour = re.search(
        r"người lao động|người sử dụng lao động|công ty|doanh nghiệp|xí nghiệp|"
        r"hợp đồng lao động|hđlđ|chấm dứt hợp đồng|nghỉ việc|trợ cấp thôi việc|"
        r"bảo hiểm xã hội|bhxh|bảo hiểm thất nghiệp|bhtn|làm thêm|tăng ca|"
        r"nghỉ phép|phép năm|thử việc|sa thải|kỷ luật lao động|trả lương|"
        r"người làm công|công nhân|lao động thuê lại|phân biệt đối xử|"
        r"người sử dụng lao động",
        text,
    )
    return not strong_labour


REQUEST_WORD = re.compile(
    r"\b(?:bao nhiêu|thế nào|như thế nào|nào|ai|khi nào|gì|được không|có phải|"
    r"có được|tại sao|vì sao|hay không|không)\b|[?]"
)


def _isolated_parts(text):
    sentence_parts = re.split(r"(?<!\d)\.|\.(?!\d)|[;?]+", text)
    result = []
    for sentence in sentence_parts:
        for part in re.split(r"\s*(?:\bvà\b|\bcòn\b)\s*", sentence):
            stripped = part.strip(" ,")
            if stripped:
                result.append(stripped)
    return result


def _supported_part(text, accepted, excluded):
    """Only isolate independent requests. Never drop a condition from a combined question."""
    if re.search(
        r"\b(?:trừ khi|với điều kiện|phụ thuộc|do đó|để tính|nếu như)\b", text
    ):
        return None
    parts = _isolated_parts(text)
    kept = []
    accepted_request = False
    excluded_request = False
    for part in parts:
        topics = set(_matches(_scope(part), TOPICS))
        outside = _matches(part, OUTSIDE)
        request = bool(REQUEST_WORD.search(part))
        if outside and re.search(r"\b(?:nếu|trừ khi|phụ thuộc|để tính)\b", part):
            return None
        if topics.intersection(excluded):
            if request:
                excluded_request = True
            # A pure context sentence before the actual question may be omitted;
            # a conditional/combined excluded question is still conservative below.
            if not topics.intersection(accepted):
                continue
        if topics.intersection(accepted):
            if outside and not topics.intersection(accepted):
                continue
            if outside:
                return None
            kept.append(part)
            if request:
                accepted_request = True
            continue
        if outside:
            continue
        # Keep neutral context such as a factual setup sentence.
        if LABOR_CONTEXT.search(part):
            kept.append(part)
    if excluded_request and not accepted_request:
        return None
    scoped = ". ".join(kept)
    if not scoped or set(_matches(_scope(scoped), TOPICS)) != set(accepted):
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


def _overtime_facts(text, facts):
    """Extract only explicit current facts; prior clauses never overwrite them."""
    return merge_observations(facts, extract_overtime(text))


def _annual_leave_facts(text, facts):
    return merge_leave_observations(facts, extract_annual_leave(text))


def _severance_facts(text, facts):
    return merge_leave_observations(facts, extract_severance(text))


CALCULATION_REQUEST = re.compile(
    r"(?:\b(?:hãy\s+|giúp\s+tôi\s+|tính\s+giúp\s+|tính\s+hộ\s+)?tính(?:\s+(?:thử|ra))?\s+"
    r"(?:tiền|tổng|số|mức|ngày|giờ|trợ\s+cấp|phép|nghỉ\s+(?:hằng|hàng)\s+năm|"
    r"lương\s+làm\s+thêm|tiền\s+làm\s+thêm|tiền\s+tăng\s+ca|phép\s+năm|"
    r"ot|tăng\s+ca|làm\s+thêm(?:\s+giờ)?)|"
    r"\b(?:tôi|em|mình)\s+(?:muốn|cần|phải|được)\s+tính\b|"
    r"\b(?:hãy|giúp)\s+tính\b|"
    r"\bbao\s+nhiêu\s+tiền\b|\bđược\s+mấy\s+tiền\b|"
    r"\btổng\s+cộng\s+bao\s+nhiêu\b|"
    r"\bđược\s+bao\s+nhiêu\s+(?:đồng|tiền|ngày)\b|"
    r"\bnhận\s+bao\s+nhiêu\b|\bmấy\s+ngày\s+phép\b|"
    r"\bbao\s+nhiêu\s+ngày\s+(?:làm\s+việc\s+)?(?:nghỉ|phép)\b|"
    r"\btổng\s+cộng\s+bao\s+nhiêu\s+ngày\b|\b\d+\s+ngày\s+phép\b)"
)
NON_REQUEST_PREFIX = re.compile(
    r"\b(?:cách|phương\s+pháp|công\s+thức|quy\s+định|để|khi|dùng|áp\s+dụng|"
    r"căn\s+cứ|làm\s+căn\s+cứ|theo|phục\s+vụ|nhằm|xét)\s*$"
)


def _calculation(text):
    if re.search(
        r"\b(?:cách tính|công thức|phương pháp tính|tính thế nào|tính như thế nào|"
        r"quy định cách tính|tỷ lệ ot|mức ot)\b",
        text,
    ):
        return None
    if not CALCULATION_REQUEST.search(text):
        return None
    # Ignore embedded uses such as "căn cứ tính trợ cấp thôi việc" or "khi tính phép năm".
    for match in CALCULATION_REQUEST.finditer(text):
        prefix = text[max(0, match.start() - 35) : match.start()]
        if match.group(0).lstrip().startswith("tính") and NON_REQUEST_PREFIX.search(prefix):
            continue
        break
    else:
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
        confirmed=False,
        evidence: Literal[
            "pending",
            "verified",
            "insufficient_evidence",
            "missing_exception_basis",
            "stale_source",
        ] = "pending",
    ) -> Decision:
        """Answer/calculate are intents until the caller supplies an evidence verdict.

        `confirmed` says that `facts` were stated after or outside `text`. Only
        `model_router.ModelRouter` uses it.
        """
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
        topic_text = _mask_negated_topics(s)
        scope = _scope(topic_text)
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
                scope_question=text,
            )

        article = bool(re.search(r"\bđiều\s*\d+", s))
        document = bool(
            DOCUMENT.search(s)
            or re.search(
                r"\b(?:bllđ|bộ luật lao động|luật việc làm|luật bhxh|luật bảo hiểm xã hội)\b", s
            )
        )
        if article and not document and not domains and not topics:
            return decision("clarify", "missing_document", ("doc_number",))
        exact_reference = document and (article or (not topics and not domains))
        substantive_question = bool(
            "?" in text
            or re.search(
                r"\b(?:có phải|không|như thế nào|bao nhiêu|ai|khi nào|ở đâu|"
                r"\bgì\b|có được|được không|tại sao|vì sao|thế nào|hay không)\b",
                s,
            )
        )
        exact = exact_reference and (
            not substantive_question
            or bool(re.match(r"^(?:trích|cho xem|đọc|xem)\b", s))
        )
        if _outside_dominant(s, topics, domains) and not document:
            return decision("out_of_scope", "unsupported_domain")
        validity_query = (
            not domains
            and re.search(r"\b(?:nghị định|thông tư)\b", s)
            and re.search(r"hiệu lực|áp dụng", s)
        )
        # A question about validity still requires a resolved date before retrieval.
        if not topics and not exact and not validity_query:
            if domains or not LABOR_CONTEXT.search(s):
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
            if excluded:
                excluded_ids = {k for k, _ in excluded}
                accepted_request = any(
                    REQUEST_WORD.search(part)
                    and set(_matches(_scope(part), TOPICS)).intersection(topics)
                    for part in _isolated_parts(topic_text)
                )
                excluded_request = any(
                    REQUEST_WORD.search(part)
                    and set(_matches(_scope(part), TOPICS)).intersection(excluded_ids)
                    for part in _isolated_parts(topic_text)
                )
                if excluded_request and not accepted_request:
                    return decision("abstain", excluded[0][1])
            part = _supported_part(topic_text, topics, {k for k, _ in excluded})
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
        severance_conflict = (
            rule == "severance"
            and facts.eligible is True
            and bool(SEVERANCE_NEGATIVE.search(s))
        )
        if rule == "overtime":
            facts = _overtime_facts(s, facts)
            if overtime_negation(s):
                return decision(
                    "clarify",
                    "contradictory_overtime_statement",
                    ("overtime_conflict",),
                    rule,
                )
        elif rule == "annual_leave":
            facts = _annual_leave_facts(s, facts)
        elif rule == "severance":
            if severance_conflict:
                return decision(
                    "clarify",
                    "contradictory_severance_statement",
                    ("eligible_conflict",),
                    rule,
                )
            facts = _severance_facts(s, facts)
        if rule:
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
            and not re.search(
                r"mức trần|lần lương tối thiểu|bảo hiểm thất nghiệp|bhtn|bình quân|"
                r"làm căn cứ đóng|mức lương tối thiểu giờ",
                s,
            )
            and re.search(r"bao nhiêu|mức nào|của tôi|chỗ tôi|nơi tôi", s)
        ):
            return decision("clarify", "unknown_wage_region", ("work_region",))

        immediate_ground = re.search(
            r"cưỡng bức lao động|đánh đập|quấy rối tình dục|chậm trả lương|"
            r"không trả đủ lương|không được trả lương|trả lương không đúng hạn|"
            r"nguy hiểm đến tính mạng|sức khỏe|lạm dụng|mang thai|nghĩa vụ quân sự",
            s,
        )
        if (
            re.search(r"đơn phương|nghỉ ngay|chấm dứt ngay|nghỉ việc ngay", s)
            and re.search(r"không báo trước|nghỉ ngay hôm nay|chấm dứt ngay", s)
            and not re.search(r"\b(?:vì|do|lý do)\b", s)
            and facts.termination_ground is None
            and not immediate_ground
            and re.search(r"có quyền|có được|đúng không|được không", s)
        ):
            return decision(
                "clarify",
                "missing_immediate_termination_reason",
                ("reason_for_immediate_termination",),
            )

        duration_question = re.search(
            r"(?:báo trước|thời hạn báo trước)[^.;?!]*"
            r"(?:bao lâu|bao nhiêu ngày|mấy ngày|mấy hôm|mấy tuần|bao nhiêu tuần)|"
            r"(?:bao lâu|bao nhiêu ngày|mấy ngày|mấy hôm|mấy tuần|bao nhiêu tuần)[^.;?!]*báo trước",
            s,
        )
        cancel_notice = re.search(r"hủy|huỷ|đổi ý|rút lại|rút thông báo", s)
        remedy_question = re.search(
            r"trợ cấp thôi việc|trợ cấp mất việc|bồi thường", s
        ) and not duration_question
        employer_termination = re.search(
            r"(?:công ty|sếp|người sử dụng lao động|doanh nghiệp)[^.;?!]*"
            r"(?:đơn phương|chấm dứt|cho nghỉ việc|sa thải)",
            s,
        )
        contract_given = re.search(
            r"không xác định thời hạn|xác định thời hạn(?:\s+\d+\s*(?:tháng|năm))?|"
            r"(?:hđlđ|hợp đồng(?: lao động)?)(?:\s+(?:có|xác định|không xác định))?"
            r"\s*(?:thời hạn)?\s*\d+\s*(?:tháng|năm)|thời vụ",
            s,
        )
        if (
            re.search(r"nghỉ ngang|đơn phương|chấm dứt|nghỉ việc", s)
            and duration_question
            and facts.contract_type is None
            and not contract_given
            and not immediate_ground
            and not cancel_notice
            and not remedy_question
        ):
            missing = ["contract_type"]
            if (
                employer_termination
                and facts.termination_ground is None
                and not re.search(r"\b(?:vì|do|lý do)\s+\S+", s)
            ):
                missing.append("termination_ground")
            return decision("clarify", "unknown_contract", tuple(missing))
        if (
            "thử việc" in s
            and re.search(r"bao lâu|mấy ngày|bao nhiêu ngày", s)
            and facts.worker_group is None
            and not re.search(
                r"quản lý doanh nghiệp|cao đẳng|đại học|trung cấp|công nhân kỹ thuật", s
            )
        ):
            return decision("clarify", "unknown_job", ("worker_group",))

        if (
            re.search(r"chăm con ốm|trông con ốm|con ốm", s)
            and re.search(r"bao nhiêu ngày|tối đa|mấy ngày", s)
            and not re.search(r"\d+\s*(?:tuổi|tháng tuổi)|dưới\s*\d+|trên\s*\d+", s)
        ):
            return decision("clarify", "missing_child_age", ("child_age",))
        if (
            re.search(r"điều chuyển|tạm chuyển|chuyển sang việc khác", s)
            and re.search(r"đồng ý|văn bản|thỏa thuận", s)
            and re.search(r"có phải|có cần|được không", s)
            and not re.search(r"\d+\s*ngày|\b(?:vì|do|lý do)\b|hợp lệ", s)
        ):
            return decision(
                "clarify",
                "missing_transfer_facts",
                ("transfer_reason", "transfer_workdays", "proposed_workdays"),
            )
        if (
            re.search(r"ca(?: của tôi)?[^.;?!]*(?:tối đến sáng|đêm)|giờ ban đêm", s)
            and re.search(r"khoảng nào thực làm|xác định[^.;?!]*giờ ban đêm|nghỉ giữa ca", s)
            and not re.search(r"\d+\s*(?:giờ|h)|từ \d+[^,.;]*đến \d+|\d{1,2}:\d{2}", s)
        ):
            return decision(
                "clarify",
                "missing_shift_intervals",
                ("shift_start", "shift_end", "break_intervals"),
            )
        if (
            re.search(r"thời gian đi đường", s)
            and re.search(r"nghỉ phép|phép năm", s)
            and re.search(r"được cộng|có được|được tính", s)
            and not re.search(
                r"tàu hỏa|ô tô|xe khách|máy bay|tàu xe|phương tiện|\d+\s*ngày|"
                r"hai ngày|ba ngày|một ngày",
                s,
            )
        ):
            return decision(
                "clarify",
                "missing_travel_facts",
                ("travel_mode", "round_trip_days", "travel_credit_already_used"),
            )
        if (
            re.search(r"tuổi nghỉ hưu|đủ tuổi nghỉ hưu", s)
            and re.search(r"tháng nào|khi nào|năm nào|mốc nào", s)
            and not re.search(
                r"sinh\s+(?:tháng|năm)|năm sinh|\bnam\b|\bnữ\b|giới tính", s
            )
        ):
            return decision(
                "clarify",
                "missing_retirement_facts",
                ("birth_month", "birth_year", "sex"),
            )
        if (
            re.search(r"nghĩa vụ công dân", s)
            and re.search(r"tạm ứng lương|bắt buộc", s)
            and not re.search(r"\d+\s*ngày|nghĩa vụ\s+(?:quân sự|bầu cử|jury)", s)
        ):
            return decision(
                "clarify",
                "missing_civil_duty_facts",
                ("civil_duty", "absence_workdays"),
            )
        if (
            re.search(r"nghỉ giữa hai ca|chuyển ca", s)
            and re.search(r"đủ chưa|khoảng nghỉ", s)
            and not re.search(r"\d+\s*(?:giờ|h)|\d{1,2}:\d{2}|từ \d+", s)
        ):
            return decision(
                "clarify",
                "missing_shift_change_facts",
                ("previous_shift_end", "next_shift_start"),
            )
        if (
            re.search(r"thời hiệu xử lý kỷ luật", s)
            and re.search(r"hết thời hiệu|bao lâu|khi nào", s)
            and not re.search(r"ngày\s+\d{1,2}[/.-]\d{1,2}|xảy ra (?:ngày|vào)|\d+\s*tháng", s)
        ):
            return decision(
                "clarify",
                "missing_discipline_facts",
                ("violation_date", "violation_type", "protected_periods"),
            )
        if (
            re.search(r"trợ cấp thất nghiệp", s)
            and re.search(r"nộp hồ sơ", s)
            and re.search(r"trước đây|sau khi đã nghỉ|khi đó", s)
            and re.search(r"đúng hạn|thời hạn", s)
            and not re.search(r"ngày\s+\d{1,2}[/.-]\d{1,2}", s)
        ):
            return decision(
                "clarify",
                "missing_unemployment_filing_facts",
                ("event_date", "application_date"),
            )
        if (
            re.search(r"đợt ốm|ốm đau|nghỉ ốm", s)
            and re.search(r"bhxh|bảo hiểm xã hội", s)
            and re.search(r"trước đây|năm ấy|năm đó|sau này", s)
            and re.search(r"bao nhiêu ngày|tối đa|mấy ngày", s)
            and not re.search(
                r"ngày\s+\d{1,2}[/.-]\d{1,2}|\d+\s*tháng|\d+\s*năm|làm nghề|"
                r"địa bàn|vùng\s+(?:i{1,3}|iv|[1-4])",
                s,
            )
        ):
            return decision(
                "clarify",
                "missing_sick_leave_facts",
                (
                    "event_date",
                    "insurance_duration",
                    "job_hazard_class",
                    "workplace_location",
                    "insurance_category",
                ),
            )
        if (
            re.search(r"trợ cấp mất việc|bị cho nghỉ", s)
            and re.search(r"rất lâu|trước đây|cách đây", s)
            and re.search(r"thuộc diện|được hưởng|nhận trợ cấp", s)
            and not re.search(r"ngày\s+\d{1,2}[/.-]\d{1,2}|\d+\s*năm|\d+\s*tháng", s)
        ):
            return decision(
                "clarify",
                "missing_allowance_history",
                ("event_date", "termination_ground", "service_periods"),
            )
        if re.search(
            r"(?:tôi\s+)?(?:chưa|không)\s+(?:cung cấp|gửi|đính kèm|gửi kèm)\s+"
            r"(?:bản\s+)?(?:thỏa thuận|hợp đồng|thông báo|văn bản|tài liệu)", s
        ) and (
            re.search(r"bạn có tra|tra cho tôi|không thể xác định|chưa có", s)
            or re.search(
                r"theo (?:hợp đồng|thỏa thuận|văn bản|thông báo) riêng|"
                r"tỷ lệ hoàn trả|điều khoản riêng|thỏa thuận riêng",
                s,
            )
        ):
            return decision("abstain", "insufficient_evidence")
        return decision("answer", "partial_coverage" if excluded or domains else "in_scope")
