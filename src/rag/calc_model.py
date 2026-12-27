"""Read the inputs of a calculation with the local model when the fixed phrasings do not match.

The model copies the user's words for each input and names simple choices. Code turns the words
into numbers, so the model cannot supply a figure of its own. Whatever is missing, unclear or not
found in the question leaves the input open, and the caller asks back.
"""

import json
import re

from src.rag import calc_inputs as rules
from src.rag.query_router import Facts

TOKENS = 220
FIELDS = dict(
    overtime=dict(
        luong_mot_gio=None, so_gio_lam_them=None,
        loai_ngay=("ngay_thuong", "nghi_hang_tuan", "ngay_le", "khong_noi"),
        lam_them_luc=("ban_ngay", "ban_dem", "khong_noi"),
        truoc_do_da_tang_ca_ban_ngay=("co", "khong", "khong_noi"),
    ),
    annual_leave=dict(
        thang_lam_trong_nam=None, cong_viec=("binh_thuong", "nang_nhoc_doc_hai", "dac_biet_nang_nhoc", "khong_noi"),
        tham_nien=None,
    ),
    severance=dict(
        du_dieu_kien=("co", "khong", "khong_noi"), tong_thoi_gian_lam=None, thoi_gian_dong_bhtn=None,
        thoi_gian_duoc_tinh=None, luong_binh_quan=None,
    ),
)
COMMON = """Bạn chép số liệu từ câu hỏi để máy tính tính. Không tự tính, không đoán, không thêm số.
Mục nào cần chép thì chép NGUYÊN VĂN vài chữ trong câu hỏi có con số đó. Câu hỏi không nói thì để "". Mục chọn thì chọn khong_noi nếu câu hỏi không nói.
"""
GUIDE = dict(
    overtime="""luong_mot_gio: tiền lương một giờ (không phải lương tháng). so_gio_lam_them: số giờ của buổi làm thêm được hỏi.
loai_ngay: ngày làm thêm là ngày làm việc bình thường, ngày nghỉ hằng tuần, hay ngày lễ, Tết.
lam_them_luc: buổi làm thêm là ban ngày hay ban đêm. "Lương giờ ban ngày" chỉ nói về lương, không nói lúc làm thêm. "Buổi tối" chưa rõ thì chọn khong_noi.
truoc_do_da_tang_ca_ban_ngay: trong cùng ngày, trước buổi đêm, có làm thêm ban ngày không.""",
    annual_leave="""thang_lam_trong_nam: số tháng làm việc trong năm được hỏi, gồm cả thử việc; hoặc chữ như "làm đủ cả năm". Không chép thâm niên vào đây.
cong_viec: điều kiện bình thường (văn phòng cũng là bình thường; mức 12 ngày một năm là bình thường), nặng nhọc hoặc độc hại, hay đặc biệt nặng nhọc, độc hại. "Không thuộc nhóm đặc biệt" thì không chọn đặc biệt.
tham_nien: số năm đã làm cho công ty này, hoặc chữ như "mới vào công ty", "chưa có thâm niên".""",
    severance="""du_dieu_kien: co nếu người hỏi nói được hưởng, đủ điều kiện, thỏa thuận nghỉ, hết hạn hợp đồng hoặc nghỉ đúng luật. khong nếu bị sa thải, tự ý bỏ việc, nghỉ không báo trước, hoặc đã đủ điều kiện hưởng lương hưu.
tong_thoi_gian_lam: tổng thời gian làm việc. thoi_gian_dong_bhtn: thời gian đã đóng bảo hiểm thất nghiệp.
thoi_gian_duoc_tinh: thời gian được tính trợ cấp hoặc chưa đóng bảo hiểm thất nghiệp, chỉ khi câu hỏi nói sẵn.
luong_binh_quan: lương bình quân 6 tháng cuối, không phải lương hiện tại.""",
)
SHOTS = dict(
    overtime=(
        ("Mỗi giờ tôi được 33.000 đồng. Chủ nhật là ngày nghỉ tuần mà tôi vẫn làm thêm 6 tiếng từ sáng, vậy được bao nhiêu?",
         ("33.000 đồng", "6 tiếng", "nghi_hang_tuan", "ban_ngay", "khong_noi")),
        ("Lương giờ ban ngày của em 41k, hôm thường em tăng ca 2 tiếng, tính giúp em.",
         ("41k", "2 tiếng", "ngay_thuong", "khong_noi", "khong_noi")),
        ("Lương tháng 11 triệu, tăng ca đêm giao thừa thì được bao nhiêu?", ("", "", "ngay_le", "ban_dem", "khong_noi")),
    ),
    annual_leave=(
        ("Em mới vào xưởng, năm nay làm được 3 tháng thử việc và chính thức, việc nhẹ bình thường, được mấy ngày phép?",
         ("3 tháng", "binh_thuong", "mới vào xưởng")),
        ("Tôi làm nghề độc hại đã 13 năm ở đây, phép năm được bao nhiêu ngày?", ("", "nang_nhoc_doc_hai", "13 năm")),
    ),
    severance=(
        ("Hai bên thỏa thuận cho tôi nghỉ. Tôi làm 5 năm 2 tháng, đóng BHTN 3 năm, bình quân 6 tháng cuối 9 triệu. Trợ cấp bao nhiêu?",
         ("co", "5 năm 2 tháng", "3 năm", "", "9 triệu")),
        ("Tôi làm 7 năm rồi nghỉ, lương hiện tại 8 triệu, trợ cấp thôi việc bao nhiêu?", ("khong_noi", "7 năm", "", "", "")),
    ),
)


