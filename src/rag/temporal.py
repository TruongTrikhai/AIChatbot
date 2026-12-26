"""Resolve user events separately from query time and version validity.

Events and coverage include their last day. A legal version excludes valid_to.
Only a trusted caller can supply an independently determined applicable_date.
"""

from dataclasses import dataclass
from datetime import date, timedelta
import re

from src.rag.bm25 import DOCUMENT
from src.rag.query_rewriter import FULL_DATE, normalize

DAY = timedelta(days=1)
RELATIVE = {"hôm nay": 0, "hôm qua": -1, "hôm kia": -2, "ngày mai": 1}
TOKEN = re.compile(FULL_DATE.pattern + r"|\b(?:hôm nay|hôm qua|hôm kia|ngày mai)\b")
PARTIAL = re.compile(
    r"\b(?:hồi trước|trước đây|cách đây|năm trước|ngày trước|ngày xưa|"
    r"(?<!hằng )(?<!mỗi )tháng trước|"
    r"năm ngoái|năm sau|tháng sau|năm \d{4}|tháng \d{1,2}(?![\d.,]|\s*(?:triệu|nghìn|đồng|vnd))|"
    r"\d{1,2}/\d{4}|ngày \d+[/.-]\d+|\d{4}-\d{1,2}|(?:từ|đến|vào) (?:19|20)\d{2}|"
    r"\d{1,2}/\d{1,2}(?:/\d{2})?)\b"
)


@dataclass(frozen=True)
class Period:
    start: date
    end: date


@dataclass(frozen=True)
class Resolution:
    query_date: date
    event_date: date | None = None
    event_start: date | None = None
    event_end: date | None = None
    applicable_date: date | None = None
    periods: tuple[Period, ...] = ()
    reason: str = ""


def validate_dates(event_date, start, end, applicable_date):
    for value in (event_date, start, end, applicable_date):
        if value is not None and type(value) is not date:
            raise ValueError("Expected a calendar date")
    if event_date and (start or end):
        raise ValueError("Use an event day or an event interval")
    if start and end and end < start:
        raise ValueError("Reversed event interval")


def calendar_day(token, today):
    if token in RELATIVE:
        return today + timedelta(days=RELATIVE[token])
    parts = [int(x) for x in re.findall(r"\d+", token)]
    if not re.match(r"\d{4}-", token):
        parts.reverse()
    return date(*parts)


def periods(start, end, changes):
    cuts = sorted({x for x in changes if x and start < x <= end})
    return tuple(
        Period(a, b) for a, b in zip([start, *cuts], [*(x - DAY for x in cuts), end], strict=True)
    )


def resolve(
    text,
    query_date,
    *,
    event_date=None,
    event_start=None,
    event_end=None,
    applicable_date=None,
    changes=(),
):
    """Resolve a single point or an explicit inclusive range. Do not guess between events."""
    if type(query_date) is not date:
        raise ValueError("Expected a calendar query date")
    validate_dates(event_date, event_start, event_end, applicable_date)

    def result(reason, when=None, spans=()):
        return Resolution(query_date, event_date, event_start, event_end, when, spans, reason)

    if bool(event_start) != bool(event_end):
        return result("incomplete_event_interval")
    s = DOCUMENT.sub(" ", normalize(text))
    matches = list(TOKEN.finditer(s))
    try:
        dates = [calendar_day(m[0], query_date) for m in matches]
    except (ValueError, OverflowError):
        return result("invalid_event_date")

    if not any((applicable_date, event_date, event_start)):
        remaining = TOKEN.sub(" ", s)
        if PARTIAL.search(remaining):
            return result("missing_or_ambiguous_date")
        if len(matches) == 1 and re.search(r"\b(?:trước|sau) (?:ngày )?$", s[: matches[0].start()]):
            return result("missing_or_ambiguous_date")
        if len(matches) == 1 and re.match(
            r"\s*(?:đến|tới|→)\s*(?:hết )?(?:ngày )?(?:\d|khi nào|nay|$)", s[matches[0].end() :]
        ):
            event_start = dates[0]
            return result("incomplete_event_interval")
    if event_start is None and event_date is None:
        if len(dates) == 2 and re.fullmatch(
            r"\s*(?:(?:cho )?đến|tới|→|–|-)\s*(?:hết )?(?:ngày )?",
            s[matches[0].end() : matches[1].start()],
        ):
            if dates[1] < dates[0]:
                return result("invalid_event_interval")
            event_start, event_end = dates
        elif len(set(dates)) == 1:
            event_date = dates[0]
        elif dates and not applicable_date:
            return result("missing_or_ambiguous_date")
    elif not applicable_date and set(dates).difference({event_date, event_start, event_end}):
        return result("conflicting_event_dates")

    if event_start:
        windows = periods(event_start, event_end, changes)
        if len(windows) > 1:
            return result("multiple_effective_periods", spans=windows)
        if applicable_date and applicable_date != event_start:
            return result("conflicting_applicable_date", spans=windows)
        return result("event_interval", event_start, windows)
    if applicable_date:
        return result("confirmed_application", applicable_date)
    if event_date:
        return result("event_date", event_date)
    return result("query_date", query_date)


def coverage(manifest, topics, timing):
    """Require coverage of both ends of a continuous window independently per topic."""
    if timing.applicable_date is None:
        raise ValueError("Resolve the event before checking coverage")
    accepted, excluded = [], []
    for topic in topics:
        for day in (timing.applicable_date, timing.event_end):
            if day is None:
                continue
            ok, reason = manifest.check_topic_coverage(topic, day)
            if not ok:
                excluded.append((topic, reason))
                break
        else:
            accepted.append(topic)
    return tuple(accepted), tuple(excluded)
