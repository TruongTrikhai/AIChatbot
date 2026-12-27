"""Read the inputs of a calculation whose kind is already known.

The shared extractor only accepts a few fixed phrasings, because it also has to decide
whether a turn is a calculation at all. Here the kind is given, so more phrasings are safe.
Every number in the question must be claimed by exactly one input. A number that is left
over, repeated with another value, or hedged makes the reading fail, and the caller asks back.
So does a story the formula does not cover: money already paid, a second person, time off.
"""

from dataclasses import dataclass
from decimal import Decimal
import re

from src.rag.fact_extraction import CORRECTION, parse_bounded_decimal
from src.rag.query_rewriter import normalize
from src.rag.query_router import Facts, RULES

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
TENS = dict(mốt=1, tư=4, lăm=5, nhăm=5) | {w: v for w, v in WORDS.items() if v < 10}
_ONES = "|".join(sorted(TENS, key=len, reverse=True))
# "hai mươi năm" is twenty years. Twenty-five is "hai mươi lăm", so "năm" is never a digit here.
SPELLED = re.compile(
    rf"\b(?:(?P<tens>hai|ba|bốn|năm|sáu|bảy|tám|chín)\s+mươi|(?P<ten>mười))"
    rf"(?:\s+(?P<ones>{_ONES})(?<!\bnăm)\b)?(?!\w)"
)

# "90 phút" on its own. "2 giờ 30 phút" is read by HOURS.
MINUTES = re.compile(r"(?<![\d.,])(?<!giờ )(?<!tiếng )(?<!h )(\d{2,3})\s*phút\b")


def _hours_of(match):
    length = Decimal(match[1]) / 60
    return f"{length.normalize():f} giờ" if length % Decimal("0.25") == 0 else match[0]


def _clock(match):
    """A range of clock times as hours by day or by night. Mixed and long ranges stay as written."""
    times = []
    for n in "12":
        hour, part = int(match["h" + n]), match["p" + n]
        if hour > 24:
            return match[0]
        if part in ("chiều", "tối") and hour < 12 or part in ("đêm", "khuya") and 6 <= hour < 12:
            hour += 12
        times.append(hour % 24 + Decimal(match["m" + n] or 0) / 60)
    first, last = times
    length = (last - first + 24) % 24
    if first < 6:
        first += 24
    night = first >= 22 and first + length <= 30
    if not 0 < length <= 6 or not night and first + length > 22:
        return match[0]
    return f"{length.normalize():f} giờ ban {'đêm' if night else 'ngày'}"


MIXED_MONEY = re.compile(
    r"(?<![\d.,])(\d{1,3})\s*(?:triệu|tr)\s*(?:(\d{3})(?:\s*(?:nghìn|ngàn|k)\b)?|([1-9])(?!\d)|(rưỡi)\b)(?![.,]?\d)"
)
def _time(n):
    part = "sáng|trưa|chiều|tối|đêm|khuya"
    return rf"(?P<h{n}>\d{{1,2}})\s*(?:h|giờ)\s*(?P<m{n}>00|15|30|45)?(?:\s*(?P<p{n}>{part}))?"