def grammar(kind):
    parts, extra = [], []
    for name, choices in FIELDS[kind].items():
        value = "words" if choices is None else "(" + " | ".join(f'"\\"{c}\\""' for c in choices) + ")"
        parts.append(f'"\\"{name}\\":" {value}')
    extra.append(r'words ::= "\"" [^"\\\n]{0,60} "\""')
    return 'root ::= "{" ' + ' "," '.join(parts) + ' "}"\n' + "\n".join(extra) + "\n"


def render(question, kind):
    messages = [dict(role="system", content=COMMON + GUIDE[kind])]
    for asked, values in SHOTS[kind]:
        reply = json.dumps(dict(zip(FIELDS[kind], values, strict=True)), ensure_ascii=False, separators=(",", ":"))
        messages += [dict(role="user", content=asked), dict(role="assistant", content=reply)]
    return messages + [dict(role="user", content=question)]


def _figures(words):
    """The amounts, lengths of service and hours written in `words`."""
    return {("money", rules._money(m)) for m in rules.MONEY.finditer(words)} | {
        ("months", rules._months(m)) for m in rules.SPAN.finditer(words)
    } | {("hours", rules._length(m)) for m in rules.HOURS.finditer(words)}


def _values(reply, asked, kind):
    """Field values. Words are dropped when neither they nor their figure are in the question."""
    found, result = json.loads(reply), {}
    for name, choices in FIELDS[kind].items():
        value = found[name].strip() if isinstance(found.get(name), str) else ""
        if choices is None:
            value = rules._prepare(value).strip(" ,.;?!")
            figures = _figures(value)
            stated = value in asked or len(figures) == 1 and figures <= _figures(asked)
            result[name] = value if value and stated else None
        else:
            result[name] = value if value in choices and value != "khong_noi" else None
    return result


def _amount(words):
    found = [rules._money(m) for m in rules.MONEY.finditer(words or "")]
    return found[0] if len(found) == 1 else None


def _hours(words):
    found = list(rules.HOURS.finditer(words or ""))
    return rules._length(found[0]) if len(found) == 1 else None


def _span(words):
    # "Chưa tròn một năm" is not a length of twelve months.
    found = list(rules.SPAN.finditer(rules.FIRST_YEAR_HERE.sub(" ", words or "")))
    return rules._months(found[0]) if len(found) == 1 else None


def _backed(value, cues, text):
    """The choice, when the question has words for it."""
    return value if value and re.search(cues[value], text) else None


