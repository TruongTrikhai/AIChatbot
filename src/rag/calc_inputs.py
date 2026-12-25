"""Read the inputs of a calculation whose kind is already known.

The shared extractor only accepts a few fixed phrasings, because it also has to decide
whether a turn is a calculation at all. Here the kind is given, so more phrasings are safe.
Every number in the question must be claimed by exactly one input. A number that is left
over, repeated with another value, or hedged makes the reading fail, and the caller asks back.
"""

from dataclasses import dataclass
from decimal import Decimal
import re

from src.rag.fact_extraction import CORRECTION, parse_bounded_decimal
from src.rag.query_rewriter import normalize
from src.rag.query_router import Facts

KINDS = ("overtime", "annual_leave", "severance")
LABELS = {
    "hourly_wage": "tiền lương một giờ",
    "hours": "số giờ làm thêm",
    "day_type": "làm thêm vào ngày thường, ngày nghỉ hằng tuần hay ngày lễ",
    "night": "làm thêm ban ngày hay ban đêm (từ 22 giờ đến 6 giờ sáng)",
    "prior_daytime_overtime": "trước đó trong ngày bạn có làm thêm ban ngày không",
    "credited_months": "số tháng làm việc được tính trong năm nay",
    "category": "điều kiện công việc bình thường, hay nặng nhọc, độc hại",
    "seniority": "số năm làm việc tại công ty này",
    "eligible": "lý do chấm dứt hợp đồng và việc nghỉ có đúng luật không",
    "net_months": "thời gian làm việc chưa đóng bảo hiểm thất nghiệp và chưa được trả trợ cấp",
    "average_salary_6_months": "tiền lương bình quân 6 tháng cuối theo hợp đồng",
}