CLOCK_RANGE = re.compile(rf"\b(?:từ\s+)?{_time(1)}\s*(?:-|–|—|đến|tới)\s*{_time(2)}(?![\w:])")
# "Tăng ca 1 giờ ban ngày rồi 2 giờ ban đêm, riêng 2 giờ ban đêm": the first shift is only background.
NIGHT_ASKED = re.compile(rf"\b(?:riêng|chỉ)\b[^,.;?!]{{0,25}}?{NUMBER}\s*(?:giờ|tiếng)\b[^,.;?!]{{0,15}}\bđêm\b")
DAY_SHIFT = re.compile(
    rf"(?:\b(?:đã )?(?:làm thêm|tăng ca)\s+)?{NUMBER}\s*(?:giờ|tiếng)(?: làm thêm| tăng ca)? ban ngày\b|"
    rf"\bban ngày\b[^,.;?!]{{0,15}}\b(?:làm thêm|tăng ca)\s+{NUMBER}\s*(?:giờ|tiếng)\b(?! ban đêm)"
)
OTHER_DAY = re.compile(r"\b(?:hôm|ngày|bữa) (?:sau|kia|khác|kế|tiếp|trước)\b|\bhôm (?!qua\b|nay\b|đó\b|ấy\b)\w+.*\bhôm\b")
HALF_HOUR = re.compile(r"\b(?:nửa|nua) (?=(?:giờ|tiếng)\b)")
THOUSANDS = re.compile(r"(?<![\d.,])(\d{1,3})k([1-9])(?!\d)")  # 62k5
MONEY = re.compile(
    r"(?<![\d.,])(?:(?P<big>\d+(?:,\d{1,2})?|\d+\.\d{1,2})\s*(?P<unit>triệu|tr|nghìn|ngàn|k)(?:\s*đồng)?"
    r"|(?P<full>\d{1,3}(?:[. ]\d{3})+|\d{4,})\s*(?:đồng|đ|vnđ|vnd|₫)?)(?![\w,.]*\d)(?!\w)"
)
UNIT = dict(triệu=1_000_000, tr=1_000_000, nghìn=1000, ngàn=1000, k=1000)
PER_HOUR = r"\s*(?:/|một|mỗi|1|trên)\s*(?:một\s*)?(?:giờ|tiếng|h)\b"
HOUR_LABEL = re.compile(
    r"(?:lương|đơn giá|tiền công|mức)\s+(?:theo\s+|tính theo\s+|một\s+|mỗi\s+|1\s+)?giờ\b[^,;.\d]{0,45}$|"
    r"\b(?:giờ công|công giờ|mức giờ|giờ (?:ngày )?thường|(?:mỗi|một) (?:giờ|tiếng))\b[^,;.\d]{0,30}$"
)
HOURS = re.compile(
    rf"(?<![\d.,])({NUMBER})\s*(?:giờ|tiếng|h)\b(?:(\s+rưỡi)\b|\s*(?:và\s*)?(15|30|45)\s*(?:phút|p)\b)?"
)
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
    r"\bthứ (?:hai|ba|tư|năm|sáu|bảy)\b|\b(?:tháng \d{1,2}/|lịch |phép |tết )20\d\d\b|"
    r"\b(?:từ|đến|tới|hết|vào|quốc khánh|tết|lịch) \d{1,2}/\d{1,2}\b(?!/)"
)
WEEKDAY = re.compile(r"\bthứ (?:hai|ba|tư|năm|sáu|bảy)\b|\bchủ nhật\b")
HEDGE = re.compile(
    rf"\b(?:khoảng|gần|hơn|tầm|cỡ|chừng|ngót|trên dưới|xấp xỉ|dưới|trên)\s+(?:gần\s+)?{NUMBER}|"
    r"\b(?:dư|thừa|thiếu|lộn|sai) (?:một |1 )?(?:con )?số\b|\b(?:ghi|gõ|nhập|tính) (?:nhầm|sai|lộn)\b|\bsai sai\b|\bkhông khớp\b|"
    r"\bnghi (?:là |bị |ngờ )?(?:sai|nhầm|lỗi|lộn)\b|\bbị lỗi\b|\blỗi (?:nhập|máy|gõ|in)\b|\bthiếu (?:giờ vào|giấy|thông tin|dữ liệu)\b|"
    r"\b(?:chưa|chẳng|không) (?:đối chiếu|nhớ|coi|xem|thấy|xác (?:định|nhận|minh)|kiểm(?: tra)?|ghi|chốt|phân loại|xếp loại)\b|"
    r"\bnặng nhọc(?:, độc hại)? (?:hay|hoặc) (?:là )?(?:đặc biệt|bình thường)\b|\bbình thường (?:hay|hoặc) (?:là )?(?:đặc biệt|nặng nhọc)\b|"
    r"\bchắc (?:dư|thừa|thiếu|sai|nhầm|cỡ|tầm|khoảng|chừng)\b|"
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
    "ordinary": re.compile(r"\bngày (?:làm việc |đi làm |làm )?(?:bình )?thường\b"),
    "weekly_rest": re.compile(r"\bnghỉ (?:(?:hằng|hàng) )?tuần\b"),
    "holiday": re.compile(r"\blễ\b(?! tân)|\btết\b|\bquốc khánh\b|\bgiỗ tổ\b|\b(?:0?2/0?9|30/0?4|0?1/0?5|0?1/0?1)\b"),
}
# "Lương giờ bình thường ban ngày 48k" describes the wage, not the shift.
WAGE_WORDS = re.compile(
    r"\b(?:lương|đơn giá|tiền công|giờ công|công giờ|mức giờ|giờ (?:ngày )?thường)\b[^,.;:?!\d]{0,45}(?=\d)|"
    r"\b(?:cộng|gồm|kể|tính|thêm) (?:khoản |tiền )?lương (?:của )?(?:ngày )?(?:lễ|tết)\b|\bkhông (?:trùng|rơi vào|phải) (?:ngày |dịp )?(?:lễ|tết)\b"
)
NEAR_HOLIDAY = re.compile(r"\b(?:trước|sau|gần|cận|giáp|không phải|chẳng phải)\s+(?:là\s+)?(?:ngày\s+|dịp\s+)?"
                          r"(?:lễ|tết|nghỉ|thường|làm việc)\b")
NIGHT = re.compile(r"\bđêm\b")
EVENING = re.compile(r"\btối\b(?! (?:đa|thiểu))")
DAYTIME = re.compile(r"\bban ngày\b|\bsáng\b|\bchiều\b|\bgiờ hành chính\b|\bca ngày\b")

SPECIAL = re.compile(r"\bđặc biệt (?:nặng nhọc|độc hại)\b|\bnặng nhọc[^.;?!]{0,30}đặc biệt\b")
HAZARD = re.compile(r"\bnặng nhọc\b|\bđộc hại\b")
NORMAL = re.compile(r"\bbình thường\b|\bvăn phòng\b")
PROTECTED = re.compile(r"\bkhuyết tật\b|\bchưa thành niên\b")
NOT = re.compile(r"\b(?:không|chưa|chẳng|chả)\b(?:\s+(?:phải|thuộc|là|có|bị|làm|công|việc|loại|diện|nhóm|mức|dạng|hạng|danh mục|hề|đến mức))*\s*$")
WHOLE_YEAR = re.compile(
    r"\b(?:đủ|trọn|cả|tròn)(?: cả| trọn)? (?:một )?năm\b(?!\s+(?:năm|tháng|ngoái|trước))"
)
UNUSED = re.compile(r"\bchưa (?:dùng|nghỉ|sử dụng|xài) (?:ngày |buổi )?(?:phép )?nào\b")
# Probation inside a stated total is not a second period.
PROBATION = re.compile(rf"\b(?:gồm|bao gồm|trong đó(?: có)?|kể cả|tính cả|có cả) {NUMBER} tháng (?:đầu )?thử việc\b(?: (?:rồi|và) {NUMBER} tháng (?:làm )?chính thức\b)?")
SIDE_PROBATION = re.compile(rf"{NUMBER} tháng (?:đầu )?thử việc\b|\bthử việc (?:trọn |đủ )?{NUMBER} tháng\b")
TOTAL_MONTHS = re.compile(rf"{NUMBER} tháng (?:được |đều |để )?tính\b")
FIRST_YEAR_HERE = re.compile(r"\bchưa (?:đủ|đến|tới|tròn|trọn|được) (?:(?:một|1|5|năm) )?năm\b(?: nào\b)?")
FIRST_OF_MONTH = re.compile(r"\b(?:từ|vào|vô)\b[^,.;?!\d]{0,25}\b0?1/(\d{1,2})(?:/20\d\d)?\b(?!/)")
TO_YEAR_END = re.compile(r"\b(?:đến|tới|làm) (?:giờ )?(?:hết |cuối )(?:năm\b|tháng 12\b|31/12\b)")
LAST_YEAR = re.compile(r"\bnăm (?:ngoái|trước|sau|tới)\b")
THIS_YEAR = re.compile(r"\b(?:năm|phép) 20\d\d\b|\bnăm nay\b|\btrong năm\b|\bmới (?:vào|làm)\b")
NEWCOMER = re.compile(r"\bchưa có thâm niên\b|\bmới (?:vào|làm)\b|\bchưa từng làm\b|\bkhông có thâm niên\b")
ELSEWHERE = re.compile(r"\bkinh nghiệm\b|\b(?:công ty|nơi|chỗ) (?:cũ|khác|trước)\b|\bnghỉ không lương\b|"
                       r"\bcòn (?:lại|được|bao nhiêu|mấy)\b")