# The name of a weekday, Sunday included, does not say whether it is the user's rest day.
DAY_CUES = dict(
    ngay_thuong=r"\b(?:ngày|hôm|bữa|buổi) (?:làm việc |đi làm |làm )?(?:bình )?thường\b|\bngày làm việc\b|\btrong tuần\b",
    nghi_hang_tuan=r"\bnghỉ (?:(?:hằng|hàng) )?tuần\b|\bngày nghỉ\b(?! (?:lễ|tết|phép))",
    ngay_le=r"\blễ\b(?! tân)|\btết\b|\bquốc khánh\b|\bgiỗ tổ\b|\bgiao thừa\b|\b(?:mùng|mồng)\b|\b0?2/0?9\b|\b30/0?4\b|\b0?1/0?5\b",
)
TIME_CUES = dict(ban_dem=r"\bđêm\b|\bkhuya\b", ban_ngay=rules.DAYTIME.pattern + r"|\btrưa\b")
WORK_CUES = dict(
    binh_thuong=r"\bbình thường\b|\bvăn phòng\b|\bviệc nhẹ\b|\b12 ngày\b|\b(?:không|chẳng|hông|ko)\b[^,.;?!]{0,20}\b(?:nặng nhọc|độc hại|nguy hiểm)\b",
    nang_nhoc_doc_hai=r"\bnặng nhọc\b|\bđộc hại\b|\bnguy hiểm\b|\b14 ngày\b",
    dac_biet_nang_nhoc=r"\bđặc biệt\b|\b16 ngày\b",
)
ENTITLED = re.compile(
    rules.LAWFUL.pattern + r"|\b(?:được|đc) (?:hưởng|nhận|trả|chi)\b|\bthỏa thuận\b|\bthuận tình\b|\bhết hợp đồng\b|"
    r"\bmãn hạn\b|\bbáo trước\b|\b(?:chốt|xác nhận)\b"
)
RECENT = re.compile(r"\bbình quân\b|\b(?:0?6|sáu) tháng (?:cuối|gần nhất|liền kề|chót)\b")


AGAIN = re.compile(rf"(?<![\d.,]){rules.NUMBER}\s*(?:giờ|tiếng)(?: làm thêm| tăng ca)? (?:này|đó|ấy|trên)\b")
NOT_HOURLY = re.compile(
    r"\bsản phẩm\b|\bkhoán\b|\blương (?:cơ bản |hợp đồng |theo |một |mỗi )*(?:tháng|ngày)\b(?! (?:thường|làm|lễ|tết|nghỉ))|"
    r"\d\s*(?:đồng|đ|triệu|tr|nghìn|ngàn|k)?\s*(?:/|một|mỗi)\s*(?:cái|chiếc|tháng|ngày|ca|buổi|tuần)\b"
)


def _overtime(v, text):
    shift = rules.WAGE_WORDS.sub(" ", text)
    wage, hours = _amount(v["luong_mot_gio"]), _hours(v["so_gio_lam_them"])
    amounts = list(rules.MONEY.finditer(rules.DATES.sub(" ", text)))
    # "Cho 3 giờ này" repeats the length. A bare second length can be another shift.
    lengths = list(rules.HOURS.finditer(re.sub(rules.PER_HOUR, " ", text)))
    again = list(rules.HOURS.finditer(AGAIN.sub(" ", re.sub(rules.PER_HOUR, " ", text))))
    if len(amounts) > 1 or len(again) > 1 or len({rules._length(m) for m in lengths}) > 1:
        raise ValueError("A figure is left over")
    if wage and (not rules.HOURLY[0] <= wage <= rules.HOURLY[1] or NOT_HOURLY.search(text) or not re.search(r"\b(?:giờ|tiếng|h)\b", rules.HOURS.sub(" ", text))
                 and not re.search(rules.PER_HOUR, text)):
        wage = None  # a monthly wage or a price per piece
    if hours and hours > rules.LONGEST:
        hours = None
    day = _backed(v["loai_ngay"], DAY_CUES, shift)
    prior = dict(co=True, khong=False).get(v["truoc_do_da_tang_ca_ban_ngay"])
    time = _backed(v["lam_them_luc"], TIME_CUES, shift)
    if prior is None and rules.NIGHT.search(shift) and rules.DAYTIME.search(shift):
        time = None  # one shift across day and night, or two shifts
    return dict(
        hourly_wage=wage, hours=hours,
        day_type=dict(ngay_thuong="ordinary", nghi_hang_tuan="weekly_rest", ngay_le="holiday").get(day),
        night=dict(ban_ngay=False, ban_dem=True).get(time),
        prior_daytime_overtime=prior if rules.DAYTIME.search(shift) or "trước" in shift else None,
    )


