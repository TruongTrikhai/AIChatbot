"""Router used by `Baseline` when a local model is available.

Two short constrained model calls read the question. Fixed code picks the action, checks the
missing facts and reads calculator inputs. The rule router still resolves topics, exact
lookups and typed dates, and takes over when the model is unavailable or replies badly.
"""

from collections import OrderedDict
from dataclasses import fields, replace
from datetime import date
import logging
import re
from threading import Lock
import unicodedata

from src.rag import calc_inputs, calc_routing, router_checklist, router_slots, temporal
from src.rag.query_rewriter import normalize
from src.rag.query_router import RULES, Facts, QueryRouter

LOG = logging.getLogger(__name__)
SLOT_TOKENS, WANT_TOKENS = 192, 24
CACHE = 256
# Checklist facts under the names that conversations store.
NAMES = {
    "region": ("work_region",),
    "job_level": ("worker_group",),
    "birth_date": ("birth_month", "birth_year", "sex"),
    "insurance_time": ("insurance_duration",),
    "ground": ("termination_ground",),
    "transfer_days": ("transfer_reason", "transfer_workdays"),
    "leave_months": ("credited_months",),
    "leave_conditions": ("category",),
    "seniority": ("completed_years",),
    "service_years": ("net_months",),
    "average_wage": ("average_salary_6_months",),
    "prior_overtime": ("prior_daytime_overtime",),
}
TYPED = {f.name for f in fields(Facts)}


def _names(missing):
    return tuple(dict.fromkeys(n for m in missing for n in NAMES.get(m, (m,))))


def _inputs(kind):
    extra = dict(overtime=("prior_daytime_overtime",), annual_leave=("completed_years",))
    return RULES[kind] + extra.get(kind, ())


def _absent(kind, facts):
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


LINE = re.compile(
    r"(lao_dong|khac)\|"
    r"(contract_probation|wage_overtime|leave|termination|social_insurance|unemployment_insurance|none)\|"
    r"(hien_tai|qua_khu_khong_ro|[12]\d{3}(?:-\d\d(?:-\d\d)?)?)\|"
    r"(quy_dinh|ca_nhan|tinh_toan|tai_lieu_rieng|phan_xu)\|([^|\n]{2,60})"
)


def _slots(line):
    """The five values of the first reply. The grammar is not trusted to have been applied."""
    match = LINE.fullmatch(line.strip()) if isinstance(line, str) else None
    if match is None:
        raise ValueError("Unknown slot value")
    slots = dict(zip(router_slots.KEYS, match.groups(), strict=True))
    if slots["thoi_diem"][:1].isdigit():
        parts = [int(x) for x in slots["thoi_diem"].split("-")]
        date(*(parts + [1, 1])[:3])  # raises ValueError for an impossible day
    return slots


# A dated or past fact that is not the event: hiring, birth, signing.
BACKGROUND = re.compile(
    r"\b(?:sinh|vào làm|bắt đầu|nhận việc|ký|làm việc|làm|đóng)\b[^,;.?!\d]{0,25}$"
)
STARTED = re.compile(r"\s*,?\s*(?:tôi|mình|em) (?:đã |mới )?(?:vào làm|vào|làm|ký|nhận việc)\b")
PAST_YEAR = re.compile(r"\bnăm ((?:19|20)\d\d)\b|\b\d{1,2}/((?:19|20)\d\d)\b")


def _stated_day(text, today, changes):
    """Day of the event written in the question. `None` without one, `False` if unclear."""
    clean = temporal.DOCUMENT.sub(" ", normalize(text))
    clean = re.sub(r"\b(?:bộ luật|luật|nghị định|thông tư)\b[^,.?;]*?\b\d{4}\b", " ", clean)
    found = list(temporal.TOKEN.finditer(clean))
    if found:
        timing = temporal.resolve(text, today, changes=changes)
        if timing.reason == "event_interval":
            return timing.applicable_date
        events = {
            m[0] for m in found
            if not (BACKGROUND.search(clean[: m.start()]) or STARTED.match(clean[m.end() :]))
        }
        if len(events) != 1:
            return False if events else None
        try:
            return temporal.calendar_day(events.pop(), today)
        except (ValueError, OverflowError):
            return False
    if any(
        int(m[1] or m[2]) < today.year and not BACKGROUND.search(clean[: m.start()])
        for m in PAST_YEAR.finditer(clean)
    ):
        return None if re.search(r"\b(?:nay|hiện|bây giờ)\b", clean) else False
    return None


