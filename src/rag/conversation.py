"""Short-lived, owner-bound conversations. Store one reusable intent and typed facts."""

from dataclasses import dataclass, replace
from datetime import date
import math
import re
import secrets
from threading import Lock
import time

from src.rag import temporal
from src.rag.query_rewriter import normalize
from src.rag.query_router import Decision, DISPUTE, Facts, QueryRouter, RULES
from src.rag.turn_facts import CORRECTION, EVENT, parse


@dataclass(frozen=True)
class ConversationState:
    revision: int = 0
    intent: str = ""
    facts: Facts = Facts()
    applicable_date: date | None = None
    missing_facts: tuple[str, ...] = ()
    unresolved: tuple[str, ...] = ()
    calculation: str | None = None


@dataclass(frozen=True)
class Turn:
    utterance: str
    state: ConversationState
    decision: Decision


class StaleTurn(ValueError):
    """The client needs the latest state before submitting another edit."""


LABELS = {
    "contract_type": "loại hợp đồng",
    "worker_group": "nhóm lao động",
    "termination_ground": "lý do",
    "work_region": "vùng",
    "event_date": "ngày sự kiện",
    "event_start": "từ ngày",
    "event_end": "đến ngày",
    "tenure_months": "số tháng làm việc",
    "salary_vnd": "lương (VND)",
    "hourly_wage": "đơn giá giờ (VND)",
    "hours": "số giờ",
    "day_type": "loại ngày",
    "night": "ban đêm",
    "prior_daytime_overtime": "trước đó cùng ngày có làm thêm ban ngày hay không",
    "credited_months": "số tháng được tính",
    "category": "nhóm công việc",
    "seniority_days": "số ngày tăng thêm",
    "completed_years": "số năm làm việc tròn",
    "eligible": "đủ điều kiện",
    "net_months": "số tháng tính trợ cấp",
    "average_salary_6_months": "lương bình quân 6 tháng",
}
ASK_LABELS = {
    **LABELS,
    "doc_number": "số hiệu hoặc tên văn bản",
    "topic": "nội dung cần tra cứu",
    "overtime_conflict": "mâu thuẫn về việc có làm thêm giờ",
    "eligible_conflict": "mâu thuẫn về điều kiện hưởng trợ cấp thôi việc",
    "applicable_period": "giai đoạn cần tra cứu",
    "correction": "dữ kiện muốn sửa và giá trị mới",
    "transition.kind": "loại hồ sơ",
    "occurred_on": "ngày phát sinh",
    "pending_at_change": "tình trạng xử lý tại mốc thay đổi",
    "ended_on": "ngày kết thúc",
    "reviewed_on": "ngày xem xét",
}


def clarification(missing):
    if not missing:
        return ""
    labels = dict.fromkeys(ASK_LABELS.get(k, "chi tiết hồ sơ") for k in missing)
    return "Bạn có thể xác nhận " + ", ".join(labels) + " không?"


DAY_NAMES = {"ordinary": "ngày thường", "weekly_rest": "ngày nghỉ hằng tuần", "holiday": "ngày lễ"}


def _context(plan):
    details = []
    for name, label in LABELS.items():
        value = getattr(plan.facts, name)
        if value is None:
            continue
        if name == "day_type":
            value = DAY_NAMES[value]
        if type(value) is bool:
            value = "có" if value else "không"
        details.append(f"{label} {value}")
    if not details or not plan.needs_evidence or plan.exact_lookup:
        return plan
    details.append(f"ngày áp dụng {plan.applicable_date}")
    pair = plan.query
    return replace(
        plan, query=replace(pair, rewritten_query=pair.rewritten_query + "\n" + ", ".join(details))
    )


