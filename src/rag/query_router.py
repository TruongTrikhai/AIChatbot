"""Conservative six-action routing before retrieval and after evidence checks."""

from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
import re
from typing import Literal

from src.ingestion.manifest import load_legal_manifest
from src.rag.bm25 import DOCUMENT
from src.rag.query_rewriter import FULL_DATE, QueryPair, normalize, rewrite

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
PAST = re.compile(
    r"hồi trước|trước đây|cách đây|năm trước|ngày trước|ngày xưa|tháng trước|năm ngoái"
)
RULES = {
    "overtime": ("hourly_wage", "hours", "day_type", "night"),
    "annual_leave": ("credited_months", "category", "seniority_days"),
    "severance": ("eligible", "net_months", "average_salary_6_months"),
}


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
    credited_months: int | None = None
    category: str | None = None
    seniority_days: int | None = None
    eligible: bool | None = None
    net_months: int | None = None
    average_salary_6_months: Decimal | None = None

    def __post_init__(self):
        if self.applicable_date is not None and type(self.applicable_date) is not date:
            raise ValueError("Expected a calendar date")
        for value in (self.hourly_wage, self.hours, self.average_salary_6_months):
            if value is not None and (
                not isinstance(value, Decimal) or not value.is_finite() or value <= 0
            ):
                raise ValueError("Expected a finite positive Decimal")
        for value in (self.credited_months, self.seniority_days, self.net_months, self.work_region):
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("Invalid count")
        if self.work_region is not None and self.work_region not in range(1, 5):
            raise ValueError("Invalid region")
        if self.day_type not in {None, "ordinary", "weekly_rest", "holiday"}:
            raise ValueError("Invalid day type")
        if any(v is not None and type(v) is not bool for v in (self.night, self.eligible)):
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
    applicable_date: date | None
    missing_facts: tuple[str, ...] = ()
    calculation: str | None = None
    needs_evidence: bool = False
    facts: Facts = Facts()
    exact_lookup: bool = False

    @property
    def can_calculate(self):
        return self.action == "calculate" and not self.needs_evidence

    def retrieve(self, store, mode="E3", *, limit=None):
        if not self.needs_evidence or self.applicable_date is None:
            raise ValueError("No pending retrieval")
        if self.exact_lookup:
            return store.lookup(self.query.original_query, self.applicable_date)
        return store.search(
            self.query.original_query,
            self.applicable_date,
            mode,
            rewritten=self.query.rewritten_query,
            limit=limit,
        )


def _matches(text, patterns):
    return tuple(k for k, p in patterns.items() if re.search(rf"\b(?:{p})\b", text))


def _date(text, today):
    text = DOCUMENT.sub(" ", text)
    dates = set()
    for token in FULL_DATE.findall(text):
        parts = [int(x) for x in re.findall(r"\d+", token)]
        if not re.match(r"\d{4}-", token):
            parts.reverse()
        try:
            dates.add(date(*parts))
        except ValueError:
            return None
    if "hôm nay" in text:
        dates.add(today)
    if "hôm qua" in text:
        dates.add(today - timedelta(days=1))
    if dates:
        return next(iter(dates)) if len(dates) == 1 else None
    # Do not treat a document number as a date or pick a day within a month.
    if PAST.search(text) or re.search(
        r"\b(?:năm \d{4}|tháng \d{1,2}(?![\d.,]|\s*(?:triệu|nghìn|đồng|vnd))|\d{1,2}/\d{4}|ngày \d+/\d+)\b",
        text,
    ):
        return None
    return today


def _overtime_facts(text, facts):
    """Extract only explicit quantities. Leave conflicting or absent values unresolved."""
    updates = {}
    amounts = re.findall(
        r"(?<![\d.,-])(\d{1,3}(?:[ .]\d{3})+|\d+)\s*(?:đồng|đ|vnd|vnđ)\s*(?:/|mỗi|một)\s*giờ\b",
        text,
    )
    hours = re.findall(
        r"\b(?:tăng ca|làm thêm(?: giờ)?|ot)\s+(\d+(?:[.,]\d+)?)\s*(?:giờ|h)\b", text
    )
    if len(amounts) > 1:
        updates["hourly_wage"] = None
    if len(hours) > 1:
        updates["hours"] = None
    if len(amounts) == 1:
        updates["hourly_wage"] = Decimal(re.sub(r"[ .]", "", amounts[0]))
    if len(hours) == 1:
        updates["hours"] = Decimal(hours[0].replace(",", "."))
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
        choices = {v for k, v in mapping.items() if k in text and "không " + k not in text}
        if len(choices) == 1:
            updates[name] = choices.pop()
        elif len(choices) > 1:
            updates[name] = None
    for name, value in list(updates.items()):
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
        scope = s.replace("lương hưu", "hưu trí bhxh").replace("nghỉ việc riêng", "phép năm")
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
        when = None
        exact = False

        def decision(action, reason, missing=(), rule=None):
            return Decision(
                pair,
                action,
                reason,
                topics,
                domains,
                when,
                tuple(missing),
                rule,
                action in {"answer", "calculate"} and evidence == "pending",
                facts,
                exact,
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
        when = facts.applicable_date or _date(s, query_date)
        if when is None:
            return decision("clarify", "missing_or_ambiguous_date", ("event_date",))
        for topic in topics:
            covered, reason = self.manifest.check_topic_coverage(topic, when)
            if not covered:
                return decision("abstain", reason)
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
        if rule:
            if rule == "severance" and facts.eligible is False:
                return decision("answer", "ineligible_for_calculation")
            missing = [k for k in RULES[rule] if getattr(facts, k) is None]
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
            and not re.search(r"không xác định thời hạn|\d+ (?:tháng|năm)", s)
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
        return decision("answer", "in_scope")