WORDS = dict(một=1, hai=2, ba=3, bốn=4, năm=5, sáu=6, bảy=7, tám=8, chín=9, mười=10)
WORD = "|".join(WORDS)
NUMBER = rf"(?:\d+(?:[.,]\d+)?|\b(?:{WORD}))"
MONEY = re.compile(
    r"(?<![\d.,])(?:(?P<big>\d+(?:,\d{1,2})?|\d+\.\d{1,2})\s*(?P<unit>triệu|tr|nghìn|ngàn|k)(?:\s*đồng)?"
    r"|(?P<full>\d{1,3}(?:[. ]\d{3})+|\d{4,})\s*(?:đồng|đ|vnđ|vnd|₫)?)(?![\w,.]*\d)(?!\w)"
)
UNIT = dict(triệu=1_000_000, tr=1_000_000, nghìn=1000, ngàn=1000, k=1000)
PER_HOUR = r"\s*(?:/|một|mỗi|1|trên)\s*(?:một\s*)?(?:giờ|tiếng|h)\b"
HOUR_LABEL = re.compile(
    r"(?:lương|đơn giá|tiền công|mức)\s+(?:theo\s+|tính theo\s+|một\s+|mỗi\s+|1\s+)?giờ\b[^,;.\d]{0,30}$|"
    r"\b(?:giờ công|(?:mỗi|một) (?:giờ|tiếng))\b[^,;.\d]{0,30}$"
)
HOURS = re.compile(rf"(?<![\d.,])({NUMBER})\s*(?:giờ|tiếng|h)\b(\s+rưỡi\b)?")
CLOCK_BEFORE = re.compile(r"\b(?:lúc|từ|đến|tới|sau|trước)(?:\s+hết)?\s*$")
CLOCK_AFTER = re.compile(r"\s*(?:sáng|trưa|chiều|tối|đêm|khuya|kém|hơn)\b")
SPAN = re.compile(
    rf"(?<![\d.,])(?:({NUMBER})\s*năm\b(?!\s+(?:nay|ngoái|trước|sau|tới)\b(?! khi))"
    rf"(?:(\s+rưỡi)\b|\s*(?:và\s*)?({NUMBER})\s*tháng\b)?|({NUMBER})\s*tháng\b)"
)
DATES = re.compile(
    r"\b\d{4}-\d{1,2}-\d{1,2}\b|\b\d{1,2}[/.-]\d{1,2}[/.-]\d{4}\b|"
    r"\bngày \d{1,2} tháng \d{1,2}(?: năm \d{4})?\b|\b(?:ngày|hôm|lễ|dịp) \d{1,2}/\d{1,2}\b(?!/)|"
    r"\b(?:mùng|mồng) (?:\d{1,2}|" + WORD + r")\b|\bnăm (?:19|20)\d\d\b|"
    r"\bthứ (?:hai|ba|tư|năm|sáu|bảy)\b"
)
WEEKDAY = re.compile(r"\bthứ (?:hai|ba|tư|năm|sáu|bảy)\b|\bchủ nhật\b")
HEDGE = re.compile(
    rf"\b(?:khoảng|gần|hơn|tầm|cỡ|chừng|ngót|trên dưới|xấp xỉ|dưới|trên)\s+(?:gần\s+)?{NUMBER}|"
    r"\bgì đó\b|\bhình như\b|\bkhông chắc\b|\bchưa chắc\b|\bkhông rõ\b|\bchưa rõ\b|\bcó lẽ\b|"
    r"\bchắc là\b|\bkhông nhớ\b|\bkhông biết (?:rõ|chính xác)\b|\bước chừng\b|\bmột phần\b|"
    rf"\b(?:{WORD})\s+(?:{WORD})\s+(?:giờ|tiếng|tháng|năm)\b|{NUMBER}\s*(?:hay|hoặc|-|đến|tới)\s*{NUMBER}"
)
REPEATED = re.compile(
    r"\b(?:mỗi|hằng|hàng|từng) (?:ngày|tối|đêm|tuần|tháng|buổi|hôm)\b(?<!hằng tuần)(?<!hàng tuần)|"
    r"\b(?:mấy|vài|nhiều|các|những|cả) (?:ngày|buổi|hôm|tối|đêm|tuần|tháng|lần)\b|"
    rf"\b(?:\d+|{'|'.join(w for w in WORDS if w != 'một')})\s*(?:ngày|buổi|hôm|đêm|tối|tuần|lần|người|ca)\b"
)
OVERTIME = r"(?:làm thêm|tăng ca|ot)\b"
NO_OVERTIME = re.compile(rf"\b(?:không|chưa|chẳng|chả)\b(?:\s+\w+){{0,3}}?\s+{OVERTIME}")
DAY_TYPES = {
    "ordinary": re.compile(r"\bngày (?:làm việc )?(?:bình )?thường\b"),
    "weekly_rest": re.compile(r"\bnghỉ (?:(?:hằng|hàng) )?tuần\b"),
    "holiday": re.compile(r"\blễ\b(?! tân)|\btết\b|\bquốc khánh\b|\bgiỗ tổ\b"),
}
NEAR_HOLIDAY = re.compile(r"\b(?:trước|sau|gần|cận|giáp|không phải|chẳng phải)\s+(?:là\s+)?(?:ngày\s+|dịp\s+)?"
                          r"(?:lễ|tết|nghỉ|thường|làm việc)\b")
NIGHT = re.compile(r"\bđêm\b")
EVENING = re.compile(r"\btối\b(?! (?:đa|thiểu))")
DAYTIME = re.compile(r"\bban ngày\b|\bsáng\b|\bchiều\b|\bgiờ hành chính\b|\bca ngày\b")

SPECIAL = re.compile(r"\bđặc biệt nặng nhọc\b|\bnặng nhọc[^.;?!]{0,30}đặc biệt\b")
HAZARD = re.compile(r"\bnặng nhọc\b|\bđộc hại\b")
NORMAL = re.compile(r"\bbình thường\b|\bvăn phòng\b")
PROTECTED = re.compile(r"\bkhuyết tật\b|\bchưa thành niên\b")
NOT = re.compile(r"\b(?:không|chưa|chẳng|chả)\b(?:\s+(?:phải|thuộc|là|có|làm|việc|loại|diện|nhóm|hề|đến mức))*\s*$")
WHOLE_YEAR = re.compile(
    r"\b(?:đủ|trọn|cả|tròn)(?: cả| trọn)? (?:một )?năm\b(?!\s+(?:năm|tháng|ngoái|trước))"
)
THIS_YEAR = re.compile(r"\bnăm nay\b|\btrong năm\b|\bmới (?:vào|làm)\b")
NEWCOMER = re.compile(r"\bchưa có thâm niên\b|\bmới (?:vào|làm)\b|\bchưa từng làm\b|\bkhông có thâm niên\b")
ELSEWHERE = re.compile(r"\bkinh nghiệm\b|\b(?:công ty|nơi|chỗ) (?:cũ|khác|trước)\b|\bnghỉ không lương\b|"
                       r"\bcòn (?:lại|được|bao nhiêu|mấy)\b")