NEW = re.compile(rules.NEWCOMER.pattern + "|" + rules.FIRST_YEAR_HERE.pattern + r"|\b(?:chưa|không) có (?:ngày )?phép thâm niên\b|\bmới (?:vô|nhận việc|đi làm|được nhận)\b")


STARTED = re.compile(r"\btừ (?:ngày |đầu |giữa |cuối )?(?:tháng )?\d")


def _annual_leave(v, text):
    months, years = v["thang_lam_trong_nam"] or "", v["tham_nien"] or ""
    rest = rules.PROBATION.sub(" ", rules.FIRST_YEAR_HERE.sub(" ", text))
    if rules.TOTAL_MONTHS.search(rest):
        rest = rules.SIDE_PROBATION.sub(" ", rest)
    worked = _span(months)
    if worked is None and rules.WHOLE_YEAR.search(rest) and not STARTED.search(rest):
        worked = 12
    long = _span(years)
    spans = [rules._months(m) for m in rules.SPAN.finditer(rest)]
    for used in (worked, long):
        if used in spans:
            spans.remove(used)
    if spans:
        raise ValueError("A period is left over")
    work = v["cong_viec"]
    if work == "nang_nhoc_doc_hai" and rules.SPECIAL.search(text) and not re.search(r"\bkhông\b[^,.;?!]{0,20}đặc biệt", text):
        work = "dac_biet_nang_nhoc"
    return dict(
        credited_months=worked if worked and worked <= 12 else None,
        category=dict(
            binh_thuong="normal", nang_nhoc_doc_hai="hazardous", dac_biet_nang_nhoc="especially_hazardous",
        ).get(_backed(work, WORK_CUES, text)),
        completed_years=long // 12 if long is not None else 0 if NEW.search(text) else None,
    )


def _severance(v, text):
    total, insured, net = (_span(v[k]) for k in ("tong_thoi_gian_lam", "thoi_gian_dong_bhtn", "thoi_gian_duoc_tinh"))
    spans = [rules._months(m) for m in rules.SPAN.finditer(re.sub(r"\b(?:0?6|sáu) tháng (?=\D)", " ", text))]
    for used in {total, insured, net}:
        if used in spans:
            spans.remove(used)
    if spans:
        raise ValueError("A period is left over")
    if total and insured:
        rest = total - insured
        net = rest if rest > 0 and net in (None, rest) else None
    elif total and net != total:
        net = net if net and net < total else None
    ending = rules._ending(text)
    entitled = ENTITLED.search(ending) and not rules.UNLAWFUL.search(ending)
    return dict(
        eligible=True if v["du_dieu_kien"] == "co" and entitled else None, net_months=net,
        average_salary_6_months=_amount(v["luong_binh_quan"]) if RECENT.search(text) else None,
    )


def _left_over(text, kind):
    """Whether the question still holds a number that is neither an input nor a date."""
    rest = rules.PROBATION.sub(" ", rules.FIRST_YEAR_HERE.sub(" ", rules.DATES.sub(" ", text)))
    rest = re.sub(r"\b\d{1,2}/\d{1,2}\b|\b\d{2} tuổi\b", " ", rest)
    if kind == "annual_leave":
        rest = LEVEL.sub(" ", STARTED_IN.sub(" ", rest))
    if kind == "severance":
        rest = re.sub(r"\b0?6 tháng\b", " ", rest)
    for pattern in (rules.MONEY, rules.SPAN, rules.HOURS):
        rest = pattern.sub(" ", rest)  # each reader has checked these already
    return bool(re.search(r"\d", rest))


LEVEL = re.compile(r"\b1[246] ngày\b")
STARTED_IN = re.compile(r"\b(?:từ|đến|tới|hết|đầu|cuối) (?:hết |đầu |cuối )?tháng \d{1,2}\b")


def facts(reply, question, kind):
    """`Facts` with what could be read. Raises ValueError for an unreadable reply or a figure left over."""
    text = " ".join(rules._prepare(question).split())
    if _left_over(text, kind):
        raise ValueError("A number is left over")
    try:
        values = _values(reply, text, kind)
        return Facts(**dict(overtime=_overtime, annual_leave=_annual_leave, severance=_severance)[kind](values, text))
    except (rules._Doubt, TypeError, KeyError, AttributeError) as problem:
        raise ValueError("Unreadable inputs") from problem
