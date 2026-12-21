"""Append Vietnamese retrieval terms while preserving the exact user query separately."""

from collections import Counter
from dataclasses import dataclass
import re
import unicodedata

from src.rag.bm25 import ALIASES

# Retrieval hints only. A colloquial expression does not establish a legal classification.
GLOSSARY = {
    **ALIASES,
    "nghỉ ngang": "đơn phương chấm dứt hợp đồng lao động",
    "đuổi việc": "chấm dứt hợp đồng lao động, kỷ luật sa thải",
    "tăng ca": "làm thêm giờ",
    "ot": "làm thêm giờ",
    "phép năm": "nghỉ hằng năm",
    "nợ lương": "chậm trả tiền lương",
    "chốt sổ": "xác nhận thời gian đóng bảo hiểm xã hội",
    "lương cơ bản": "mức lương theo công việc hoặc chức danh",
}
TERM = re.compile(
    r"\b(?:" + "|".join(map(re.escape, sorted(GLOSSARY, key=len, reverse=True))) + r")\b"
)
FULL_DATE = re.compile(
    r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|"
    r"ngày \d{1,2} tháng \d{1,2} năm \d{4})\b"
)
DATE = re.compile(
    FULL_DATE.pattern + r"|\b(?:tháng \d{1,2}(?:/| năm )\d{4}|năm \d{4}|"
    r"\d{1,2}/\d{4}|hôm nay|hôm qua|năm ngoái|tháng trước|hiện nay)\b"
)
MONEY = re.compile(
    r"(?<!\w)\d+(?:[., ]\d+)*\s*(?:(?:triệu|nghìn|ngàn|tỷ|k|tr)(?:\s*đồng)?|đồng|vnd|vnđ|đ|₫)(?!\w)"
)
CONDITION = re.compile(
    r"\b(?:nếu|trừ|ngoại trừ|chỉ khi|khi|dù|không|chưa|từ đủ|đủ|dưới|ít nhất|"
    r"tối đa|trước|sau|với điều kiện|trong trường hợp|làm ban đêm|ngày nghỉ|ngày lễ)\b"
    r"[^?!;\n]*"
)
FACTS = {"dates": DATE, "amounts": MONEY, "conditions": CONDITION}


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


@dataclass(frozen=True)
class QueryPair:
    original_query: str
    rewritten_query: str
    terms: tuple[str, ...] = ()


def rewrite(text: str) -> QueryPair:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Nonempty query required")
    normalized = normalize(text)
    terms = tuple(
        dict.fromkeys(
            GLOSSARY[m[0]] for m in TERM.finditer(normalized) if GLOSSARY[m[0]] not in normalized
        )
    )
    rewritten = text + "\n" + " · ".join(terms) if terms else text
    return QueryPair(text, rewritten, terms)


def preservation(pairs):
    """Count queries losing at least one protected span, per nonempty category."""
    eligible, dropped = Counter(), Counter()
    total = changed = 0
    for pair in pairs:
        total += 1
        changed += pair.original_query != pair.rewritten_query
        before, after = normalize(pair.original_query), normalize(pair.rewritten_query)
        for key, pattern in FACTS.items():
            values = Counter(m[0].strip() for m in pattern.finditer(before))
            if not values:
                continue
            eligible[key] += 1
            if key == "conditions":
                missing = any(after.count(value) < n for value, n in values.items())
            else:
                missing = bool(values - Counter(m[0].strip() for m in pattern.finditer(after)))
            dropped[key] += missing
    return dict(
        queries=total,
        changed=changed,
        metrics={
            key: dict(
                eligible=eligible[key],
                dropped=dropped[key],
                rate=dropped[key] / eligible[key] if eligible[key] else None,
            )
            for key in FACTS
        },
    )