LAWFUL = re.compile(
    r"\bđủ điều kiện\b|\bhết hạn\b|\bhết thời hạn\b|\bthỏa thuận chấm dứt\b|\bđúng (?:luật|pháp luật)\b|"
    r"\bbáo trước (?:đầy đủ|đủ|đúng)\b"
)
UNLAWFUL = re.compile(
    r"\bsa thải\b|\btự ý\b|\bbỏ việc\b|\bnghỉ ngang\b|\bhưu\b|\bmất việc\b|\bcơ cấu\b|\bcắt giảm\b|"
    r"\btrái (?:luật|pháp luật)\b|\bthử việc\b|\b(?:không|chưa|chẳng) (?:hề )?(?:báo trước|đủ|đúng|hết)\b"
)
COUNTED = re.compile(
    r"\btính (?:hưởng )?trợ cấp\b|"
    r"\b(?:chưa|không)(?: hề| được)? (?:đóng|tham gia)\b[^,;.]{0,12}(?:bảo hiểm thất nghiệp|bhtn)"
)
AVERAGE = re.compile(r"\bbình quân\b(?:\s+(?:tiền\s+)?lương)?(?:[^\d,;.?!]|(?<=\d)[.,](?=\d)|\b0?6(?= tháng)){0,60}$")


@dataclass(frozen=True)
class Reading:
    facts: Facts
    missing: tuple[str, ...] = ()
    doubt: str | None = None  # why a stated value could not be trusted

    @property
    def ready(self):
        return not self.missing and self.doubt is None


class _Doubt(Exception):
    pass


def _number(raw):
    if raw in WORDS:
        return Decimal(WORDS[raw])
    value = parse_bounded_decimal(raw.replace(",", "."))
    if value is None or re.fullmatch(r"\d+\.\d{3}", raw):
        raise _Doubt("number")
    return value


def _money(match):
    if match["full"]:
        value = parse_bounded_decimal(re.sub(r"[. ]", "", match["full"]))
    else:
        value = parse_bounded_decimal(match["big"].replace(",", "."))
        value = value and value * UNIT[match["unit"]]
    if value is None:
        raise _Doubt("money")
    return value


def _one(values, name):
    if len(set(values)) > 1:
        raise _Doubt(name)
    return values[0] if values else None


class _Text:
    """The question with claimed parts blanked out, so that leftovers can be detected."""

    def __init__(self, question):
        self.full = self.rest = normalize(question)

    def drop(self, start, stop):
        self.rest = self.rest[:start] + "_" * (stop - start) + self.rest[stop:]

    def drop_all(self, pattern):
        for match in list(pattern.finditer(self.rest)):
            self.drop(*match.span())

    def clauses(self):
        """Spans between punctuation, ignoring separators inside a number."""
        start = 0
        for match in re.finditer(r"(?<!\d)[,.;:?!]|[,.;:?!](?!\d)", self.full):
            yield start, match.start()
            start = match.end()
        yield start, len(self.full)

    def finish(self):
        if re.search(r"\d", self.rest):
            raise _Doubt("unread number")