def _merge(facts, patch):
    """A new event invalidates the previous date override and dependent inputs."""
    patch = dict(patch)
    if "event_date" in patch:
        if patch["event_date"] is None:
            patch.setdefault("applicable_date", None)
        patch.setdefault("event_start", None)
        patch.setdefault("event_end", None)
    elif EVENT.intersection(patch):
        patch["event_date"] = None
    changed = {k for k, v in patch.items() if getattr(facts, k) != v}
    if EVENT.intersection(changed):
        patch.setdefault("applicable_date", None)
    if changed.intersection(
        EVENT
        | {
            "applicable_date",
            "contract_type",
            "worker_group",
            "termination_ground",
            "tenure_months",
        }
    ):
        for name in RULES["annual_leave"] + RULES["severance"]:
            patch.setdefault(name, None)
        patch.setdefault("completed_years", None)
    if "salary_vnd" in changed:
        patch.setdefault("average_salary_6_months", None)
        patch.setdefault("hourly_wage", None)
    return replace(facts, **patch)


CONTINUE = re.compile(r"^(?:tính lại|tra lại|hỏi lại|bổ sung|còn nếu|vậy thì|xem lại)\b")
CONDITION = re.compile(r"^(?:còn nếu|với điều kiện|trừ khi|bổ sung là)\b")
NEW = re.compile(r"^(?:câu hỏi khác|vụ khác|trường hợp khác|chủ đề khác|đổi chủ đề|bỏ, hỏi)\b")


def _advance(router, old, text, today, updates, follow_up, changes):
    raw = normalize(text)
    initial = router.route(text, today, change_dates=changes)
    parsed = parse(
        text, today, old.facts, overtime=old.calculation == "overtime", waiting=old.missing_facts
    )
    document = "doc_number" in old.missing_facts and initial.exact_lookup
    dispute = DISPUTE.search(raw)
    condition = CONDITION.search(raw)
    slots = bool(parsed.changes or parsed.ambiguous)
    # A standalone question starts fresh, even after a clarification.
    residue = CORRECTION.sub("", parsed.intent)
    residue = re.sub(
        r"\b(?:hđlđ|hợp đồng(?: lao động)?|lương|tôi|mình|em|là|thành|ngày|vào|từ|đến|thì sao|còn|loại|đồng|vnd|thời hạn|nhóm|của|trình độ|hay|hoặc)\b",
        "",
        residue,
    )
    fragment = (
        slots
        and not initial.exact_lookup
        and (
            not initial.topics
            or not residue.strip(" ,.?")
            or bool(parsed.ambiguous.intersection(old.missing_facts))
        )
    )
    related = (
        bool(old.intent)
        and not initial.excluded_domains
        and not NEW.search(raw)
        and (
            follow_up
            if follow_up is not None
            else (
                document
                or fragment
                or condition
                or CONTINUE.search(raw)
                or (updates and not initial.topics)
                or (parsed.correct and not initial.topics)
                or (dispute and not initial.topics)
            )
        )
    )
    base = old if related else ConversationState()
    question = text
    intent = parsed.intent
    if not related:
        if old.intent:
            parsed = parse(text, today, Facts())
            intent = parsed.intent
    elif document or dispute or condition:
        question = f"{old.intent} {text}"
        intent = f"{old.intent} {parsed.intent}"
    elif not initial.topics or fragment or parsed.correct or CONTINUE.search(raw):
        question = intent = old.intent

    if len(question) > 4096:
        raise ValueError("Combined question exceeds the turn limit")
    patch = parsed.changes | updates
    errors = set(parsed.ambiguous)
    for name, value in parsed.changes.items():
        if name in updates and updates[name] != value:
            errors.add(name)
        if (
            not parsed.correct
            and name not in updates
            and name not in base.unresolved
            and getattr(base.facts, name) not in (None, value)
        ):
            errors.add(name)
    if related and parsed.correct and not patch and not errors:
        errors.add("correction")
    pending = set(base.unresolved)
    if errors:
        pending.update(errors)
        # An ambiguous first question may still contain a definite event date.
        # A conflicting edit, however, must not partially replace a confirmed case.
        if related:
            facts = base.facts
            pending.update(k for k, v in patch.items() if v != getattr(facts, k))
        else:
            facts = _merge(base.facts, {k: v for k, v in patch.items() if k not in errors})
    else:
        try:
            facts = _merge(base.facts, patch)
        except ValueError:
            if updates:
                raise
            facts = base.facts
            pending.add("event_date")
        else:
            pending.difference_update(patch)
            if patch:
                pending.discard("correction")
            if EVENT.intersection(patch):
                pending.difference_update(EVENT)
                if not any(getattr(facts, k) for k in EVENT):
                    pending.add("event_date")
    plan = router.route(question, today, facts=facts, change_dates=changes)
    if plan.action in ("out_of_scope", "escalate"):
        state = ConversationState(revision=old.revision + 1)
        return Turn(text, state, replace(plan, facts=Facts()))
    if pending:
        plan = replace(
            plan,
            action="clarify",
            reason="confirm_facts",
            missing_facts=tuple(sorted(pending)),
            timing=temporal.Resolution(today, reason="confirm_facts"),
            needs_evidence=False,
            facts=facts,
        )
    else:
        plan = _context(plan)
    state = ConversationState(
        old.revision + 1,
        intent,
        plan.facts,
        plan.applicable_date,
        plan.missing_facts,
        tuple(sorted(pending)),
        plan.calculation,
    )
    return Turn(text, state, plan)


