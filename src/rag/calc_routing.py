"""From a routed question to a validated calculation, or to the question to ask back."""

from dataclasses import replace
import re

from src.rag import calc_inputs, calc_model
from src.rag.calculator import CalculatorRefusal
from src.rag.query_rewriter import normalize
from src.rag.router_checklist import ASKS_AMOUNT

KIND = dict(tinh_lam_them="overtime", tinh_phep_nam="annual_leave", tinh_thoi_viec="severance")


# The formula does not cover these stories, so a second reader must not get past them.
STOPS = frozenset(calc_inputs.OTHER_CASE) | {"hedged value", "leave context", "no overtime", "clock time", "category", "hourly_wage", "hours"}
# Words that name one calculation when the router did not pick any.
TOPIC = dict(
    tinh_lam_them=re.compile(r"\blàm thêm\b|\btăng ca\b"),
    tinh_phep_nam=re.compile(r"\bphép\b"),
    tinh_thoi_viec=re.compile(r"\bthôi việc\b|^(?!.*\btrợ cấp thất nghiệp\b)(?=.*\btrợ cấp\b).*\b(?:bhtn|bình quân)\b"),
)
ASKS_RULE = re.compile(
    r"\bphần trăm\b|%|\bhệ số\b|\btỷ lệ\b|\btỉ lệ\b|\bquy (?:tắc|định)\b|\bra sao\b|\bthế nào\b|\bnguyên tắc\b|"
    r"\bgiải thích\b|\bkhoản nào\b|\bcó (?:được )?tính\b"
)


def is_sum(text):
    """Whether a question that a calculation could answer is not only about the rule itself."""
    return bool(re.search(r"\d", calc_inputs._prepare(text)) or not ASKS_RULE.search(text))


def second(question, kind, first, read):
    """The local model's reading when the fixed phrasings do not match, else `first`.

    `read(question, kind)` returns the model's reply or None. The reply counts only when it gives
    every input and does not contradict a value that the fixed phrasings found.
    """
    if read is None or first.ready or first.doubt in STOPS:
        return first
    if not re.search(r"\d", calc_inputs._prepare(question)):
        return first
    try:
        facts = calc_model.facts(read(question, kind), question, kind)
    except (ValueError, TypeError):  # no reply, an unreadable one or a figure left over
        return first
    found = {k: v for k, v in vars(first.facts).items() if v is not None}
    if any(getattr(facts, k) not in (None, v) for k, v in found.items()):
        return first
    facts = replace(facts, **found)
    if calc_inputs.absent(kind, facts):
        return first
    return calc_inputs.Reading(facts)


def _known(question, kind, first, read):
    """How many inputs either reader found. Two or more mean that a sum is wanted."""
    try:
        facts = calc_model.facts(read(question, kind), question, kind)
    except (ValueError, TypeError):
        facts = first.facts
    return max(sum(v is not None for v in vars(f).values()) for f in (first.facts, facts))


def inputs(question, kind, rule, read=None):
    """The reading of one question, and its facts when both parsers allow a calculation."""
    reading = calc_inputs.read(question, kind)
    if not (reading.doubt is None and rule.action == "calculate" and rule.calculation == kind):
        reading = second(question, kind, reading, read)
    facts = reading.facts if reading.ready else None
    if rule.action == "calculate" and rule.calculation == kind:
        if facts is None and reading.doubt is None:
            facts = rule.facts
        elif facts is not None and any(
            None not in (a := getattr(facts, name), b := getattr(rule.facts, name)) and a != b
            for name in calc_inputs.LABELS
            if hasattr(facts, name)
        ):
            facts = None
    return reading, facts


def compute(question, want, day, today, rule, calculator):
    """Return the calculation and None, or None and the question to ask back.

    Two parsers read the inputs. The older one is used alone only when the question names no
    known kind; if both read a value differently, nothing is computed.
    """
    kind = KIND.get(want) or rule.calculation
    if kind is None:
        return None, "Bạn muốn tính tiền làm thêm, số ngày phép năm hay trợ cấp thôi việc?"
    reading, facts = inputs(question, kind, rule)
    if facts is None:
        return None, calc_inputs.ask(reading, kind)
    try:
        return calculator.calculate(kind, facts, day or today, query_date=today), None
    except CalculatorRefusal:
        return None, calc_inputs.ask(reading, kind)


def rescued(question, want, read=None):
    """Router item whose inputs are all stated, or whose stated case the formula excludes."""
    text = calc_inputs._prepare(question)
    wants = [want] if want in KIND else list(KIND)
    readings = {w: calc_inputs.read(question, KIND[w]) for w in wants}
    found = [w for w, r in readings.items() if r.ready]
    if want in KIND and not found and re.search(r"\d", question):
        reading = readings[want]
        stated = [v for v in vars(reading.facts).values() if v is not None]
        # "lương giờ 40k, làm thêm 3 tiếng ngày thường được bao nhiêu" still asks for an amount.
        asks = re.search(ASKS_AMOUNT, normalize(question)) and (len(stated) >= 2 or reading.doubt)
        if asks or reading.doubt in calc_inputs.OTHER_CASE:
            found.append(want)
    if not found and read and re.search(r"\d", text) and re.search(ASKS_AMOUNT + r"|nhiêu\b|\bbao nhieu\b", text) and not ASKS_RULE.search(text):
        named = [w for w in wants if TOPIC[w].search(text)]
        if len(named) == 1:
            kind, first = KIND[named[0]], readings[named[0]]
            if first.doubt in calc_inputs.OTHER_CASE or first.doubt not in STOPS and _known(question, kind, first, read) > 1:
                found = named
    return found[0] if len(found) == 1 else None


def decide(question, want, action, day, today, rule, calculator, missing):
    """Final action, calculation and text for a question that may be a calculation.

    Added after the locked score. The router's word list for facts is coarser than the
    reader ("hai tiếng", "khuyết tật"), so a missing input is only reported if the reader
    also lacks it. An unclear event date still asks back.

    `rescued` was added after the second locked score: the router sends some calculations to
    a plain answer because its cue words miss "mùng 2 Tết" or text without accents.
    """
    if action == "answer":
        found = rescued(question, want)
        want, action = (found, "calculate") if found else (want, action)
    if action != "calculate" and not (
        action == "clarify" and want in KIND and "event_date" not in missing
    ):
        return action, None, None
    result, asked = compute(question, want, day, today, rule, calculator)
    if result is None:
        return "clarify", None, asked
    return "calculate", result, "\n".join([result.explanation, *result.notes])


def settle(*args):
    """Final action and text for a question that may be a calculation."""
    action, _, text = decide(*args)
    return action, text