LAWFUL = re.compile(
    r"\bhợp pháp\b|\b(?:hết|mãn) hợp đồng\b|"
    r"\bđủ điều kiện\b|\bhết hạn\b|\bhết thời hạn\b|\bthỏa thuận chấm dứt\b|\bđúng (?:luật|pháp luật)\b|"
    r"\bbáo trước (?:đầy đủ|đủ|đúng)\b"
)
UNLAWFUL = re.compile(
    r"\bsa thải\b|\btự ý\b|\bbỏ việc\b|\bnghỉ ngang\b|\bhưu\b|\bmất việc\b|\bcơ cấu\b|\bcắt giảm\b|"
    r"\btrái (?:luật|pháp luật)\b|\bthử việc\b|\b(?:không|chưa|chẳng) (?:hề )?(?:báo trước|đủ|đúng|hết)\b"
)
NOT_RECEIVED = re.compile(
    r"\b(?:chưa(?: từng| hề| bao giờ)?(?: được)?|không(?: hề)?) (?:tính )?(?:nhận|trả|hưởng|lĩnh|chi|thanh toán)"
    r"(?: tiền| khoản)?(?: trợ cấp| này)[^,.;?!]*"
)
NOT_DISMISSED = re.compile(
    r"\b(?:không|chưa|chẳng)(?: hề| phải| bị| là| do| có)* (?:sa thải|tự ý (?:nghỉ|bỏ)(?: việc)?|nghỉ ngang|bỏ việc)\b"
)
NOT_RETIRING = re.compile(r"\b(?:chưa|không)\b[^,.;?!]{0,30}\bhưu\b")
# "Đã chốt 19 tháng" states a figure. "Chốt là 19 tháng" may correct an earlier one.
SETTLED = re.compile(r"\b(?:đã|đang|được) chốt\b(?! lại)|\bchốt\b(?! (?:lại|là)\b)")
CONTINUED = re.compile(r"(?<!không )(?<!chưa )(?<!không được )\b(?:ký tiếp|tái ký|gia hạn|làm tiếp|vẫn làm|ký lại)\b")
COUNTED = re.compile(
    r"\btính (?:hưởng )?trợ cấp\b|"
    r"\b(?:chưa|không)(?: hề| được)? (?:đóng|tham gia)\b[^,;.]{0,12}(?:bảo hiểm thất nghiệp|bhtn)"
)
INSURED = re.compile(
    r"\b(?:đóng|tham gia)\b[^,;.]{0,12}(?:bảo hiểm thất nghiệp|bhtn)|(?:bảo hiểm thất nghiệp|bhtn) (?:được |là |đủ )?\d"
)
WORKED = re.compile(r"\b(?:làm|tổng|thâm niên|gắn bó)\b[^,;.\d]{0,30}$")
AVERAGE = re.compile(r"\bbình quân\b(?:\s+(?:tiền\s+)?lương)?(?:[^\d,;.?!]|(?<=\d)[.,](?=\d)|\b0?6(?= tháng)){0,60}$")

