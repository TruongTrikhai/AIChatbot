"""Hide personal identifiers before a question is logged, stored or sent to a rented GPU.

Rules only, so names and unusual formats can slip through. Amounts, dates and article numbers
stay, because the answer depends on them.
"""

import re

HIDDEN = "[đã ẩn]"
_WORDS = r"(?:[A-ZÀ-ỸĐ][a-zà-ỹđ]+)(?:\s+[A-ZÀ-ỸĐ][a-zà-ỹđ]+){1,4}"
RULES = (
    re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    re.compile(
        r"(?i)(?<=\b)((?:cmnd|cccd|căn cước(?: công dân)?|chứng minh(?: nhân dân| thư)?|hộ chiếu|mã số thuế|mst|"
        r"stk|(?:số )?tài khoản|(?:mã số |sổ |số )(?:bhxh|bảo hiểm(?: xã hội)?))(?:\s+(?:số|là|của tôi|của em|ngân hàng))*\s*:?\s*)"
        r"([A-Z]?\d(?:[ .-]?\d){6,15})"
    ),
    re.compile(r"(?<![\d.,])(?:\+?84|0)(?:[ .-]?\d){9,11}(?![\d]|[.,]\d)"),  # phone or citizen ID; amounts never start with 0
    re.compile(r"((?i:\b(?:tôi|em|mình|anh|chị) tên(?: là)?|\bhọ (?:và )?tên(?: là)?|\btên tôi là|\btên em là)\s*:?\s*)(" + _WORDS + ")"),
)


def redact(text):
    for rule in RULES:
        text = rule.sub(lambda m: (m[1] if rule.groups else "") + HIDDEN, text)
    return text
