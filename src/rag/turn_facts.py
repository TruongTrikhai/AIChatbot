"""Narrow Vietnamese slot parsing for dialogue. Never derive a wage basis or eligibility."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import re

from src.rag import temporal
from src.rag.bm25 import DOCUMENT
from src.rag.fact_extraction import (
    MAX_DECIMAL_DIGITS,
    bounded_positive_decimal,
    extract_annual_leave,
    extract_overtime,
    extract_severance,
)
from src.rag.query_rewriter import normalize
from src.rag.query_router import Facts

EVENT = {"event_date", "event_start", "event_end"}
CORRECTION = re.compile(
    r"\b(?:sửa|đính chính|nhầm|thực ra|đổi lại|đổi thành|đổi sang|chốt(?! sổ)|đúng là|ý tôi là|chính xác là|sai rồi)\b"
)
CONTRACT = re.compile(
    r"\b(?:không xác định thời hạn|xác định thời hạn|không thời hạn|thời vụ|(?:hđlđ|hợp đồng(?: lao động)?)(?: có thời hạn)? \d+ (?:tháng|năm))\b"
)
GROUP = re.compile(r"\b(?:quản lý doanh nghiệp|cao đẳng|đại học|trung cấp|công nhân kỹ thuật)\b")
REGION = re.compile(r"\bvùng\s+(iv|iii|ii|i|[1-4])\b")
TENURE = re.compile(
    r"\b(?:thâm niên|đã làm(?: việc)?|làm việc(?: được)?|tôi làm|làm được)\s*(?:là |được )?(\d+)\s*(tháng|năm)\b(?:\s*(\d+) tháng)?"
)
AMOUNT = r"(\d{1,3}(?:[. ]\d{3})+|\d+(?:[.,]\d+)?)\s*(triệu|tr|nghìn|ngàn|k|vnd|vnđ|đồng|đ|₫)(?!\w)"
SALARY = re.compile(
    r"\b(?:mức )?lương(?: tháng)?(?: của tôi| tôi)?\s*(?:là |bằng |: ?|thành )?"
    + AMOUNT
    + r"(?!\s*(?:/|mỗi |một )\s*giờ)"
)
RATE = re.compile(r"(?<![\d.,-])" + AMOUNT + r"\s*(?:đồng\s*)?(?:/|mỗi |một )\s*giờ\b")
HOURS = re.compile(r"(?<![\d.,/-])(\d+(?:[.,]\d+)?)\s*(?:giờ|h)\b")
DAYS = {
    "ngày thường": "ordinary",
    "ngày làm việc bình thường": "ordinary",
    "ngày nghỉ hằng tuần": "weekly_rest",
    "ngày nghỉ hàng tuần": "weekly_rest",
    "ngày nghỉ tuần": "weekly_rest",
    "ngày lễ": "holiday",
}
NIGHTS = {"ca đêm": True, "ban đêm": True, "ban ngày": False}
PRIOR_YES = re.compile(r"^(?:có|đúng|rồi|vâng|ừ|phải)(?:\s+(?:ạ|nhé))?$")
PRIOR_NO = re.compile(
    r"^(?:không|chưa)(?:\s+(?:có|tăng ca|làm thêm(?:\s+giờ)?|ot))?(?:\s+ạ)?$|"
    r"^(?:không\s*,?\s*)?(?:tôi\s+)?không\s+(?:làm thêm(?:\s+giờ)?|tăng ca|ot)\b.*$"
)
PRIOR_UNKNOWN = re.compile(
    r"^(?:tôi\s+)?(?:không rõ|chưa rõ|không biết|chưa biết)(?:\s+.*)?$"
)
FORGET = re.compile(
    r"\b(?:xóa|xoá|bỏ|quên|không nhớ|chưa rõ)\s+(?:giúp tôi |thông tin |mức )?(lương|thâm niên|ngày|loại hợp đồng|nhóm lao động)\b"
)
CLEAR = {
    "lương": "salary_vnd",
    "thâm niên": "tenure_months",
    "ngày": "event_date",
    "loại hợp đồng": "contract_type",
    "nhóm lao động": "worker_group",
}


@dataclass(frozen=True)
class Parsed:
    intent: str
    changes: dict
    ambiguous: frozenset[str]
    correct: bool


class _Span:
    def __init__(self, start, stop):
        self._start = start
        self._stop = stop

    def span(self):
        return (self._start, self._stop)

    def start(self):
        return self._start


def amount(match):
    number, unit = match.groups()
    factor = {"tr": 1000000, "triệu": 1000000, "k": 1000, "nghìn": 1000, "ngàn": 1000}.get(unit, 1)
    if factor == 1:
        if not re.fullmatch(r"\d+|\d{1,3}(?:[. ]\d{3})+", number):
            return None
        number = re.sub(r"[. ]", "", number)
    elif " " in number or re.search(r"[.,]\d{3,}$", number):
        return None
    try:
        total = Decimal(number.replace(",", ".")) * factor
    except ArithmeticError:
        return None
    if not bounded_positive_decimal(total) or total >= 10**MAX_DECIMAL_DIGITS:
        return None
    return int(total) if total > 0 and total == int(total) else None


def parse(text: str, today: date, previous: Facts, *, overtime=False, calculation=None, waiting=()):
    """Remove editable spans from the reusable intent. Keep conditions and document IDs."""
    s = normalize(text)
    changes, errors, spans = {}, set(), []
    correct = bool(CORRECTION.search(s))
    overtime_prior = (
        extract_overtime(
            s, context=bool(overtime or "prior_daytime_overtime" in waiting)
        )
        if ("prior_daytime_overtime" in waiting or overtime)
        else None
    )
    if (
        "prior_daytime_overtime" in waiting
        and not (overtime_prior and overtime_prior.prior_present)
    ):
        answer = s.strip(" .,!?;:")
        if PRIOR_UNKNOWN.match(answer):
            changes["prior_daytime_overtime"] = None
            spans.append((0, len(s), ""))
        elif PRIOR_YES.match(answer) or re.match(r"^(?:có|đúng|rồi|vâng|ừ|phải)\b", answer):
            changes["prior_daytime_overtime"] = True
            spans.append((0, len(s), ""))
        elif PRIOR_NO.match(answer) or re.match(r"^(?:không|chưa|chẳng|chả)\b", answer):
            changes["prior_daytime_overtime"] = False
            spans.append((0, len(s), ""))

    def put(name, value, m, sub=""):
        spans.append((*m.span(), sub))
        if (
            value is None
            or (name in changes and changes[name] != value)
            or re.search(r"\b(?:không phải|chưa phải|không còn|không phải là) $", s[: m.start()])
        ):
            errors.add(name)
        else:
            changes[name] = value

    for m in FORGET.finditer(s):
        changes[CLEAR[m[1]]] = None
        correct = True
        spans.append((*m.span(), ""))

    masked = DOCUMENT.sub(lambda m: " " * len(m[0]), s)
    dates = list(temporal.TOKEN.finditer(masked))
    if dates or temporal.PARTIAL.search(masked):
        timing = temporal.resolve(s, today)
        if timing.event_start and timing.event_end:
            changes.update(event_start=timing.event_start, event_end=timing.event_end)
        elif timing.event_date:
            name = "event_date"
            if (
                "event_end" in waiting or re.search(r"\b(?:ngày kết thúc|ngày cuối|đến ngày)\b", s)
            ) and previous.event_start:
                name = "event_end"
            elif ("event_start" in waiting or "ngày bắt đầu" in s) and previous.event_end:
                name = "event_start"
            changes[name] = timing.event_date
        elif timing.event_start and timing.reason == "incomplete_event_interval":
            changes["event_start"] = timing.event_start
        else:
            errors.add("event_date")
        for m in dates:
            spans.append((*m.span(), ""))
        for m in temporal.PARTIAL.finditer(temporal.TOKEN.sub(lambda m: " " * len(m[0]), masked)):
            spans.append((*m.span(), ""))

    for m in CONTRACT.finditer(s):
        put("contract_type", m[0], m, "hđlđ" if m[0].startswith(("hđlđ", "hợp đồng")) else "")
    for m in GROUP.finditer(s):
        put("worker_group", m[0], m)
    for m in REGION.finditer(s):
        put("work_region", {"i": 1, "ii": 2, "iii": 3, "iv": 4}.get(m[1]) or int(m[1]), m)
    leave_turn = calculation == "annual_leave" or re.search(r"phép năm|nghỉ (?:hằng|hàng) năm", s)
    for m in TENURE.finditer(s):
        if leave_turn:
            # Credited months and completed years are different leave slots.
            continue
        months = int(m[1]) * (12 if m[2] == "năm" else 1) + int(m[3] or 0)
        put("tenure_months", months if not m[3] or (m[2] == "năm" and int(m[3]) < 12) else None, m)
    for m in SALARY.finditer(s):
        if not RATE.match(s, m.start(1)) and not s[: m.start()].endswith(("nợ ", "trừ ", "thiếu ")):
            put("salary_vnd", amount(m), m, "lương")
    if re.search(r"\d\s*(?:usd|eur|\$)", s) and ("lương" in s or previous.salary_vnd):
        errors.add("salary_vnd")
        for m in re.finditer(r"\d[\d., ]*\s*(?:usd|eur|\$)", s):
            spans.append((*m.span(), ""))
    alternatives = re.search(r"\blương\s+\d+\s+(?:hay|hoặc)\s+" + AMOUNT, s)
    if alternatives:
        spans.append((*alternatives.span(), "lương"))
        errors.add("salary_vnd")
    if "salary_vnd" in waiting or (previous.salary_vnd and correct):
        m = re.fullmatch(AMOUNT, CORRECTION.sub("", s).strip(" ,."))
        if m:
            put("salary_vnd", amount(m), re.search(AMOUNT, s))
    if "tenure_months" in waiting:
        m = re.fullmatch(r"(\d+) (tháng|năm)", s)
        if m:
            put("tenure_months", int(m[1]) * (12 if m[2] == "năm" else 1), m)
    if overtime or re.search(r"\b(?:ot|tăng ca|làm thêm)\b", s):
        extraction = overtime_prior or extract_overtime(s, context=bool(overtime))
        for start, stop in extraction.prior_spans:
            spans.append((start, stop, ""))
        if extraction.prior_present:
            if extraction.prior_value is None:
                errors.add("prior_daytime_overtime")
            else:
                changes["prior_daytime_overtime"] = extraction.prior_value
        for obs in extraction.observations:
            put(obs.name, obs.value, _Span(obs.start, obs.stop), "")
        errors.update(extraction.ambiguous)
    if leave_turn:
        extraction = extract_annual_leave(s)
        for obs in extraction.observations:
            put(obs.name, obs.value, _Span(obs.start, obs.stop), "")
        errors.update(extraction.ambiguous)
    if calculation == "severance" or "trợ cấp thôi việc" in s:
        extraction = extract_severance(s)
        for obs in extraction.observations:
            put(obs.name, obs.value, _Span(obs.start, obs.stop), "")
        errors.update(extraction.ambiguous)
    if "termination_ground" in waiting:
        m = re.fullmatch(r"(?:vì|do|lý do là) (.+)", s)
        if m:
            put("termination_ground", m[1], m)
    # Larger spans such as a dismissal reason can contain another editable slot.
    fragments = []
    pos = 0
    for start, stop, sub in sorted(spans, key=lambda span: (span[0], -span[1])):
        if start >= pos:
            fragments.extend((s[pos:start], sub))
        pos = max(pos, stop)
    fragments.append(s[pos:])
    intent = " ".join("".join(fragments).split()).strip(" ,.")
    return Parsed(intent, changes, frozenset(errors), correct)