# Facts that make the plain formula answer a different question.
PAID = re.compile(
    r"\bđã (?:được |bị )?(?:công ty |sếp |họ )?(?:chi )?(?:trả|nhận|thanh toán|tạm ứng|ứng|lĩnh|chuyển)\b"
    r"(?! lương(?: tháng(?: này| trước)?| cơ bản| chính)*(?:\s*[,.;?!]|\s+(?:nhưng|và|\d)|\s*$))|"
    r"\b(?:trả|nhận|thanh toán|lĩnh|ứng|chuyển|đưa|cầm|lấy)\b[^,.;?!]{0,30}\b(?:một nửa|một phần|đầy đủ|xong|rồi)\b|"
    r"\b(?:trả|nhận|lĩnh) (?:thêm|bù|nốt)\b|\bcòn mấy (?:đồng|tiền)\b|\bcòn (?:được|phải) (?:bao nhiêu|trả|nhận|lĩnh)\b|"
    r"\b(?:trả|nhận|thanh toán|ứng) (?:trước|xong|rồi|đủ|hết|một phần|một nửa|nửa)\b|"
    r"\bcòn (?:thiếu|nợ|lại|bao nhiêu)\b|\bchênh lệch\b"
)
KIN = re.compile(
    r"\b(?:vợ|chồng|con|bạn|bố|mẹ|ba|cha|anh|chị|em|cháu|đồng nghiệp)(?: (?:trai|gái|rể|dâu))? (?:tôi|mình|em|tớ)\b"
)
OTHERS = re.compile(
    KIN.pattern + r"|\b(?:vợ|chồng|đồng nghiệp|người khác)\b|"
    r"\b(?:anh|chị|cô|ông|bà|em|cậu|bạn) (?:ấy|ta|đó|kia)\b"
)
# The words before the verb of a reply such as "Chị Lan làm ban ngày".
SUBJECT = re.compile(r"(?:^|[,.;?!])\s*([^,.;?!]{1,40}?)\s*\b(?:làm|tăng ca|ot|đóng|tham gia|vào ca)\b")
NOBODY = frozenset(
    """tôi mình em tớ tui cháu anh chị cô chú bác dạ vâng ạ à ừ ừm đúng rồi vậy thế thì là ca buổi hôm đó ấy này
    kia lúc khi trước sau thời gian việc công ty cho yêu cầu ngày đêm ban tối sáng chiều có không chưa chẳng hề đã đang chỉ
    cũng toàn sẽ vẫn được phải của do nên tổng cộng tính số giờ tiếng tháng năm lễ tết thường nghỉ tuần hằng hàng
    chủ nhật bảo hiểm sửa thành lại và còn""".split()
)
ADDED = re.compile(r"(?:\bcộng|(?<!làm )\bthêm|\bphụ cấp|\bthưởng|\btiền ăn|\bhỗ trợ)\b[^\d_,.;?!]{0,20}$")
SELF = re.compile(r"(?<!giúp )(?<!hộ )(?<!cho )(?<!giùm )\b(?:tôi|mình|tớ)\b"
                  r"(?! (?:xem|thấy|hỏi|nhờ|cần|muốn|tính|(?:còn )?(?:phải )?trả|ghi|quản lý)\b)")
# "Anh cạnh máy được xếp nghề nặng nhọc, còn em ...": a fact about a colleague is not about the user.
COLLEAGUE = re.compile(
    r"\b(?:anh|chị|cô|chú|bác|ông|bà|bạn|người)(?: [^\W\d]+){0,2} (?:cùng (?:chuyền|tổ|ca|phòng|xưởng|chỗ)|cạnh|kế bên|bên cạnh|hàng xóm)\b|"
    r"\bhàng xóm\b|\bđồng nghiệp\b"
)
TOGETHER = re.compile(
    r"\bcả (?:hai|ba|nhóm|tổ|đội)\b(?! (?:giờ|tiếng|tháng|năm))|\bhai (?:người|vợ chồng|mẹ con|bố con|anh em|chị em)\b|"
    r"\bmỗi người\b|\bcũng vậy\b|\bvợ chồng\b|"
    r"\b(?:tôi|mình|em) và (?:vợ|chồng|con|bạn|bố|mẹ|anh|chị|em|cháu|đồng nghiệp)\b"
)
OUTSIDE = dict(
    overtime=re.compile(
        r"\bđã (?:gồm|bao gồm|kèm|tính|cộng)\b|\bhệ số\b|\bgấp (?:đôi|ba|rưỡi|hai)\b|\bphần trăm\b|"
        r"\bnghỉ bù\b|\bnghỉ không (?:hưởng )?lương\b|\bnghỉ giữa (?:ca|giờ)\b|\b(?:lương|làm) khoán\b|\btheo sản phẩm\b|\bkhông (?:được )?hưởng lương\b|"
        r"\bcủa (?:sếp|người khác|đồng nghiệp|công ty|họ)\b|\bthực tế\b|"
        r"\bgiáng sinh\b|\bnoel\b|\btrung thu\b|\b(?:hôm|ngày) (?:qua|nay|kia|mai) và\b"
    ),
    annual_leave=re.compile(
        r"\bnghỉ (?:thai sản|sinh|ốm|bệnh|không (?:được )?(?:hưởng )?lương|tai nạn|việc riêng|dưỡng sức)\b|"
        r"\b(?:đã|vừa) (?:nghỉ|dùng|sử dụng|xài|hết)\b|\bchưa (?:dùng|sử dụng|nghỉ)\b|"
        r"\b(?:chuyển|đổi) (?:sang|qua)\b|\bcông ty (?:con|mẹ)\b|\bchi nhánh\b|\bchuyển phép\b|\bphép (?:cũ|tồn)\b"
    ),
    severance=re.compile(r"\btháng đầu\b|\bbình quân (?:lương )?(?:ngày|tuần|giờ)\b|"
        r"\b(?:chưa|không) (?:bao )?gồm\b|\bchưa kể\b|\b(?:học|tập) nghề\b|\bđào tạo\b|\bép\b|"
        r"\bcưỡng\b|\bphá sản\b|\bbình quân (?:của )?(?:cả )?(?:công ty|phòng|xưởng)\b"),
)
LEFTOVER = re.compile(
    r"\b(?:hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|mươi|trăm)\s+(?:rưỡi\s+)?"
    r"(?:giờ|tiếng|phút|tháng|năm|ngày|hôm|buổi|triệu|trăm|nghìn|ngàn|đồng)\b|\bnửa (?:giờ|tiếng|tháng|năm)\b"
)
HOURLY = 5_000, 2_000_000  # an hourly wage outside this range is a slip or a monthly wage
LONGEST = 12  # hours of work allowed in one day, overtime included
FIRST_YEAR = 2021  # the 2019 Labour Code; older events need another rule