@dataclass
class _Session:
    owner: str
    expires: float
    state: ConversationState = ConversationState()


class Conversations:
    """Single-process store. Only the authenticated host supplies owner and typed updates."""

    def __init__(
        self, *, router=None, change_dates=(), ttl_seconds=1800, capacity=512, clock=time.monotonic
    ):
        if (
            not math.isfinite(ttl_seconds)
            or ttl_seconds <= 0
            or type(capacity) is not int
            or capacity < 1
        ):
            raise ValueError("Invalid session limits")
        self.router = router or QueryRouter()
        self.change_dates = tuple(change_dates)
        self._clock = clock
        self._ttl = ttl_seconds
        self._capacity = capacity
        self._lock = Lock()
        self._sessions: dict[str, _Session] = {}

    def _purge(self):
        now = self._clock()
        for key in [k for k, row in self._sessions.items() if row.expires <= now]:
            del self._sessions[key]
        return now

    def open(self, owner: str) -> str:
        if type(owner) is not str or not owner.strip():
            raise ValueError("Authenticated owner required")
        with self._lock:
            now = self._purge()
            if len(self._sessions) >= self._capacity:
                raise RuntimeError("Session limit reached")
            key = secrets.token_urlsafe(32)
            self._sessions[key] = _Session(owner, now + self._ttl)
            return key

    def _get(self, owner, key):
        self._purge()
        row = self._sessions.get(key) if type(key) is str else None
        if row is None or type(owner) is not str or row.owner != owner:
            raise PermissionError("Session unavailable")
        return row

    def close(self, owner, key):
        with self._lock:
            self._get(owner, key)
            del self._sessions[key]

    def reset(self, owner, key):
        with self._lock:
            row = self._get(owner, key)
            row.state = ConversationState(row.state.revision + 1)
            return row.state

    def state(self, owner, key):
        with self._lock:
            return self._get(owner, key).state

    def turn(
        self,
        owner: str,
        key: str,
        text: str,
        query_date: date,
        *,
        updates=None,
        follow_up: bool | None = None,
        expected_revision: int | None = None,
    ) -> Turn:
        """Apply a turn atomically. All retrieval and generation happen outside the lock."""
        if (
            not isinstance(text, str)
            or not text.strip()
            or len(text) > 4096
            or type(query_date) is not date
        ):
            raise ValueError("Expected a bounded question and calendar day")
        if follow_up is not None and type(follow_up) is not bool:
            raise ValueError("Invalid follow-up flag")
        patch = {} if updates is None else dict(updates)
        Facts(**patch)
        with self._lock:
            row = self._get(owner, key)
            if expected_revision is not None and (
                type(expected_revision) is not int or expected_revision != row.state.revision
            ):
                raise StaleTurn("Session has changed")
            result = _advance(
                self.router, row.state, text, query_date, patch, follow_up, self.change_dates
            )
            row.state = result.state
            row.expires = self._clock() + self._ttl
            return result

    def finish(self, owner, key, revision, missing_facts):
        """Do not attach a late evidence verdict to a newer question."""
        with self._lock:
            row = self._get(owner, key)
            if row.state.revision != revision:
                raise StaleTurn("Session has changed")
            row.state = replace(row.state, missing_facts=tuple(missing_facts))
