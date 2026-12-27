"""Short-lived, owner-bound conversations. Store one reusable intent and typed facts."""

from dataclasses import dataclass, replace
from datetime import date
import math
import re
import secrets
from threading import Lock
import time

from src.rag import calc_inputs, temporal
from src.rag.calc_inputs import LABELS as INPUT_LABELS, OTHER_CASE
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
    "reason_for_immediate_termination": "lý do và tình tiết cụ thể bạn muốn nghỉ ngay không báo trước",
    "child_age": "độ tuổi của con trong thời gian chăm con ốm",
    "transfer_reason": "lý do công ty điều chuyển công việc",
    "transfer_workdays": "tổng số ngày bạn đã làm công việc khác trong năm nay",
    "proposed_workdays": "số ngày làm việc dự kiến của đợt điều chuyển thêm",
    "shift_start": "giờ bắt đầu ca",
    "shift_end": "giờ kết thúc ca",
    "break_intervals": "các khoảng nghỉ không làm việc trong ca",
    "travel_mode": "phương tiện bạn đi đường",
    "round_trip_days": "tổng số ngày đi và về",
    "travel_credit_already_used": "bạn đã được tính thêm thời gian đi đường lần nào trong năm chưa",
    "event_date": "ngày sự kiện",
    "application_date": "ngày nộp hồ sơ",
    "insurance_duration": "thời gian đã đóng bảo hiểm xã hội",
    "job_hazard_class": "nhóm nghề hoặc mức độ nặng nhọc, độc hại",
    "workplace_location": "địa bàn nơi làm việc",
    "insurance_category": "nhóm tham gia bảo hiểm xã hội",
    "service_periods": "các giai đoạn làm việc và tham gia bảo hiểm thất nghiệp",
    "violation_date": "ngày xảy ra hành vi vi phạm",
    "violation_type": "loại vi phạm",
    "protected_periods": "khoảng thời gian bạn thuộc diện chưa được xử lý kỷ luật",
    "civil_duty": "nghĩa vụ công dân cụ thể bạn phải thực hiện",
    "absence_workdays": "số ngày làm việc bạn tạm nghỉ",
    "previous_shift_end": "thời điểm kết thúc ca trước",
    "next_shift_start": "thời điểm bắt đầu ca kế tiếp",
    "birth_month": "tháng sinh",
    "birth_year": "năm sinh",
    "sex": "giới tính theo lộ trình tuổi nghỉ hưu (nam hoặc nữ)",
    "credited_months": "số tháng làm việc được tính ngày phép năm (1-12 tháng)",
    "category": "nhóm công việc (bình thường, nặng nhọc/độc hại/nguy hiểm hoặc đặc biệt nặng nhọc/độc hại/nguy hiểm)",
    "seniority_days": "số ngày phép tăng thêm do thâm niên",
    "completed_years": "số năm làm việc tròn cho một người sử dụng lao động",
    "eligible": "bạn có đủ điều kiện hưởng trợ cấp thôi việc hay không",
    "net_months": "số tháng làm việc được tính trợ cấp thôi việc sau khi trừ thời gian đóng bảo hiểm thất nghiệp",
    "average_salary_6_months": "tiền lương bình quân 6 tháng liền kề trước khi thôi việc",
    "relation": "quan hệ của bạn với người đó",
    "birth_method": "sinh thường hay phẫu thuật và số con",
    "insurance_wage": "mức lương làm căn cứ đóng bảo hiểm",
} | {
    k: INPUT_LABELS[k]
    for k in ("hours", "day_type", "night", "prior_daytime_overtime")
}


def clarification(missing):
    if not missing:
        return "Bạn cho tôi biết rõ hơn tình huống cụ thể để tôi xác định đúng quy định áp dụng."
    labels = list(dict.fromkeys(ASK_LABELS.get(k, k if " " in k or not k.isascii() else "chi tiết hồ sơ") for k in missing))
    return "Để trả lời chính xác, tôi cần biết thêm: " + "; ".join(labels) + "."