# Questions typed without any accents. Phrases come before the words inside them.
ACCENTS = """bao hiem that nghiep=bảo hiểm thất nghiệp|tro cap thoi viec=trợ cấp thôi việc|
het han hop dong=hết hạn hợp đồng|hop dong het han=hợp đồng hết hạn|het thoi han=hết thời hạn|
thoa thuan cham dut=thỏa thuận chấm dứt|dung phap luat=đúng pháp luật|dung luat=đúng luật|du dieu kien=đủ điều kiện|
bao truoc=báo trước|thu viec=thử việc|sa thai=sa thải|nghi ngang=nghỉ ngang|tu y=tự ý|bo viec=bỏ việc|huu=hưu|
mat viec=mất việc|co cau=cơ cấu|cat giam=cắt giảm|binh quan=bình quân|chua dong=chưa đóng|khong dong=không đóng|
da dong=đã đóng|chua tham gia=chưa tham gia|khong tham gia=không tham gia|dong bhtn=đóng bhtn|dong bao=đóng bao|
moi gio=mỗi giờ|mot gio=một giờ|luong gio=lương giờ|don gia=đơn giá|gio cong=giờ công|tien cong=tiền công|luong=lương|
lam them=làm thêm|tang ca=tăng ca|ban ngay=ban ngày|ban dem=ban đêm|buoi sang=buổi sáng|buoi chieu=buổi chiều|
buoi toi=buổi tối|dem=đêm|chieu=chiều|ngay thuong=ngày thường|ngay binh thuong=ngày bình thường|
ngay lam viec binh thuong=ngày làm việc bình thường|binh thuong=bình thường|van phong=văn phòng|
nghi hang tuan=nghỉ hằng tuần|nghi tuan=nghỉ tuần|chu nhat=chủ nhật|ngay le=ngày lễ|nghi le=nghỉ lễ|dip le=dịp lễ|
quoc khanh=quốc khánh|ngay tet=ngày tết|nghi tet=nghỉ tết|giang sinh=giáng sinh|nghi bu=nghỉ bù|
dac biet=đặc biệt|nang nhoc=nặng nhọc|doc hai=độc hại|khuyet tat=khuyết tật|chua thanh nien=chưa thành niên|
tham nien=thâm niên|moi vao=mới vào|moi lam=mới làm|nam nay=năm nay|phep=phép|hang xom=hàng xóm|dong nghiep=đồng nghiệp|bi loi=bị lỗi|chua doi chieu=chưa đối chiếu|chua xac=chưa xác|chua ro=chưa rõ|khong ro=không rõ|chua thay=chưa thấy|chua xem=chưa xem|tu thang=từ tháng|den het=đến hết|den thang=đến tháng|toi het=tới hết|vao=vào|bi sa thai=bị sa thải|chua nhan=chưa nhận|chua linh=chưa lĩnh|chua huong=chưa hưởng|hop phap=hợp pháp|thoa thuan=thỏa thuận|thu ba=thứ ba|chot=chốt|tinh=tính|trong nam=trong năm|du nam=đủ năm|tron nam=trọn năm|
ca nam=cả năm|kinh nghiem=kinh nghiệm|cong ty cu=công ty cũ|cong ty khac=công ty khác|khong luong=không lương|
huong luong=hưởng lương|thai san=thai sản|nghi om=nghỉ ốm|nghi benh=nghỉ bệnh|nghi sinh=nghỉ sinh|
da nghi=đã nghỉ|da dung=đã dùng|da tra=đã trả|da nhan=đã nhận|da duoc=đã được|duoc tra=được trả|thanh toan=thanh toán|
tra truoc=trả trước|tra het=trả hết|tra du=trả đủ|tra xong=trả xong|ung truoc=ứng trước|con thieu=còn thiếu|con no=còn nợ|
con lai=còn lại|con duoc=còn được|con bao nhieu=còn bao nhiêu|con may=còn mấy|da gom=đã gồm|da tinh=đã tính|he so=hệ số|
gap doi=gấp đôi|vo toi=vợ tôi|chong toi=chồng tôi|con toi=con tôi|ban toi=bạn tôi|vo chong=vợ chồng|ca hai=cả hai|
hai nguoi=hai người|moi nguoi=mỗi người|cung vay=cũng vậy|moi ngay=mỗi ngày|moi tuan=mỗi tuần|moi thang=mỗi tháng|
khoang=khoảng|tam=tầm|gi do=gì đó|khong nho=không nhớ|khong chac=không chắc|hinh nhu=hình như|nham=nhầm|
hom qua=hôm qua|hom nay=hôm nay|truoc do=trước đó|ky tiep=ký tiếp|gia han=gia hạn|lam=làm|tong=tổng|
cuoi=cuối|dau=đầu|toi=tôi|khong=không|chua=chưa|da=đã|du=đủ|ngay=ngày|thang=tháng|nam=năm|gio=giờ|tieng=tiếng|phut=phút|
ruoi=rưỡi|trieu=triệu|nghin=nghìn|ngan=ngàn|dong=đồng|bon=bốn|sau=sáu|bay=bảy|chin=chín|muoi=mười|mot=một|va=và"""
ACCENTS = dict(x.strip().split("=") for x in ACCENTS.replace("\n", "").split("|"))
PLAIN = re.compile(r"\b(?:" + "|".join(ACCENTS) + r")\b")