# Matched without accents. Someone has to weigh evidence or predict a ruling.
CONTESTED = re.compile(
    r"\b(?:ai|ben nao|ban nao|cai nao|to nao|phieu nao|ket qua nao)\b[^.?!]{0,20}\b(?:noi|dung|sai|that|thang|thua|gia)\b|"
    r"\bnoi (?:that|doi)\b|\bchung cu\b|\bbang chung\b|\bnhan chung\b|\blam chung\b|\bgiam dinh\b|"
    r"\bphan (?:xu|quyet|dinh)\b|\bket luan (?:giup|ho|gium|vu)\b|\b(?:xac dinh|quyet dinh|danh gia) (?:giup|ho|gium)\b|"
    r"\bgia (?:mao|chu ky)\b|\blam gia\b|\bcat ghep\b|\bbi sua\b|\btrai (?:nguoc|nhau)\b|\bmau thuan\b|\bphu nhan\b|"
    r"\b(?:khac|lech|chenh) nhau\b|\bkhang dinh\b|\bkhai\b(?! bao)|\b(?:toa|tham phan)\b[^.?!]{0,30}\bxu\b|"
    r"\b(?:thang|thua) (?:kien|vu)\b|\bco thang\b|\bchac thang\b"
)
OPTIONS = re.compile(r"\b(?:lam gi|lam sao|lam the nao|doi ai|o dau|khieu nai)\b")
# The law on such documents, not what one of them says.
ABOUT_DOCUMENTS = re.compile(
    r"\bđăng ký\b|\bthủ tục\b|\bgiấy tờ\b|\bnội dung (?:chủ yếu|bắt buộc)\b|"
    r"\bphải (?:ghi|có|lập|đăng ký|gửi|nộp|công khai|niêm yết)\b"
)


OWN_DOCUMENT = re.compile(
    r"\b(?:của|công ty|bên|xưởng|nhà máy|quán|cơ quan|chỗ|đơn vị) (?:tôi|em|mình|tụi|chúng)\b|\bnội bộ\b"
)


def _plain(text):
    text = unicodedata.normalize("NFD", normalize(text)).replace("đ", "d")
    return "".join(c for c in text if not unicodedata.combining(c))


def _reconcile(slots, want, question):
    """Undo a refusal that only one of the two readings supports."""
    text = normalize(question)
    if slots["loai"] == "phan_xu" and not CONTESTED.search(_plain(question)):
        if want == "khac" or want == "chung_cu" and OPTIONS.search(_plain(question)):
            return slots | dict(loai="quy_dinh"), "khac"
    if want == "tai_lieu" and slots["loai"] == "tai_lieu_rieng":
        own = OWN_DOCUMENT.search(text) or router_checklist.DOCUMENT_ABSENT.search(text)
        if ABOUT_DOCUMENTS.search(text) and not own:
            return slots | dict(loai="quy_dinh"), "khac"
    if want == "tien_bao_hiem" and re.search(r"\bt[ỷỉ] lệ\b", text):
        want = "khac"  # a pension rate does not depend on the wage
    return slots, want