def _overtime(text):
    wages, hours = [], []
    for match in MONEY.finditer(text.rest):
        per = re.match(PER_HOUR, text.rest[match.end() :])
        before = text.rest[: match.start()]
        if per or HOUR_LABEL.search(before):
            if re.search(r"\bkhông(?: phải)?(?: là)?\s*$", before):
                raise _Doubt("hourly_wage")
            wages.append(_money(match))
            text.drop(match.start(), match.end() + (per.end() if per else 0))
    if REPEATED.search(text.rest):
        raise _Doubt("several shifts")
    if len(set(WEEKDAY.findall(text.full))) > 1:
        raise _Doubt("several shifts")

    # A clause about earlier overtime on the same day answers one input only.
    prior = None
    spans = []
    for start, stop in text.clauses():
        cut = text.full.find("trước đó", start, stop)
        for low, high in ((start, cut), (cut, stop)) if cut > start else ((start, stop),):
            part = text.full[low:high]
            if not re.search(OVERTIME, part) or NIGHT.search(part) or HOURS.search(text.rest[low:high]):
                continue
            denied = NO_OVERTIME.search(part)
            stated = re.search(rf"\b(?:đã|có)\b(?:\s+\w+){{0,2}}?\s+{OVERTIME}", part)
            earlier = "trước đó" in part or DAYTIME.search(part)
            if not earlier or not (denied or stated):
                continue
            # "có làm thêm ban ngày không" is a question, not a statement.
            if re.search(rf"{OVERTIME}.*\b(?:không|chưa)\b|\bhôm (?:qua|kia|trước)\b", part):
                raise _Doubt("prior_daytime_overtime")
            if prior is not None and prior != (not denied):
                raise _Doubt("prior_daytime_overtime")
            prior = not denied
            spans.append((low, high))
    current = text.full
    for low, high in spans:
        current = current[:low] + " " * (high - low) + current[high:]
    if NO_OVERTIME.search(current):
        raise _Doubt("no overtime")

    for match in HOURS.finditer(text.rest):
        # "một giờ" on its own is a rate word unless it is the length of the work.
        if re.search(r"(?:lương|đơn giá|công|trả)\s*$", text.rest[: match.start()]):
            text.drop(*match.span())
            continue
        before = text.rest[: match.start()]
        if "tiếng" not in match[0] and (
            CLOCK_BEFORE.search(before) or CLOCK_AFTER.match(text.rest[match.end() :])
        ):
            raise _Doubt("clock time")
        # Two lengths are two shifts, unless the second only refers back to the first.
        if hours and not re.search(r"\b(?:của|cho)\s*$", before):
            raise _Doubt("several shifts")
        hours.append(_number(match[1]) + (Decimal("0.5") if match[2] else 0))
        text.drop(*match.span())
    if NEAR_HOLIDAY.search(text.full):
        raise _Doubt("day_type")
    kinds = [k for k, p in DAY_TYPES.items() if p.search(text.full)]
    night, day = NIGHT.search(current), DAYTIME.search(current)
    if (night or EVENING.search(current)) and day:
        raise _Doubt("night")
    facts = dict(
        hourly_wage=_one(wages, "hourly_wage"),
        hours=_one(hours, "hours"),
        day_type=_one(kinds, "day_type"),
        night=True if night else False if day else None,
        prior_daytime_overtime=prior,
    )
    need = ["hourly_wage", "hours", "day_type", "night"]
    if facts["night"] and facts["day_type"] == "ordinary":
        need.append("prior_daytime_overtime")
    return facts, [n for n in need if facts[n] is None]


def _months(match):
    """Length of a stated period in months; half a year is six months."""
    if match[4]:
        value = _number(match[4])
    else:
        value = _number(match[1]) * 12
        value += 6 if match[2] else _number(match[3]) if match[3] else 0
    if value != int(value):
        raise _Doubt("period")
    return int(value)


