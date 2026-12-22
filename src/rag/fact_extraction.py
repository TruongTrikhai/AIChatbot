"""Shared, clause-scoped Vietnamese fact extraction for router and dialogue.

The extractor is deliberately narrow: it only recognises explicit facts and keeps
unknown, uncertain, hypothetical, contradictory or other-day statements unresolved.
Both single-turn routing and multi-turn parsing consume this same module so they
cannot drift apart.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import re

MAX_DECIMAL_DIGITS = 15
MAX_DECIMAL_PLACES = 4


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


def parse_bounded_decimal(raw):
    try:
        value = Decimal(raw)
    except Exception:
        return None
    return value if bounded_positive_decimal(value) else None


SENTENCE = re.compile(r"(?:[^.;!?\n]|(?<=\d)\.(?=\d))+")
SEGMENT_DELIMITER = re.compile(
    r"(?<!\d)[,;](?!\d)|\b(?:nhưng|mà|song|tuy nhiên|ngược lại)\b", re.I
)
OVERTIME_ACTION = re.compile(r"\b(?:tăng ca|làm thêm(?:\s+giờ)?|ot)\b")
NEGATION = re.compile(r"\b(?:không|chưa|chẳng|chả)\b(?!\s+chỉ)")
CORRECTION = re.compile(
    r"\b(?:sửa|đính chính|nhầm|thực ra|đổi lại|đổi thành|đổi sang|chốt(?! sổ)|"
    r"đúng là|ý tôi là|chính xác là|sai rồi)\b"
)
PRIOR_MARKER = re.compile(
    r"\b(?:trước đó|trước đây|trước buổi|trước ca|đầu ngày hôm đó|cùng ngày|"
    r"sáng cùng ngày|buổi sáng cùng ngày|chiều cùng ngày|buổi chiều cùng ngày|"
    r"ban ngày trước đó|sáng đó|chiều đó|chiều hôm đó|sáng hôm đó|bữa đó)\b"
)
OTHER_DAY = re.compile(
    r"\b(?:hôm qua|tối qua|đêm qua|hôm kia|hôm trước|ngày trước|bữa trước|"
    r"tuần trước|tháng trước|năm trước|năm ngoái|ngày khác|đợt trước)\b"
)
SAME_DAY_HINT = re.compile(
    r"\b(?:cùng ngày|trong ngày|ngày hôm đó|đầu ngày hôm đó|sáng nay|chiều nay|"
    r"tối nay|trước đó)\b"
)
HYPOTHETICAL = re.compile(
    r"\b(?:nếu|giả sử|giả định|nếu như|với điều kiện)\b"
)
UNCERTAIN = re.compile(
    r"\b(?:có thể|có lẽ|chắc là|chắc có|hình như|không rõ|chưa rõ|"
    r"không biết|chưa biết|chưa xác định|không nhớ|chưa nhớ|không chắc|"
    r"chưa chắc|phân vân)\b"
)
QUESTION_TAIL = re.compile(
    r"\b(?:phải\s+)?(?:không|chưa|đúng\s+không|phải\s+không)\s*$"
)

CUES = (
    (
        "morning",
        re.compile(
            r"(?<!tăng )\b(?:buổi sáng|sáng nay|sáng sớm|ca sáng|sáng cùng ngày|"
            r"sáng đó|sáng hôm đó)\b"
        ),
    ),
    (
        "afternoon",
        re.compile(
            r"(?<!tăng )\b(?:buổi chiều|chiều nay|ca chiều|chiều cùng ngày|"
            r"chiều đó|chiều hôm đó)\b|(?<!dài )\bchiều\b(?!\s*dài)"
        ),
    ),
    (
        "daytime",
        re.compile(r"(?<!tăng )\b(?:ban ngày|giờ hành chính|ca ngày)\b"),
    ),
    (
        "night",
        re.compile(
            r"(?<!tăng )\b(?:ban đêm|ca đêm|buổi đêm|buổi tối|tối nay|tối qua|đêm qua)\b|"
            r"\b(?:tăng ca đêm|tăng ca ban đêm|làm thêm ban đêm|làm đêm)\b"
        ),
    ),
)

RATE = re.compile(
    r"(?<![\d.,-])(\d{1,3}(?:[ .]\d{3})+|\d+)\s*(?:đồng|đ|vnd|vnđ|₫)\s*"
    r"(?:/|mỗi|một)\s*giờ\b"
)
HOURS_AFTER = re.compile(
    r"\b(?:tăng ca|làm thêm(?:\s+giờ)?|ot)\s+(\d+(?:[.,]\d+)?)\s*(?:giờ|h)\b"
)
HOURS_BEFORE = re.compile(
    r"(?<![\d.,/-])(\d+(?:[.,]\d+)?)\s*(?:giờ|h)\s+(?:tăng ca|làm thêm(?:\s+giờ)?|ot)\b"
)
HOURS_ONLY = re.compile(r"(?<![\d.,/-])(\d+(?:[.,]\d+)?)\s*(?:giờ|h)\b")
DAY_TYPES = {
    "ngày làm việc bình thường": "ordinary",
    "ngày thường": "ordinary",
    "ngày nghỉ hằng tuần": "weekly_rest",
    "ngày nghỉ hàng tuần": "weekly_rest",
    "ngày nghỉ tuần": "weekly_rest",
    "ngày lễ": "holiday",
}
DAYS_PATTERN = re.compile(
    "|".join(re.escape(key) for key in sorted(DAY_TYPES, key=len, reverse=True))
)

AMOUNT = re.compile(
    r"(\d{1,3}(?:[ .]\d{3})+|\d+(?:[.,]\d+)?)\s*"
    r"(triệu|tr|nghìn|ngàn|k|vnd|vnđ|đồng|đ|₫)(?!\w)"
)
LEAVE_MONTHS = re.compile(
    r"\b(?:làm(?: việc)?(?: được| đủ)?|được tính|nguồn|phép năm)\s*(\d{1,2})\s*tháng\b"
)
EXPLICIT_MONTHS = re.compile(
    r"\b(?:số tháng(?: làm việc| được tính)?|credited_months|thời gian làm việc)\s*"
    r"(?:là|bằng|:)?\s*(\d{1,2})\s*tháng\b"
)
FULL_YEAR = re.compile(
    r"\b(?:đủ cả năm|đủ năm|trọn năm|trọn 12 tháng|đủ 12 tháng|cả năm nay|"
    r"trọn một năm|đủ một năm|12 tháng của năm)\b"
)
YEARS_COMPLETED = re.compile(
    r"\b(?:thâm niên(?:\s+liên tục)?(?:\s+tại[^,.]+)?\s*(?:là|được)?\s*(\d+)\s*năm(?:\s*tròn)?|"
    r"làm(?: việc)?(?:\s+liên tục)?(?:\s+đủ)?\s*(\d+)\s*năm(?:\s+tròn)?|"
    r"đủ\s*(\d+)\s*năm(?:\s+tròn)?(?:\s+làm việc)?|"
    r"(\d+)\s*năm\s*(?:tròn|làm việc|liên tục))\b"
)
SENIORITY_DAYS = re.compile(
    r"\b(?:thâm niên|tăng thêm|thêm)\s*(?:là|được)?\s*(\d{1,2})\s*ngày\b"
)
CATEGORY_SPECIAL_NEG = re.compile(
    r"\b(?:không|chưa|chẳng)\s*(?:phải|thuộc|nằm trong)?\s*"
    r"(?:nhóm|loại|diện)?\s*đặc biệt(?:\s+nặng nhọc)?\b"
)
CATEGORY_SPECIAL = re.compile(
    r"\b(?:đặc biệt nặng nhọc(?:,\s*độc hại(?:,\s*nguy hiểm)?)?|"
    r"nặng nhọc,\s*độc hại,\s*nguy hiểm\s+đặc biệt)\b"
)
CATEGORY_HAZARD = re.compile(
    r"\b(?:nặng nhọc(?:,\s*độc hại(?:,\s*nguy hiểm)?)?|"
    r"độc hại,\s*nguy hiểm)\b"
)
CATEGORY_NORMAL = re.compile(
    r"\b(?:điều kiện bình thường|công việc bình thường|làm việc bình thường|"
    r"lao động bình thường)\b"
)
CATEGORY_MINOR_DISABLED = re.compile(
    r"\b(?:chưa thành niên|người khuyết tật|lao động là người khuyết tật)\b"
)
SEVERANCE_NEGATIVE = re.compile(
    r"\b(?:không|chẳng|chưa)\s+đủ\s+(?:điều kiện|tiêu chuẩn)\b"
)
SEVERANCE_ELIGIBLE = re.compile(
    r"\b(?:tôi\s+)?(?:đã\s+|được\s+)?đủ\s+(?:điều kiện|tiêu chuẩn)\b"
)
NET_MONTHS = re.compile(
    r"\b(?:thời gian\s+)?(?:để\s+)?tính trợ cấp(?:\s+thôi việc)?"
    r"(?:\s+là|\s+được tính là|\s+còn|\s*:)?\s*"
    r"(?:(\d+)\s*năm(?:\s*(\d+)\s*tháng)?|(\d+)\s*tháng)\b"
)
AVERAGE_SALARY = re.compile(
    r"\b(?:tiền\s+)?lương\s+bình\s+quân(?:\s+của)?(?:\s+06|\s+6)?\s*tháng"
    r"(?:\s+liền kề)?(?:\s+theo hợp đồng lao động)?"
    r"(?:\s+của tôi|\s+tôi)?\s*(?:là|bằng|:)?\s*"
)
ADDRESS = re.compile(r"\b(?:địa chỉ|email|số điện thoại)\b", re.I)
RELATION_WORDS = re.compile(r"\b(?:của tôi|tôi|mình|em)\b")


@dataclass(frozen=True)
class Observation:
    name: str
    value: object
    start: int
    stop: int
    ambiguous: bool = False


@dataclass(frozen=True)
class OvertimeExtraction:
    observations: tuple[Observation, ...] = ()
    prior_present: bool = False
    prior_value: bool | None = None
    prior_status: str = "none"
    prior_spans: tuple[tuple[int, int], ...] = ()
    spans: tuple[tuple[int, int], ...] = ()
    ambiguous: frozenset[str] = field(default_factory=frozenset)
    current_negation: bool = False
    current_positive_cues: frozenset[str] = frozenset()
    current_negative_cues: frozenset[str] = frozenset()


@dataclass(frozen=True)
class _Event:
    prior: bool
    value: bool | None
    reason: str
    cues: tuple[str, ...]
    same_day: bool
    negated: bool
    start: int
    stop: int


def _sentences(text):
    for match in SENTENCE.finditer(text):
        stop = match.end()
        terminal = ""
        while stop < len(text) and text[stop] in ".;!?":
            terminal = text[stop]
            stop += 1
        yield match.start(), stop, match.group(0), terminal


def _segments(text, start, stop):
    position = start
    result = []
    for match in SEGMENT_DELIMITER.finditer(text, start, stop):
        if match.start() > position:
            result.append((position, match.start()))
        position = match.end()
    if position < stop:
        result.append((position, stop))
    return result


def _cues(text, start, stop):
    found = []
    for kind, pattern in CUES:
        for match in pattern.finditer(text, start, stop):
            found.append((match.start(), match.end(), kind))
    # Prefer the longest non-overlapping cue at the same location.
    found.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    kept = []
    for start_, stop_, kind in found:
        if any(start_ < old_stop and stop_ > old_start for old_start, old_stop, _ in kept):
            continue
        kept.append((start_, stop_, kind))
    return kept


def _action_prefix(text, low, start):
    return text[max(low, start - 60) : start]


def _negative_prefix(text, low, start):
    prefix = _action_prefix(text, low, start)
    # A negation belongs to this action only when it starts in the same clause
    # after any preceding action/time cue boundary.
    return bool(NEGATION.search(prefix))


def extract_overtime(text: str, *, context: bool = False) -> OvertimeExtraction:
    """Extract prior-daytime status and current explicit overtime facts.

    context=True is used only inside an established overtime calculation turn so
    short follow-ups such as "4 giờ", "ca đêm" or "60.000 đồng/giờ" are still
    bound to the current event without requiring the verb "tăng ca".
    """
    if not isinstance(text, str):
        raise ValueError("Expected text")
    text = " ".join(text.casefold().split())

    prior_spans = []
    prior_events = []
    current_events = []
    prior_present = False

    for sentence_start, sentence_stop, sentence, terminal in _sentences(text):
        action_matches = list(OVERTIME_ACTION.finditer(text, sentence_start, sentence_stop))
        cue_matches = _cues(text, sentence_start, sentence_stop)
        prior_match = PRIOR_MARKER.search(sentence)
        other_day = bool(OTHER_DAY.search(sentence))
        same_day_hint = bool(SAME_DAY_HINT.search(sentence))
        same_day = not (other_day and not same_day_hint)
        if other_day and same_day_hint:
            # Contradictory same-day / other-day wording is not treated as same-day.
            same_day = False
        uncertain = bool(UNCERTAIN.search(sentence))
        hypothetical = bool(HYPOTHETICAL.search(sentence))
        question = terminal == "?" or (
            terminal == "" and bool(QUESTION_TAIL.search(sentence.strip()))
        )

        if prior_match:
            segments = _segments(text, sentence_start, sentence_stop)
            containing = next(
                (
                    index
                    for index, (s, e) in enumerate(segments)
                    if s <= sentence_start + prior_match.start() < e
                ),
                len(segments) - 1,
            )
            prior_start = segments[containing][0] if segments else sentence_start
            prior_stop = sentence_stop
            prior_spans.append((prior_start, prior_stop))
            prior_cut = prior_start
        else:
            prior_cut = sentence_stop

        sentence_correction = CORRECTION.search(sentence)
        sentence_correction_start = (
            sentence_start + sentence_correction.start()
            if sentence_correction
            else None
        )

        if not action_matches:
            if prior_match:
                # The user may answer with a terse contrasting clause after a
                # prior marker, e.g. "trước đó sáng làm thêm, chiều thì không".
                if sentence_correction_start is not None:
                    pass
                else:
                    segments = _segments(text, sentence_start, sentence_stop)
                    for seg_start, seg_stop in segments:
                        if seg_start < prior_cut:
                            continue
                        seg_text = text[seg_start:seg_stop]
                        if not NEGATION.search(seg_text):
                            continue
                        seg_cues = [
                            kind
                            for cue_start, cue_stop, kind in cue_matches
                            if seg_start <= cue_start < seg_stop
                        ]
                        if not seg_cues:
                            continue
                        prior_present = True
                        value, reason = (None, "question") if question else (None, "hypothetical") if hypothetical else (None, "uncertain") if uncertain else (False, "definite")
                        prior_events.append(
                            _Event(
                                True,
                                value,
                                reason,
                                tuple(dict.fromkeys(seg_cues)),
                                same_day,
                                True,
                                seg_start,
                                seg_stop,
                            )
                        )
                continue
            if not context:
                continue
            for cue_start, cue_stop, kind in cue_matches:
                local_start = sentence_start
                for delimiter in SEGMENT_DELIMITER.finditer(text, sentence_start, cue_start):
                    local_start = delimiter.end()
                negated = bool(
                    NEGATION.search(text[max(local_start, cue_start - 40) : cue_start])
                )
                value = (
                    None
                    if question or hypothetical or uncertain
                    else not negated
                )
                reason = (
                    "question"
                    if question
                    else "hypothetical"
                    if hypothetical
                    else "uncertain"
                    if uncertain
                    else "definite"
                )
                current_events.append(
                    _Event(
                        False,
                        value,
                        reason,
                        (kind,),
                        same_day,
                        negated,
                        cue_start,
                        cue_stop,
                    )
                )
            continue

        # Assign each time-of-day cue to the nearest action in the same sentence.
        assignments = {index: [] for index in range(len(action_matches))}
        for cue_start, cue_stop, kind in cue_matches:
            best = None
            for index, action in enumerate(action_matches):
                if cue_stop <= action.start():
                    distance = action.start() - cue_stop
                elif cue_start >= action.end():
                    distance = cue_start - action.end()
                else:
                    distance = 0
                if best is None or distance < best[0]:
                    best = (distance, index)
            if best is not None:
                assignments[best[1]].append(kind)

        for index, action in enumerate(action_matches):
            low = sentence_start if index == 0 else action_matches[index - 1].end()
            negated = _negative_prefix(text, low, action.start())
            is_prior = action.start() >= prior_cut
            if is_prior:
                prior_present = True
                if (
                    sentence_correction_start is not None
                    and action.start() < sentence_correction_start
                ):
                    continue
                if question:
                    value, reason = None, "question"
                elif hypothetical:
                    value, reason = None, "hypothetical"
                elif uncertain:
                    value, reason = None, "uncertain"
                else:
                    value, reason = (not negated), "definite"
                prior_events.append(
                    _Event(
                        True,
                        value,
                        reason,
                        tuple(dict.fromkeys(assignments[index])),
                        same_day,
                        negated,
                        action.start(),
                        action.end(),
                    )
                )
            else:
                if (
                    sentence_correction_start is not None
                    and action.start() < sentence_correction_start
                ):
                    continue
                if question:
                    value = None
                elif hypothetical:
                    value = None
                elif uncertain:
                    value = None
                else:
                    value = not negated
                current_events.append(
                    _Event(
                        False,
                        value,
                        "question" if question else "hypothetical" if hypothetical else "uncertain" if uncertain else "definite",
                        tuple(dict.fromkeys(assignments[index])),
                        same_day,
                        negated,
                        action.start(),
                        action.end(),
                    )
                )

        if prior_match and sentence_correction_start is None:
            segments = _segments(text, sentence_start, sentence_stop)
            for seg_start, seg_stop in segments:
                if seg_start < prior_cut:
                    continue
                if any(seg_start <= action.start() < seg_stop for action in action_matches):
                    continue
                seg_text = text[seg_start:seg_stop]
                if not NEGATION.search(seg_text):
                    continue
                seg_cues = [
                    kind
                    for cue_start, cue_stop, kind in cue_matches
                    if seg_start <= cue_start < seg_stop
                ]
                if not seg_cues:
                    continue
                value = None if question or hypothetical or uncertain else False
                prior_present = True
                prior_events.append(
                    _Event(
                        True,
                        value,
                        "question"
                        if question
                        else "hypothetical"
                        if hypothetical
                        else "uncertain"
                        if uncertain
                        else "definite",
                        tuple(dict.fromkeys(seg_cues)),
                        same_day,
                        True,
                        seg_start,
                        seg_stop,
                    )
                )

    # Combine prior same-day daytime evidence.
    prior_value = None
    prior_status = "none"
    if prior_present:
        if not prior_events:
            prior_status = "unclear"
        else:
            other_day_events = [event for event in prior_events if not event.same_day]
            same_day_events = [event for event in prior_events if event.same_day]
            if not same_day_events:
                prior_status = "other_day"
            else:
                sub_true = sub_false = False
                generic_true = generic_false = False
                uncertain_reason = None
                night_only = False
                for event in same_day_events:
                    daytime_kinds = [
                        kind
                        for kind in event.cues
                        if kind in {"morning", "afternoon", "daytime"}
                    ]
                    if event.value is None:
                        if daytime_kinds or not event.cues:
                            uncertain_reason = uncertain_reason or event.reason
                        elif "night" in event.cues:
                            uncertain_reason = uncertain_reason or event.reason
                        continue
                    if daytime_kinds:
                        if event.value:
                            if "daytime" in daytime_kinds:
                                generic_true = True
                            if any(kind in {"morning", "afternoon"} for kind in daytime_kinds):
                                sub_true = True
                        else:
                            if "daytime" in daytime_kinds:
                                generic_false = True
                            if any(kind in {"morning", "afternoon"} for kind in daytime_kinds):
                                sub_false = True
                    elif "night" in event.cues:
                        # Night work alone says nothing about daytime work.
                        night_only = True
                    elif event.value:
                        # "Đã làm thêm ngày lễ cùng ngày" without a night cue is
                        # treated as daytime unless an explicit night cue says otherwise.
                        generic_true = True
                    else:
                        generic_false = True
                if uncertain_reason:
                    prior_value, prior_status = None, uncertain_reason
                elif generic_true and (generic_false or sub_false):
                    prior_value, prior_status = None, "conflict"
                elif generic_false and sub_true:
                    prior_value, prior_status = None, "conflict"
                elif generic_true:
                    prior_value, prior_status = True, "true"
                elif generic_false:
                    prior_value, prior_status = False, "false"
                elif sub_true:
                    prior_value, prior_status = True, "true"
                elif sub_false:
                    prior_value, prior_status = False, "false"
                elif night_only or other_day_events:
                    prior_value, prior_status = None, "night_only"
                else:
                    prior_value, prior_status = None, "unclear"

    observations = []
    ambiguous = set()
    spans = list(prior_spans)

    def in_prior(start, stop):
        return any(start < e and stop > s for s, e in prior_spans)

    # Current rates (never use a prior-event rate to override the current one).
    amounts = [
        match
        for match in RATE.finditer(text)
        if not in_prior(match.start(), match.end())
    ]
    if amounts:
        values = []
        for match in amounts:
            value = parse_bounded_decimal(re.sub(r"[ .]", "", match.group(1)))
            values.append(value)
            observations.append(Observation("hourly_wage", value, match.start(), match.end()))
            spans.append((match.start(), match.end()))
        if len({value for value in values}) > 1 or any(value is None for value in values):
            ambiguous.add("hourly_wage")

    # Current hours.
    hour_matches = []
    for match in HOURS_AFTER.finditer(text):
        if not in_prior(match.start(), match.end()):
            hour_matches.append((match.start(1), match.end(), match.group(1)))
    for match in HOURS_BEFORE.finditer(text):
        if not in_prior(match.start(), match.end()):
            hour_matches.append((match.start(1), match.end(1), match.group(1)))
    if context:
        for match in HOURS_ONLY.finditer(text):
            if in_prior(match.start(), match.end()):
                continue
            if any(
                match.start() < stop and match.end() > start
                for start, stop, _ in hour_matches
            ):
                continue
            hour_matches.append((match.start(1), match.end(1), match.group(1)))
    values = []
    for start, stop, raw in hour_matches:
        value = parse_bounded_decimal(raw.replace(",", "."))
        values.append(value)
        observations.append(Observation("hours", value, start, stop))
        spans.append((start, stop))
    if len({value for value in values}) > 1 or any(value is None for value in values):
        ambiguous.add("hours")

    # Current night/daytime polarity, scoped per event and excluding prior text.
    night_values = set()
    day_type_positive = set()
    day_type_negative = set()
    for event in current_events:
        if event.value is None:
            if any(kind == "night" for kind in event.cues):
                night_values.add(None)
            continue
        for kind in event.cues:
            if kind == "night":
                night_values.add(event.value)
            elif kind in {"morning", "afternoon", "daytime"}:
                night_values.add(not event.value)

    # Day-type cues are parsed separately so negation keeps the same fail-closed
    # behaviour as the original router.
    for match in DAYS_PATTERN.finditer(text):
        if in_prior(match.start(), match.end()):
            continue
        label = match.group(0)
        value = DAY_TYPES[label]
        low = max(0, match.start() - 40)
        # Keep the negation check inside the local clause.
        local_start = low
        for delimiter in SEGMENT_DELIMITER.finditer(text, low, match.start()):
            local_start = delimiter.end()
        negated = bool(
            re.search(r"\b(?:không|chẳng|chưa)\s+(?:phải\s+)?(?:là\s+)?$", text[local_start : match.start()].strip())
        )
        if negated:
            day_type_negative.add(value)
            observations.append(Observation("day_type", None, match.start(), match.end(), True))
        else:
            day_type_positive.add(value)
            observations.append(Observation("day_type", value, match.start(), match.end()))
        spans.append((match.start(), match.end()))

    if night_values:
        if len(night_values) > 1 or None in night_values:
            ambiguous.add("night")
            night_value = None
        else:
            night_value = next(iter(night_values))
        # Preserve the cue spans for dialogue intent cleaning.
        for match in [
            item
            for _, pattern in CUES
            for item in pattern.finditer(text)
            if not in_prior(item.start(), item.end())
        ]:
            observations.append(Observation("night", night_value, match.start(), match.end()))
            spans.append((match.start(), match.end()))

    if day_type_negative:
        ambiguous.add("day_type")
    if day_type_positive and day_type_negative:
        ambiguous.add("day_type")

    # Current negation that conflicts with the requested (positive) overtime.
    positive_cues = set()
    negative_cues = set()
    general_negative = False
    for event in current_events:
        if event.value is False:
            if not event.cues:
                general_negative = True
            else:
                negative_cues.update(event.cues)
        elif event.value is True:
            positive_cues.update(event.cues)
    current_negation = general_negative or bool(positive_cues & negative_cues)
    if general_negative:
        # General "Tôi không làm thêm giờ" also contradicts a calculation request
        # even when the base question states the hours in the same sentence.
        current_negation = True

    return OvertimeExtraction(
        observations=tuple(observations),
        prior_present=prior_present,
        prior_value=prior_value,
        prior_status=prior_status,
        prior_spans=tuple(prior_spans),
        spans=tuple(sorted(set(spans))),
        ambiguous=frozenset(ambiguous),
        current_negation=current_negation,
        current_positive_cues=frozenset(positive_cues),
        current_negative_cues=frozenset(negative_cues),
    )


def merge_observations(facts, extraction: OvertimeExtraction):
    from dataclasses import replace

    updates = {}
    by_name = {}
    for observation in extraction.observations:
        by_name.setdefault(observation.name, []).append(observation)
    for name, items in by_name.items():
        values = {item.value for item in items}
        if len(values) > 1 or name in extraction.ambiguous or any(
            item.ambiguous for item in items
        ):
            updates[name] = None
        else:
            value = next(iter(values))
            if name in {"hours", "hourly_wage"} and (
                value is None or value <= 0
            ):
                updates[name] = None
            elif getattr(facts, name) not in (None, value):
                updates[name] = None
            else:
                updates[name] = value
    if extraction.prior_present:
        updates["prior_daytime_overtime"] = extraction.prior_value
    return replace(facts, **updates)


def find_prior_daytime(text):
    extraction = extract_overtime(text)
    if not extraction.prior_present:
        return []
    value = extraction.prior_value
    spans = extraction.prior_spans or ((0, len(text)),)
    return [(value, start, stop) for start, stop in spans]


def overtime_negation(text):
    return extract_overtime(text).current_negation


def _amount_value(match):
    raw_number, unit = match.group(1), match.group(2).casefold()
    factor = {
        "tr": 1000000,
        "triệu": 1000000,
        "k": 1000,
        "nghìn": 1000,
        "ngàn": 1000,
    }.get(unit, 1)
    if factor == 1:
        if not re.fullmatch(r"\d+|\d{1,3}(?:[ .]\d{3})+", raw_number):
            return None
        raw_number = re.sub(r"[ .]", "", raw_number)
    elif " " in raw_number or re.search(r"[.,]\d{3,}$", raw_number):
        return None
    try:
        value = Decimal(raw_number.replace(",", ".")) * factor
    except ArithmeticError:
        return None
    if not bounded_positive_decimal(value) or value >= 10**MAX_DECIMAL_DIGITS:
        return None
    return int(value) if value > 0 and value == int(value) else None


@dataclass(frozen=True)
class LeaveExtraction:
    observations: tuple[Observation, ...] = ()
    spans: tuple[tuple[int, int], ...] = ()
    ambiguous: frozenset[str] = field(default_factory=frozenset)
    context: dict = field(default_factory=dict)


def extract_annual_leave(text: str) -> LeaveExtraction:
    text = " ".join(text.casefold().split())
    observations = []
    spans = []
    ambiguous = set()
    context = {}

    if FULL_YEAR.search(text) or re.search(r"\btrọn\s+12\s+tháng\b", text):
        observations.append(
            Observation("credited_months", 12, FULL_YEAR.search(text).start() if FULL_YEAR.search(text) else 0, FULL_YEAR.search(text).end() if FULL_YEAR.search(text) else 0)
        )
        match = FULL_YEAR.search(text) or re.search(r"\btrọn\s+12\s+tháng\b", text)
        spans.append((match.start(), match.end()))
    else:
        months = None
        for pattern in (EXPLICIT_MONTHS, LEAVE_MONTHS):
            match = pattern.search(text)
            if match:
                months = int(match.group(1))
                spans.append((match.start(), match.end()))
                break
        if months is not None:
            if 1 <= months <= 12:
                observations.append(
                    Observation("credited_months", months, spans[-1][0], spans[-1][1])
                )
            else:
                ambiguous.add("credited_months")
                observations.append(
                    Observation("credited_months", None, spans[-1][0], spans[-1][1], True)
                )
        else:
            match = re.search(r"\b(\d{1,2})\s*tháng\b", text)
            if match and re.search(r"\b(?:làm|phép|tính)\b", text[max(0, match.start() - 30) : match.end() + 20]):
                months = int(match.group(1))
                if 1 <= months <= 12:
                    observations.append(
                        Observation("credited_months", months, match.start(), match.end())
                    )
                    spans.append((match.start(), match.end()))
                else:
                    ambiguous.add("credited_months")

    # Category: negative "không đặc biệt" does not negate hazardous classification.
    special_neg = CATEGORY_SPECIAL_NEG.search(text)
    special = [m for m in CATEGORY_SPECIAL.finditer(text)]
    special_pos = []
    for match in special:
        if special_neg and special_neg.start() <= match.start() < special_neg.end():
            continue
        # "không thuộc nhóm đặc biệt" appears separately; exclude overlapping negative cue.
        if special_neg and any(
            abs(match.start() - special_neg.end()) <= 2 for _ in (0,)
        ):
            continue
        special_pos.append(match)
    hazard = [
        m
        for m in CATEGORY_HAZARD.finditer(text)
        if not any(m.start() < sp.end() and m.end() > sp.start() for sp in special_pos)
    ]
    # Remove hazard matches wholly inside a negative special phrase.
    hazard = [
        m
        for m in hazard
        if not (special_neg and m.start() >= special_neg.start() and m.end() <= special_neg.end())
    ]
    if special_pos:
        observations.append(
            Observation("category", "especially_hazardous", special_pos[0].start(), special_pos[0].end())
        )
        spans.append((special_pos[0].start(), special_pos[0].end()))
    elif hazard:
        observations.append(
            Observation("category", "hazardous", hazard[0].start(), hazard[0].end())
        )
        spans.append((hazard[0].start(), hazard[0].end()))
    else:
        match = CATEGORY_MINOR_DISABLED.search(text)
        if match:
            observations.append(
                Observation(
                    "category",
                    "minor_or_disabled",
                    match.start(),
                    match.end(),
                )
            )
            spans.append((match.start(), match.end()))
        else:
            match = CATEGORY_NORMAL.search(text)
            if match:
                observations.append(
                    Observation("category", "normal", match.start(), match.end())
                )
                spans.append((match.start(), match.end()))

    # Completed years and/or explicit extra seniority days.
    years = YEARS_COMPLETED.search(text)
    if years:
        raw = next(value for value in years.groups() if value is not None)
        observations.append(
            Observation("completed_years", int(raw), years.start(), years.end())
        )
        spans.append((years.start(), years.end()))
    days = SENIORITY_DAYS.search(text)
    if days:
        observations.append(
            Observation("seniority_days", int(days.group(1)), days.start(), days.end())
        )
        spans.append((days.start(), days.end()))

    context["text"] = text
    return LeaveExtraction(
        observations=tuple(observations),
        spans=tuple(sorted(set(spans))),
        ambiguous=frozenset(ambiguous),
        context=context,
    )


def extract_severance(text: str) -> LeaveExtraction:
    text = " ".join(text.casefold().split())
    observations = []
    spans = []
    ambiguous = set()

    neg = SEVERANCE_NEGATIVE.search(text)
    eligible = SEVERANCE_ELIGIBLE.search(text)
    if neg:
        observations.append(
            Observation("eligible", False, neg.start(), neg.end())
        )
        spans.append((neg.start(), neg.end()))
    elif eligible:
        observations.append(
            Observation("eligible", True, eligible.start(), eligible.end())
        )
        spans.append((eligible.start(), eligible.end()))

    net = NET_MONTHS.search(text)
    if net:
        if net.group(1) is not None:
            months = int(net.group(1)) * 12 + int(net.group(2) or 0)
        else:
            months = int(net.group(3))
        observations.append(
            Observation("net_months", months, net.start(), net.end())
        )
        spans.append((net.start(), net.end()))

    average = AVERAGE_SALARY.search(text)
    if average:
        amount = AMOUNT.search(text, average.end())
        if amount and amount.start() - average.end() <= 30:
            value = _amount_value(amount)
            observations.append(
                Observation(
                    "average_salary_6_months",
                    Decimal(value) if value is not None else None,
                    average.start(),
                    amount.end(),
                )
            )
            spans.append((average.start(), amount.end()))
            if value is None:
                ambiguous.add("average_salary_6_months")
    return LeaveExtraction(
        observations=tuple(observations),
        spans=tuple(sorted(set(spans))),
        ambiguous=frozenset(ambiguous),
    )


def merge_leave_observations(facts, extraction: LeaveExtraction):
    from dataclasses import replace

    updates = {}
    by_name = {}
    for observation in extraction.observations:
        by_name.setdefault(observation.name, []).append(observation)
    for name, items in by_name.items():
        values = {item.value for item in items}
        if len(values) > 1 or name in extraction.ambiguous or any(
            item.ambiguous for item in items
        ):
            updates[name] = None
        else:
            value = next(iter(values))
            if value is None:
                updates[name] = None
            elif getattr(facts, name) not in (None, value):
                updates[name] = None
            else:
                updates[name] = value
    return replace(facts, **updates)