DOMAIN_NAMES = {
    "tax": "thuế",
    "family": "hôn nhân và gia đình",
    "land": "đất đai và nhà ở",
    "criminal": "hình sự",
    "procedure": "tố tụng hoặc thủ tục hộ tịch",
    "immigration": "xuất nhập cảnh",
    "intellectual_property": "sở hữu trí tuệ",
    "civil": "dân sự",
    "traffic": "giao thông đường bộ",
    "commercial_insurance": "bảo hiểm thương mại",
}

ABSTAIN_MESSAGES = {
    "out_of_temporal_coverage": (
        "Dữ liệu hiện có chưa bao phủ thời điểm bạn hỏi nên tôi chưa thể kết luận."
    ),
    "insufficient_evidence": (
        "Tôi chưa tìm thấy đủ căn cứ pháp lý đáng tin cậy trong kho dữ liệu để kết luận."
    ),
    "transition_requires_review": (
        "Trường hợp liên quan quy định chuyển tiếp nên cần rà soát thủ công trước khi kết luận."
    ),
    "legal_basis_unavailable": (
        "Chưa thể tính vì thiếu văn bản căn cứ pháp lý trong kho dữ liệu."
    ),
    "legal_basis_inactive": (
        "Chưa thể tính vì phiên bản văn bản căn cứ không có hiệu lực tại ngày áp dụng."
    ),
    "legal_basis_source_mismatch": (
        "Chưa thể tính vì nguồn văn bản căn cứ chưa khớp với danh mục đã xác minh."
    ),
    "legal_basis_hash_mismatch": (
        "Chưa thể tính vì nội dung văn bản căn cứ không khớp mã băm đã lưu."
    ),
    "legal_basis_stale": (
        "Chưa thể tính vì nguồn căn cứ đã quá hạn xác minh theo chính sách nguồn."
    ),
    "rule_not_valid_for_date": (
        "Quy tắc tính toán chưa có hiệu lực hoặc không áp dụng cho ngày bạn hỏi."
    ),
    "rule_outside_topic_coverage": (
        "Chủ đề tính toán này nằm ngoài khoảng thời gian dữ liệu hỗ trợ."
    ),
    "invalid_calculation_inputs": (
        "Dữ kiện tính toán không hợp lệ hoặc vượt giới hạn cho phép; bạn kiểm tra lại số liệu và đơn vị."
    ),
    "missing_calculation_inputs": (
        "Còn thiếu dữ kiện cần thiết để tính; bạn bổ sung thêm thông tin còn thiếu."
    ),
    "eligibility_not_established": (
        "Chưa xác định được bạn có đủ điều kiện hưởng trợ cấp thôi việc hay không."
    ),
    "missing_exception_basis": (
        "Chưa thể kết luận vì thiếu căn cứ về ngoại lệ liên quan."
    ),
    "missing_condition_basis": (
        "Chưa thể kết luận vì thiếu căn cứ về điều kiện áp dụng."
    ),
    "incomplete_provision": (
        "Chưa thể kết luận vì đoạn pháp luật tìm được chưa đầy đủ các phần liên quan."
    ),
    "source_mismatch": (
        "Chưa thể kết luận vì nguồn trích dẫn không khớp với kho dữ liệu đã kiểm chứng."
    ),
    "stale_source": (
        "Chưa thể kết luận vì nguồn pháp luật đã quá hạn xác minh."
    ),
    "inactive_version": (
        "Chưa thể kết luận vì phiên bản pháp luật không có hiệu lực tại ngày áp dụng."
    ),
    "ambiguous_version": (
        "Chưa thể kết luận vì có nhiều phiên bản pháp luật cùng có thể áp dụng."
    ),
    "transition_source_unavailable": (
        "Chưa thể kết luận vì thiếu nguồn pháp luật chuyển tiếp đáng tin cậy."
    ),
    "context_budget": (
        "Ngữ cảnh vượt giới hạn an toàn nên tôi chưa thể kiểm chứng đầy đủ câu trả lời."
    ),
    "generator_unavailable": (
        "Bộ sinh câu trả lời tạm thời không khả dụng nên tôi chưa thể trả lời."
    ),
    "not_retrieved": "Chưa thể kết luận vì đoạn được chọn không nằm trong nguồn đã truy xuất.",
    "multi_passage_lookup": (
        "Yêu cầu tra cứu trả về nhiều đoạn; bạn nên nêu rõ khoản hoặc điểm cần xem."
    ),
    "invalid_output": "Bộ sinh câu trả lời trả về định dạng không hợp lệ nên tôi chưa thể kết luận.",
    "contradictory_overtime_statement": (
        "Thông tin bạn nêu vừa có vừa không có làm thêm giờ; bạn xác nhận lại giúp tôi."
    ),
    "contradictory_severance_statement": (
        "Thông tin về điều kiện hưởng trợ cấp thôi việc đang mâu thuẫn; bạn xác nhận lại giúp tôi."
    ),
}