def _annual_leave(text):
    if ELSEWHERE.search(text.full):
        raise _Doubt("leave context")
    text.drop_all(re.compile(r"\bchưa (?:đủ|đến|tới) (?:5|năm) năm\b"))
    newcomer = bool(NEWCOMER.search(text.full)) or "chưa" in text.full and text.rest != text.full
    months = []
    for match in WHOLE_YEAR.finditer(text.rest):
        if NOT.search(text.rest[: match.start()]):
            raise _Doubt("credited_months")
        months.append(12)
        text.drop(*match.span())
    years = []
    for match in SPAN.finditer(text.rest):
        if match[1] and (match[2] or match[3]):
            raise _Doubt("seniority")
        if NOT.search(text.rest[: match.start()]):
            raise _Doubt("period")
        (years if match[1] else months).append(_months(match))
        text.drop(*match.span())
    if months and not (12 in months or THIS_YEAR.search(text.full)):
        months = []
    if any(not 1 <= m <= 12 for m in months):
        raise _Doubt("credited_months")
    if newcomer and any(years):
        raise _Doubt("seniority")

    found = {}
    for name, pattern in (
        ("especially_hazardous", SPECIAL),
        ("hazardous", HAZARD),
        ("normal", NORMAL),
        ("minor_or_disabled", PROTECTED),
    ):
        marks = [not NOT.search(text.full[: m.start()]) for m in pattern.finditer(text.full)]
        if marks:
            found[name] = marks[0]
    if "especially_hazardous" in found:
        found.pop("hazardous", None)
    if found.get("normal") is False or found.get("minor_or_disabled") is False:
        raise _Doubt("category")
    kinds = [k for k, stated in found.items() if stated]
    if "minor_or_disabled" in kinds and "normal" in kinds:
        kinds.remove("normal")
    if not kinds and "hazardous" in found:
        kinds = ["normal"]
    facts = dict(
        credited_months=_one(months, "credited_months"),
        category=_one(kinds, "category"),
        completed_years=0 if newcomer else None,
    )
    if years:
        facts["completed_years"] = _one(years, "seniority") // 12
    missing = [n for n in ("credited_months", "category") if facts[n] is None]
    return facts, missing + ["seniority"] * (facts["completed_years"] is None)


def _severance(text):
    wages, periods = [], []
    for match in MONEY.finditer(text.rest):
        if AVERAGE.search(text.rest[: match.start()]):
            wages.append(_money(match))
            text.drop(*match.span())
    # The six months belong to the average wage, not to the length of service.
    text.drop_all(re.compile(r"(?<=bình quân)[^\d,;.?!_]{0,25}?(?:0?6|\bsáu) tháng\b"))
    for start, stop in text.clauses():
        if COUNTED.search(text.full[start:stop]):
            for match in SPAN.finditer(text.rest, start, stop):
                periods.append(_months(match))
                text.drop(*match.span())
    if SPAN.search(text.rest):
        # Service time without its insurance history is not the counted time.
        if not periods:
            text.drop_all(SPAN)
        else:
            raise _Doubt("net_months")
    if UNLAWFUL.search(re.sub(COUNTED, " ", text.full)):
        raise _Doubt("eligible")
    lawful = LAWFUL.search(text.full)
    net = _one(periods, "net_months")
    if net is not None and net < 12 and "đủ điều kiện" not in text.full:
        lawful = None
    facts = dict(
        eligible=True if lawful else None,
        net_months=net,
        average_salary_6_months=_one(wages, "average_salary_6_months"),
    )
    return facts, [n for n, v in facts.items() if v is None]


def read(question, kind):
    """Inputs for one calculation, or the reasons it cannot run yet."""
    if kind not in KINDS:
        raise ValueError("Unknown calculation")
    text = _Text(question)
    try:
        if HEDGE.search(DATES.sub("_", text.full)) or CORRECTION.search(text.full):
            raise _Doubt("hedged value")
        text.drop_all(DATES)
        reader = dict(overtime=_overtime, annual_leave=_annual_leave, severance=_severance)[kind]
        facts, missing = reader(text)
        if not missing:
            text.finish()
        return Reading(Facts(**facts), tuple(missing))
    except _Doubt as problem:
        return Reading(Facts(), (), str(problem))


def ask(reading, kind):
    """Words shown to the user when the calculation cannot run."""
    need = reading.missing
    if not need:
        need = dict(
            overtime=("hourly_wage", "hours", "day_type", "night"),
            annual_leave=("credited_months", "category", "seniority"),
            severance=("eligible", "net_months", "average_salary_6_months"),
        )[kind]
        return "Tôi chưa chắc đã hiểu đúng số liệu. Bạn nêu lại rõ giúp: " + "; ".join(
            LABELS[n] for n in need
        ) + "."
    return "Để tính được, tôi cần biết thêm: " + "; ".join(LABELS[n] for n in need) + "."