def _prepare(question):
    """Normal text with accents, spelled numbers and mixed amounts in one common form."""
    text = normalize(question)
    if text.isascii() or not re.search(r"[^\x00-\x7fđ₫]", text):
        text = PLAIN.sub(lambda m: ACCENTS[m[0]], text)
        text = re.sub(r"(?<=\d)\s*d\b", "đ", text)

    def spelled(m):
        value = 10 * (WORDS[m["tens"]] if m["tens"] else 1)
        return str(value + (TENS[m["ones"]] if m["ones"] else 0))

    def mixed(m):
        extra = Decimal(m[2]) / 1000 if m[2] else Decimal(m[3] or 5) / 10
        return f"{int((Decimal(m[1]) + extra) * 1_000_000)} đồng"

    text = SPELLED.sub(spelled, text)
    text = re.sub(
        rf"\b({WORD})(?=\s+(?:triệu|nghìn|ngàn|củ|chai)\b)", lambda m: str(WORDS[m[1]]), text
    )
    text = re.sub(r"\b(?:ko|kh|khg|hông|hổng|hok|hem)\b", "không", text)
    text = re.sub(r"\bđủ diện\b", "đủ điều kiện", re.sub(r"\blg\b", "lương", re.sub(r"\btb\b", "bình quân", text)))
    text = re.sub(r"\btc(?= (?:ban|thêm|đêm|ngày|chiều|sáng|\d))", "tăng ca", text)
    text = MINUTES.sub(_hours_of, text)
    text = re.sub(r"\btui\b", "tôi", re.sub(r"\bhđ(?:lđ)?\b", "hợp đồng", text))
    text = CLOCK_RANGE.sub(_clock, HALF_HOUR.sub("0,5 ", text))
    if NIGHT_ASKED.search(text) and len(DAY_SHIFT.findall(text)) == 1 and not OTHER_DAY.search(text):
        text = DAY_SHIFT.sub(", trước đó đã làm thêm ban ngày, ", text)
    text = THOUSANDS.sub(lambda m: f"{int(m[1]) * 1000 + int(m[2]) * 100} đồng", text)
    text = re.sub(r"(?<=\d)\s*(?:củ|chai)\b", " triệu", text).replace("trung bình", "bình quân")
    return MIXED_MONEY.sub(mixed, text)


@dataclass(frozen=True)
class Reading:
    facts: Facts
    missing: tuple[str, ...] = ()
    doubt: str | None = None  # why a stated value could not be trusted
    unread: tuple[Decimal | None, ...] = ()  # numbers left over while inputs are missing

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


def _length(match):
    """Hours of a match of `HOURS`."""
    return _number(match[1]) + (Decimal("0.5") if match[2] else Decimal(match[3] or 0) / 60)


def _one(values, name):
    if len(set(values)) > 1:
        raise _Doubt(name)
    return values[0] if values else None


class _Text:
    """The question with claimed parts blanked out, so that leftovers can be detected."""

    def __init__(self, question):
        self.full = self.rest = _prepare(question)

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
        if re.search(r"\d", self.rest) or LEFTOVER.search(self.rest):
            raise _Doubt("unread number")

    def unread(self):
        """Values of the leftover numbers. None stands for a number written in words."""
        values = []
        for match in list(MONEY.finditer(self.rest)):
            # An added sum is never one of the inputs, even when it equals one.
            values.append(None if ADDED.search(self.rest[: match.start()]) else _money(match))
            self.drop(*match.span())
        values += [parse_bounded_decimal(m[0].replace(",", ".")) for m in re.finditer(r"\d+(?:[.,]\d+)?", self.rest)]
        return tuple(values + [None] * bool(LEFTOVER.search(self.rest)))


def _scope(text, kind):
    """Stop when the question is about something the formula does not cover."""
    full = NOT_RECEIVED.sub(" ", text.full) if kind == "severance" else UNUSED.sub(" ", text.full)
    if PAID.search(full):
        raise _Doubt("already paid")
    if OUTSIDE[kind].search(full):
        raise _Doubt("outside the formula")
    kin, number = KIN.search(full), re.search(r"\d", full)
    # "Chồng tôi làm thêm 3 giờ" is one person. A relative named later is a second one.
    beside = COLLEAGUE.search(full) and re.search(r"\b(?:tôi|mình|tớ|em|con|ba|bố|mẹ|má|chồng|vợ)\b", COLLEAGUE.sub(" ", full))
    if beside or TOGETHER.search(full) or kin and (
        number and kin.start() > number.start() or SELF.search(KIN.sub(" ", full))
    ):
        raise _Doubt("several people")
    dates = {m[0] for m in DATES.finditer(full)}
    if any(int(y) < FIRST_YEAR for d in dates for y in re.findall(r"\b(?:19|20)\d\d\b", d)):
        raise _Doubt("old date")
    if kind == "overtime" and len({d for d in dates if re.search(r"\d", re.sub(r"\b20\d\d\b", "", d))}) > 1:
        raise _Doubt("several shifts")