# Why stated numbers cannot be put into the formula. Codes come from calc_inputs.OTHER_CASE.
CALCULATION_CASES = {
    "calculation_" + k.replace(" ", "_"): text for k, text in OTHER_CASE.items()
} | {
    "calculation_unclear": "Tôi chưa chắc đã hiểu đúng số liệu.",
    "calculation_unread_number": "Tin nhắn có số liệu mà công thức của tôi chưa dùng đến.",
}

OUT_OF_SCOPE_REPLY = (
    "Câu hỏi này nằm ngoài phạm vi hỗ trợ về pháp luật lao động, bảo hiểm xã hội và việc làm. "
    "Bạn có thể hỏi tôi về hợp đồng lao động, tiền lương, làm thêm giờ, nghỉ phép, "
    "chấm dứt hợp đồng hoặc bảo hiểm."
)
ESCALATE_REPLY = (
    "Trường hợp có chứng cứ hoặc lời khai mâu thuẫn cần xác minh chứng từ gốc. "
    "Tôi không thể kết luận thay cơ quan có thẩm quyền; bạn nên đối chiếu hồ sơ và "
    "nhờ luật sư hoặc cơ quan lao động có thẩm quyền hỗ trợ."
)


def out_of_scope_reply(domains):
    if not domains:
        return OUT_OF_SCOPE_REPLY
    names = ", ".join(DOMAIN_NAMES.get(name, name) for name in domains)
    return (
        f"Câu hỏi này thuộc lĩnh vực {names}, nằm ngoài phạm vi hỗ trợ về pháp luật lao động, "
        "bảo hiểm xã hội và việc làm. Bạn có thể hỏi tôi về hợp đồng lao động, tiền lương, "
        "làm thêm giờ, nghỉ phép, chấm dứt hợp đồng hoặc bảo hiểm."
    )


def abstain_reply(reason_code, scope_note=""):
    base = ABSTAIN_MESSAGES.get(reason_code)
    if base is None:
        base = "Tôi chưa đủ căn cứ đáng tin cậy để kết luận câu hỏi này."
    return (scope_note + " " + base).strip() if scope_note else base