class ModelRouter:
    def __init__(self, read, *, rules=None):
        """`read(messages, grammar, max_tokens)` returns the model's constrained text."""
        self.read = read
        self.rules = rules or QueryRouter()
        self.manifest = self.rules.manifest
        self._cache = OrderedDict()
        self._lock = Lock()

    def _ask(self, question, today):
        """The two model replies, or None when they cannot be used."""
        key = (question, today)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        try:
            line = self.read(
                router_slots.render(dict(question=question, date=str(today))),
                router_slots.GRAMMAR,
                SLOT_TOKENS,
            )
            want = self.read(
                router_checklist.render(dict(question=question)),
                router_checklist.GRAMMAR,
                WANT_TOKENS,
            )
            slots = _slots(line)
            want = want.strip() if isinstance(want, str) else want
            if want not in router_checklist.WANTS:
                raise ValueError("Unknown item")
        except Exception as problem:  # `read` is any backend; routing must survive its errors
            LOG.warning("Model routing failed (%s). Using the rules.", type(problem).__name__)
            return None
        with self._lock:
            self._cache[key] = slots, want
            while len(self._cache) > CACHE:
                self._cache.popitem(last=False)
        return slots, want

    def route(
        self, text, query_date, *, facts=Facts(), change_dates=(), confirmed=False,
        evidence="pending",
    ):
        rule = self.rules.route(
            text, query_date, facts=facts, change_dates=change_dates, evidence=evidence
        )
        if evidence != "pending" or rule.exact_lookup or facts.transition is not None:
            return rule
        reply = self._ask(text, query_date)
        if reply is None:
            return rule
        slots, want = _reconcile(*reply, text)
        dated = any((facts.applicable_date, facts.event_date, facts.event_start, facts.event_end))
        typed_day = rule.applicable_date if dated else None
        if dated and typed_day is None:
            return rule  # the typed period itself needs an answer from the user
        question = text
        if typed_day:
            # A typed date is stronger than the model's reading of the wording.
            question = f"{text} (ngày {typed_day:%d/%m/%Y})"
            slots = slots | dict(thoi_diem=typed_day.isoformat())
        elif slots["pham_vi"] != "khac":
            stated = _stated_day(text, query_date, change_dates)
            if stated:
                # So is a day written in the question, also when the sources do not cover it.
                if rule.action == "abstain" and rule.applicable_date == stated:
                    return rule
                typed_day = stated
                question = f"{text} (ngày {stated:%d/%m/%Y})"
                slots = slots | dict(thoi_diem=stated.isoformat())
            elif stated is False and slots["thoi_diem"] == "hien_tai":
                slots = slots | dict(thoi_diem="qua_khu_khong_ro")  # a past year read as today
        action, day, missing = router_checklist.route(
            slots, want, question, str(query_date), self.manifest, rule
        )
        day = typed_day or day
        kind = calc_routing.KIND.get(want)
        if action == "answer" and (found := calc_routing.rescued(text, want)):
            action, kind = "calculate", calc_routing.KIND[found]
        elif action == "calculate" and rule.action == "calculate":
            kind = rule.calculation
        elif action == "answer" and confirmed and rule.calculation and not _absent(rule.calculation, facts):
            action, kind = "calculate", rule.calculation
        if kind and (action == "calculate" or action == "clarify" and "event_date" not in missing):
            return self._calculation(rule, text, kind, day or query_date, facts, confirmed)
        if action == "clarify":
            named = _names(missing)
            left = tuple(n for n in named if n not in TYPED or getattr(facts, n) is None)
            if named and not left:
                action = "answer"  # an earlier turn already supplied these facts
            else:
                reason = "missing_or_ambiguous_date" if "event_date" in left else "missing_facts"
                if rule.action == "clarify" and set(left) == set(rule.missing_facts):
                    return rule
                return self._stop(rule, "clarify", reason, left)
        if action == "answer":
            return self._evidence(rule, slots, day or query_date, "answer", "grounded_answer")
        reasons = dict(
            out_of_scope="unsupported_domain",
            escalate="case_specific_evidence",
            abstain="insufficient_evidence" if slots["thoi_diem"] == "hien_tai" else "out_of_temporal_coverage",
        )
        return rule if rule.action == action else self._stop(rule, action, reasons[action])

    def _stop(self, rule, action, reason, missing=(), **changes):
        return replace(
            rule, action=action, reason=reason, missing_facts=tuple(missing), needs_evidence=False,
            **(dict(calculation=None) | changes),
        )

    def _evidence(self, rule, slots, day, action, reason, **changes):
        """An answer or calculation on `day`, with the topics and coverage of that day."""
        if rule.action == action == "answer" and rule.applicable_date == day:
            return rule
        topics = rule.topics
        if not topics and slots and slots["chu_de"] in self.manifest.topics:
            topics = (slots["chu_de"],)
        timing = rule.timing
        if timing.applicable_date != day:
            timing = temporal.Resolution(timing.query_date, applicable_date=day, reason="model_period")
        topics, excluded = temporal.coverage(self.manifest, topics, timing)
        if excluded and not topics:
            return self._stop(rule, "abstain", excluded[0][1], timing=timing)
        return replace(
            rule, action=action, reason=reason, topics=topics, excluded_topics=excluded,
            excluded_domains=rule.excluded_domains if rule.topics else (),
            timing=timing, missing_facts=(), needs_evidence=True, exact_lookup=False,
            **(dict(calculation=None) | changes),
        )

    def _calculation(self, rule, text, kind, day, given, confirmed):
        reading, facts = calc_routing.inputs(text, kind, rule)
        names = _inputs(kind)
        typed = {n: getattr(given, n) for n in names if getattr(given, n) is not None}
        known = {n: getattr(facts or reading.facts, n) for n in names}
        doubt = reading.doubt
        if doubt is None and facts is None and reading.ready:
            doubt = "two readings"
        if confirmed:
            known |= typed
            if doubt not in calc_inputs.OTHER_CASE and not _absent(kind, replace(Facts(), **typed)):
                doubt = None
        elif any(known[n] not in (None, v) for n, v in typed.items()):
            doubt = doubt or "two readings"
        if doubt:
            # Unreliable values must not survive into the next turn.
            cleared = replace(given, **dict.fromkeys(names))
            case = doubt.replace(" ", "_") if doubt in calc_inputs.OTHER_CASE else "unclear"
            return self._stop(
                rule, "clarify", "calculation_" + case, _absent(kind, Facts()),
                calculation=kind, facts=cleared,
            )
        if "completed_years" in known and known["completed_years"] is not None:
            known["seniority_days"] = None  # derived from the years
        facts = replace(given, **known)
        missing = _absent(kind, facts)
        if not missing and not (confirmed and typed) and calc_inputs.unused(reading, facts):
            return self._stop(
                rule, "clarify", "calculation_unread_number", _absent(kind, Facts()),
                calculation=kind, facts=replace(given, **dict.fromkeys(names)),
            )
        if missing:
            return self._stop(
                rule, "clarify", "missing_calculation_inputs", missing, calculation=kind, facts=facts
            )
        return self._evidence(
            rule, None, day, "calculate", "calculator_inputs_present", calculation=kind, facts=facts
        )