def _overtime(text):
    wages, hours = [], []
    for match in MONEY.finditer(text.rest):
        per = re.match(PER_HOUR, text.rest[match.end() :])
        before = text.rest[: match.start()]
        if per or HOUR_LABEL.search(before):
            if re.search(r"\bkhông(?: phải)?(?: là)?\s*$", before):
                raise _Doubt("hourly_wage")
            wages.append(_money(match))
            if not HOURLY[0] <= wages[-1] <= HOURLY[1]:
                raise _Doubt("hourly_wage")
            text.drop(match.start(), match.end() + (per.end() if per else 0))
    if REPEATED.search(text.rest):
        raise _Doubt("several shifts")
    if len(set(WEEKDAY.findall(text.full))) > 1:
        raise _Doubt("several shifts")

    # A clause about earlier overtime on the same day answers one input only.
    prior = None
    spans = []
    for start, stop in text.clauses():
        cut = max(text.full.find("trước đó", start, stop), -1 if OTHER_DAY.search(text.full) else text.full.find(" rồi ", start, stop))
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
            if re.search(rf"{OVERTIME}.*\b(?:không|chưa)\b|\b(?:hôm|tuần|tháng) (?:qua|kia|trước)\b", part) or (
                re.search(r"\d", part) and DATES.search(part)
            ):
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
        same = hours and _length(match) == hours[0] and (
            re.search(r"\b(?:cả|riêng|chỉ|đoạn|tính|tiền|đủ|đúng|trọn)\s*$", before)
            or re.match(r"[^,.;?!]{0,15}\b(?:này|đó|ấy|trên)\b", text.rest[match.end() :])
        )
        if hours and not same and not re.search(r"\b(?:của|cho)\s*$", before):
            raise _Doubt("several shifts")
        hours.append(_length(match))
        if hours[-1] > LONGEST:
            raise _Doubt("hours")
        text.drop(*match.span())
    if NEAR_HOLIDAY.search(WAGE_WORDS.sub(" ", text.full)):
        raise _Doubt("day_type")
    kinds = [k for k, p in DAY_TYPES.items() if p.search(WAGE_WORDS.sub(" ", text.full))]
    current = WAGE_WORDS.sub(lambda m: " " * len(m[0]), current)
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
    before = text.rest
    text.drop_all(FIRST_YEAR_HERE)
    newcomer = bool(NEWCOMER.search(text.full)) or text.rest != before
    text.drop_all(PROBATION)
    if TOTAL_MONTHS.search(text.rest):
        text.drop_all(SIDE_PROBATION)
    first = FIRST_OF_MONTH.search(text.full)
    # A start month is not a length. It must fit the months that are stated separately.
    start = re.search(r"\btừ (?:ngày 1 |đầu )?tháng (\d{1,2})\b(?!/)(?: (?:đến|tới) (?:hết |cuối )?tháng (\d{1,2})\b(?!/))?", text.rest)
    if start:
        text.drop(*start.span())
    months = []
    for match in WHOLE_YEAR.finditer(text.rest):
        if NOT.search(text.rest[: match.start()]):
            raise _Doubt("credited_months")
        months.append(12)
        text.drop(*match.span())
    years = []
    for match in SPAN.finditer(text.rest):
        if NOT.search(text.rest[: match.start()]):
            raise _Doubt("period")
        (years if match[1] else months).append(_months(match))
        text.drop(*match.span())
    if months and not (12 in months or THIS_YEAR.search(text.full)):
        months = []
    begin = int((start or first)[1]) if start or first else None
    if begin and not months and not LAST_YEAR.search(text.full) and (start and start[2] or TO_YEAR_END.search(text.full)):
        months = [int(start[2] or 12 if start else 12) + 1 - begin]
    if any(not 1 <= m <= 12 for m in months):
        raise _Doubt("credited_months")
    if start and months and not (THIS_YEAR.search(text.full) and months[0] <= int(start[2] or 12) + 1 - int(start[1])):
        raise _Doubt("credited_months")
    if newcomer and any(years):
        raise _Doubt("seniority")

    found, condition = {}, text.full
    for match in reversed(list(SPECIAL.finditer(text.full))):
        special = text.full.index("đặc biệt", match.start())
        if match[0].startswith("nặng") and NOT.search(text.full[:special]):  # "nặng nhọc, không thuộc nhóm đặc biệt"
            condition = condition[:special] + " " * 8 + condition[special + 8 :]
        elif NOT.search(text.full[: match.start()]):  # "không đặc biệt nặng nhọc, chỉ nặng nhọc"
            condition = condition[: match.start()] + " _ " + condition[match.end() :]
    for name, pattern in (
        ("especially_hazardous", SPECIAL),
        ("hazardous", HAZARD),
        ("normal", NORMAL),
        ("minor_or_disabled", PROTECTED),
    ):
        marks = {not NOT.search(condition[: m.start()]) for m in pattern.finditer(condition)}
        if len(marks) > 1:  # "không độc hại nhưng nặng nhọc"
            raise _Doubt("category")
        if marks:
            found[name] = marks.pop()
    if "especially_hazardous" in found:
        found.pop("hazardous", None)
    if found.get("normal") is False:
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
    base = dict(normal=12, hazardous=14, especially_hazardous=16).get(facts["category"])
    text.drop_all(re.compile(rf"\b{base} ngày\b"))  # the yearly level of that work
    missing = [n for n in ("credited_months", "category") if facts[n] is None]
    return facts, missing + ["seniority"] * (facts["completed_years"] is None)


def _ending(full):
    """The question without what did not happen: no dismissal, no pension, no earlier allowance."""
    for pattern in (COUNTED, NOT_RECEIVED, NOT_DISMISSED, NOT_RETIRING):
        full = pattern.sub(" ", full)
    return full