def clarify_reply(reason_code, missing_facts, scope_note=""):
    if reason_code in CALCULATION_CASES:
        labels = "; ".join(ASK_LABELS.get(k, "chi tiết hồ sơ") for k in missing_facts)
        return f"{CALCULATION_CASES[reason_code]} Bạn nêu lại rõ giúp: {labels}."
    if reason_code == "missing_calculation_inputs" and missing_facts:
        return clarification(missing_facts)
    if reason_code in {
        "contradictory_overtime_statement",
        "contradictory_severance_statement",
    }:
        return ABSTAIN_MESSAGES[reason_code]
    if reason_code in {
        "missing_document",
        "ambiguous_document_topic",
    }:
        return "Bạn cho biết số hiệu hoặc tên văn bản cụ thể để tôi tra đúng điều khoản."
    if reason_code in {"missing_or_ambiguous_date", "invalid_event_date"}:
        return (
            "Bạn cho biết ngày sự kiện hoặc ngày áp dụng cụ thể (ngày/tháng/năm) "
            "để tôi xác định đúng phiên bản pháp luật."
        )
    if reason_code == "unclear_request":
        return "Bạn cho biết rõ hơn câu hỏi hoặc tình huống cụ thể cần tra cứu."
    if reason_code == "separate_topics":
        return (
            "Câu hỏi gồm nhiều chủ đề; bạn tách thành từng câu hoặc cho biết chủ đề "
            "bạn muốn ưu tiên để tôi trả lời đúng phạm vi."
        )
    if reason_code == "confirm_facts" and missing_facts:
        return clarification(missing_facts)
    if missing_facts:
        return clarification(missing_facts)
    return "Bạn cho tôi biết thêm tình tiết cụ thể để tôi xác định đúng quy định áp dụng."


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
    if changed.intersection(EVENT | {"applicable_date"}):
        patch.setdefault("prior_daytime_overtime", None)
    if "salary_vnd" in changed:
        patch.setdefault("average_salary_6_months", None)
        patch.setdefault("hourly_wage", None)
    return replace(facts, **patch)


CONTINUE = re.compile(r"^(?:tính lại|tra lại|hỏi lại|bổ sung|còn nếu|vậy thì|xem lại)\b")
CONDITION = re.compile(r"^(?:còn nếu|với điều kiện|trừ khi|bổ sung là)\b")
NEW = re.compile(r"^(?:câu hỏi khác|vụ khác|trường hợp khác|chủ đề khác|đổi chủ đề|bỏ, hỏi)\b")


ASKING = re.compile(
    r"\?|\b(?:hỏi|cho biết|cho xem|trích|đọc|tra|bao nhiêu|bao lâu|mấy|thế nào|ra sao|được không|"
    r"có phải|tại sao|vì sao|khi nào)\b"
)


def _adds_input(old, text):
    """Whether a statement on a new topic still says something about the pending calculation."""
    before, alone, both = (
        calc_inputs.read(t, old.calculation)
        for t in (old.intent, text, f"{old.intent.rstrip(' .?!')}. {text}")
    )
    return both != before or any(v is not None for v in vars(alone.facts).values())


def _calculator_facts(text, kind):
    if kind is None:
        return {}
    facts = calc_inputs.read(CORRECTION.sub(" ", normalize(text)), kind).facts
    return {k: v for k, v in vars(facts).items() if v is not None}


def _advance(router, old, text, today, updates, follow_up, changes):
    """The next turn, and whether it was read as a reply to the previous one."""
    raw = normalize(text)
    # Only the final question needs the model. Relations between turns use the rules.
    rules = getattr(router, "rules", router)
    initial = rules.route(text, today, change_dates=changes)
    parsed = parse(
        text,
        today,
        old.facts,
        overtime=old.calculation == "overtime",
        calculation=old.calculation,
        waiting=old.missing_facts,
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
    # A short statement after a question back answers it, also when it is not a typed fact.
    # "Tôi tham gia BHTN được 3 năm" names the topic of the waiting question itself.
    same_topic = re.search(r"\d", raw) and old.intent and set(initial.topics) <= set(
        rules.route(old.intent, today, change_dates=changes).topics
    )
    supplement = (
        bool(old.missing_facts)
        and not old.unresolved
        and (_adds_input(old, text) if old.calculation and initial.topics else not initial.topics or same_topic)
        and not initial.exact_lookup
        and not parsed.correct
        and not parsed.ambiguous
        and not set(parsed.changes).intersection(old.missing_facts)
        and not ASKING.search(raw)
        and len(raw.split()) <= 15
    )
    # "Hôm đó là ngày nghỉ hằng tuần" gives the input that the last reply asked for.
    answers = (
        bool(old.calculation and set(parsed.changes).intersection(old.missing_facts))
        and not parsed.ambiguous
        and not ASKING.search(raw)
        and len(raw.split()) <= 15
    )
    stated = _calculator_facts(text, old.calculation)
    related = (
        bool(old.intent)
        and not initial.excluded_domains
        and not NEW.search(raw)
        and (
            follow_up
            if follow_up is not None
            else (
                document
                or supplement
                or answers
                or fragment
                or condition
                or CONTINUE.search(raw)
                or (updates and not initial.topics)
                or (parsed.correct and (stated or not initial.topics))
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
    elif supplement:
        question = intent = f"{old.intent.rstrip(' .?!')}. {text}"
    elif document or dispute or condition:
        question = f"{old.intent} {text}"
        intent = f"{old.intent} {parsed.intent}"
    elif not initial.topics or answers or fragment or parsed.correct or CONTINUE.search(raw):
        question = intent = old.intent
        others = calc_inputs.OTHERS
        if not old.calculation and others.search(raw) and not others.search(old.intent):
            question = intent = f"{old.intent.rstrip(' .?!')}. {text}"  # keep whose fact it is

    if len(question) > 4096:
        raise ValueError("Combined question exceeds the turn limit")
    patch = parsed.changes | updates
    errors = set(parsed.ambiguous)
    # The calculator's own reader knows more wordings ("40k một giờ", "ban đêm ngày thường").
    if related and not supplement:
        open_names = set(old.missing_facts) if not parsed.correct else set(stated)
        patch = {k: v for k, v in stated.items() if k in open_names} | patch
    elif not related and errors.intersection(RULES["overtime"]):
        stated = _calculator_facts(text, "overtime")
    settled = {k for k in errors if k in stated and k not in patch}
    patch |= {k: stated[k] for k in settled}
    errors -= settled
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
    plan = router.route(question, today, facts=facts, change_dates=changes, confirmed=related)
    if not related and not updates and hasattr(router, "rules"):
        # A new question that states a whole sum. The calculation readers check every figure in it,
        # so the doubts of the general parser about its dates and days no longer matter.
        alone = router.route(question, today, change_dates=changes, confirmed=True)
        if alone.action == "calculate":
            plan, facts, pending = alone, alone.facts, set()
    if plan.action in ("out_of_scope", "escalate"):
        state = ConversationState(revision=old.revision + 1)
        return Turn(text, state, replace(plan, facts=Facts())), related
    doubt = None
    if related and old.calculation and plan.calculation == old.calculation:
        doubt = calc_inputs.follow_up(
            old.intent, text, old.calculation, plan.facts, plan.action == "calculate", old.facts
        )
    if doubt:
        # The message is not merged. The earlier question and its facts stay as they were.
        case = "calculation_" + doubt.replace(" ", "_")
        asked = RULES[old.calculation] if doubt == "unread number" else old.missing_facts
        plan = replace(
            plan,
            action="clarify",
            reason=case if case in CALCULATION_CASES else "calculation_unclear",
            missing_facts=asked or RULES[old.calculation],
            needs_evidence=False,
            facts=old.facts,
        )
        intent, pending = old.intent, set(old.unresolved)
    elif pending:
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
    return Turn(text, state, plan), related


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
        """Apply a turn atomically. All model calls, also in routing, happen outside the lock."""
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
        while True:
            with self._lock:
                before = self._get(owner, key).state
            if expected_revision is not None and (
                type(expected_revision) is not int or expected_revision != before.revision
            ):
                raise StaleTurn("Session has changed")
            result, related = _advance(
                self.router, before, text, query_date, patch, follow_up, self.change_dates
            )
            with self._lock:
                row = self._get(owner, key)
                if row.state is not before:
                    if related or expected_revision is not None:
                        raise StaleTurn("Session has changed")
                    follow_up = False  # a separate question stays separate from the newer one
                    continue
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