def _severance(text):
    wages, periods = [], []
    for match in MONEY.finditer(text.rest):
        if AVERAGE.search(text.rest[: match.start()]):
            if re.match(r"\s*(?:/|một|mỗi)\s*(?:ngày|tuần|giờ|năm)\b", text.rest[match.end() :]):
                raise _Doubt("average_salary_6_months")
            wages.append(_money(match))
            text.drop(*match.span())
    # The six months belong to the average wage, not to the length of service.
    text.drop_all(re.compile(r"(?<=bình quân)[^\d,;.?!_]{0,25}?(?:0?6|\bsáu) tháng\b"))
    insured, total = [], []
    for start, stop in text.clauses():
        cuts = [m.start() for m in re.finditer(r"\b(?:và(?! \d+ tháng)|nhưng|trong đó|còn)\b", text.full[start:stop])]
        edges = [start, *(start + c for c in cuts), stop]
        for low, high in zip(edges, edges[1:]):
            part = text.full[low:high]
            for match in SPAN.finditer(text.rest, low, high):
                if COUNTED.search(part):
                    periods.append(_months(match))
                elif INSURED.search(part):
                    insured.append(_months(match))
                elif WORKED.search(text.full[low : match.start()]):
                    total.append(_months(match))
                else:
                    continue
                text.drop(*match.span())
    if max(len(periods), len(insured), len(total)) > 1 or CONTINUED.search(text.full):
        raise _Doubt("net_months")
    # Article 46: service time minus the time covered by unemployment insurance.
    if total and insured:
        rest = total[0] - insured[0]
        if rest <= 0 or periods and periods[0] != rest:
            raise _Doubt("net_months")
        periods = [rest]
    elif periods and (insured or total and total[0] < periods[0]):
        raise _Doubt("net_months")
    if SPAN.search(text.rest):
        # Service time without its insurance history is not the counted time.
        if not periods:
            text.drop_all(SPAN)
        else:
            raise _Doubt("net_months")
    ending = _ending(text.full)
    if UNLAWFUL.search(ending):
        raise _Doubt("eligible")
    lawful = LAWFUL.search(ending)
    net = _one(periods, "net_months")
    if net is not None and net < 12 and "đủ điều kiện" not in ending and not (total and total[0] >= 12):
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
        _scope(text, kind)
        if HEDGE.search(DATES.sub("_", text.full)) or CORRECTION.search(SETTLED.sub(" ", text.full)):
            raise _Doubt("hedged value")
        text.drop_all(DATES)
        reader = dict(overtime=_overtime, annual_leave=_annual_leave, severance=_severance)[kind]
        facts, missing = reader(text)
        if not missing:
            text.finish()
        return Reading(Facts(**facts), tuple(missing), unread=text.unread() if missing else ())
    except _Doubt as problem:
        return Reading(Facts(), (), str(problem))


def absent(kind, facts):
    """Calculator inputs that are still unknown."""
    missing = [n for n in RULES[kind] if getattr(facts, n) is None]
    if kind == "annual_leave" and "seniority_days" in missing:
        missing.remove("seniority_days")
        if facts.completed_years is None:
            missing.append("completed_years")
    if kind == "overtime" and facts.night and facts.day_type == "ordinary":
        if facts.prior_daytime_overtime is None:
            missing.append("prior_daytime_overtime")
    return tuple(missing)


def unused(reading, facts):
    """True when the text holds a number that none of the final inputs accounts for."""
    values = [v for v in vars(facts).values() if type(v) in (int, float, Decimal)]
    return any(n is None or n not in values for n in reading.unread)


def _someone_else(before, said):
    """Whether a reply is about a person that the question did not mention."""
    known = NOBODY | set(re.findall(r"\w+", before))
    names = (re.findall(r"[^\W\d]+", m[1]) for m in SUBJECT.finditer(said))
    # "Chị làm ban ngày" can be the user. "Chị Lan làm ban ngày" cannot.
    return any(word not in known for name in names for word in name)


EVENTS = ("event_date", "event_start", "event_end", "applicable_date", "transition")


def follow_up(before, said, kind, facts, complete, given=None):
    """Why a later message cannot simply be merged into the calculation asked `before`.

    `given` holds the facts before this message. Its loose numbers must be new facts.
    """
    kin, named = ({m[0] for m in KIN.finditer(_prepare(t))} for t in (before, said))
    other = OTHERS.search(_prepare(said)) and not OTHERS.search(_prepare(before))
    if other or _someone_else(_prepare(before), _prepare(said)) or kin and (named - kin or not named and SELF.search(_prepare(said))):
        return "several people"
    reading = read(CORRECTION.sub(" ", _prepare(said)), kind)
    # A short "không làm thêm" answers the question about earlier overtime.
    if reading.doubt and reading.doubt not in ("no overtime", "prior_daytime_overtime"):
        return reading.doubt
    old = vars(given or Facts())
    new = Facts(**{k: v for k, v in vars(facts).items() if k not in EVENTS and v != old[k]})
    if unused(reading, new):
        return "unread number"
    # A complete new statement replaces the earlier numbers; anything less must explain them.
    if complete and not reading.ready and unused(read(before, kind), facts):
        return "unread number"
    return None


OTHER_CASE = {
    "already paid": "Câu hỏi có khoản đã trả hoặc đã nhận. Tôi chỉ tính được tổng mức theo luật, chưa trừ khoản đó.",
    "several people": "Câu hỏi nói đến nhiều người. Tôi chỉ tính cho từng người một.",
    "several shifts": "Câu hỏi có nhiều buổi hoặc nhiều ca. Tôi chỉ tính từng buổi một.",
    "old date": "Sự việc xảy ra trước năm 2021, công thức tôi dùng chưa áp dụng cho thời gian đó.",
    "outside the formula": "Trường hợp này có chi tiết mà công thức cơ bản của tôi chưa tính đến.",
}


def ask(reading, kind):
    """Words shown to the user when the calculation cannot run."""
    need = reading.missing
    if not need:
        need = dict(
            overtime=("hourly_wage", "hours", "day_type", "night"),
            annual_leave=("credited_months", "category", "seniority"),
            severance=("eligible", "net_months", "average_salary_6_months"),
        )[kind]
        reason = OTHER_CASE.get(reading.doubt, "Tôi chưa chắc đã hiểu đúng số liệu.")
        return reason + " Bạn nêu lại rõ giúp: " + "; ".join(
            LABELS[n] for n in need
        ) + "."
    return "Để tính được, tôi cần biết thêm: " + "; ".join(LABELS[n] for n in need) + "."
