"""Select transition texts only from explicit case facts. Never infer entitlement."""

import csv
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import re

from src.ingestion.amendments import CHANGE, END, POPULATION

SANCTIONS = date(2026, 9, 10)
REGISTER = "6cae22c01adc2c289b76ef94219889bc401ba7b848bc41e2170c11c97e5e24bc"
FILING = {"unemployment_claim", "worker_training", "employer_training"}
KINDS = FILING | {
    "violation",
    "complaint",
    "legacy_authorization",
    "ongoing_leave",
    "voluntary_pension",
    "voluntary_benefit",
}


@lru_cache(maxsize=1)
def registry():
    data = Path("docs/transition_rules_d21.csv").read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != REGISTER:
        raise ValueError("Changed transition register")
    return {r["version_id"]: r for r in csv.DictReader(data.decode().splitlines())}


@dataclass(frozen=True)
class Case:
    """The date refers to filing, conduct start, decision, or start of the prior benefit.
    pending_at_change is confirmed at the statutory boundary, never inferred from today.
    """

    kind: str
    occurred_on: date | None = None
    pending_at_change: bool | None = None
    ended_on: date | None = None
    reviewed_on: date | None = None

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError("Unknown transition case")
        for d in (self.occurred_on, self.ended_on, self.reviewed_on):
            if d is not None and type(d) is not date:
                raise ValueError("Expected a calendar day")
        if self.pending_at_change is not None and type(self.pending_at_change) is not bool:
            raise ValueError("Expected a confirmed boolean")
        if self.ended_on and self.kind != "violation":
            raise ValueError("Unexpected conduct end")
        if self.reviewed_on and self.kind not in {"violation", "complaint"}:
            raise ValueError("Unexpected review date")
        if self.occurred_on and any(
            d and d < self.occurred_on for d in (self.ended_on, self.reviewed_on)
        ):
            raise ValueError("Inconsistent chronology")


@dataclass(frozen=True)
class Guidance:
    reason: str
    rules: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    reference_date: date | None = None


def decide(case, as_of):
    """Return rule topics and a historical reference date only when uniquely determined."""
    k = case.kind
    start = case.occurred_on
    if any(d and d > as_of for d in (start, case.ended_on, case.reviewed_on)):
        return Guidance("conflicting_transition_dates")
    if not start:
        return Guidance("missing_transition_facts", missing=("occurred_on",))
    boundary = END if k in FILING else SANCTIONS if k in {"violation", "complaint"} else CHANGE
    if not start < boundary <= as_of:
        return Guidance("outside_transition_window")
    if k == "legacy_authorization":
        return Guidance(
            "authorization_window_ended" if as_of >= POPULATION else "legacy_authorization",
            ("legacy_authorization",),
        )
    if k in {"violation", "complaint"}:
        if not case.reviewed_on:
            return Guidance("missing_transition_facts", missing=("reviewed_on",))
        if case.reviewed_on < SANCTIONS:
            return Guidance("outside_transition_window")
        if k == "complaint":
            return Guidance("decision_date_controls", ("pending_complaint",), reference_date=start)
        if case.ended_on:
            continuing = case.ended_on >= SANCTIONS
            if case.pending_at_change is not None and case.pending_at_change != continuing:
                return Guidance("conflicting_transition_dates")
        elif case.pending_at_change is True:
            continuing = True
        else:
            return Guidance("missing_transition_facts", missing=("ended_on",))
        if continuing:
            return Guidance(
                "continued_across_change", ("continuing_violation",), reference_date=SANCTIONS
            )
        return Guidance(
            "conduct_date_controls",
            ("completed_violation",),
            reference_date=start if start == case.ended_on else None,
        )
    if case.pending_at_change is None:
        return Guidance("missing_transition_facts", missing=("pending_at_change",))
    if not case.pending_at_change:
        return Guidance("transition_condition_not_met")
    if k in FILING:
        topic = "employer_training" if k == "employer_training" else "worker_support"
        return Guidance(
            "pending_claim_at_change", ("pending_unemployment", topic), reference_date=END
        )
    return Guidance(
        "prior_benefit_requires_history",
        (
            {
                "ongoing_leave": "ongoing_leave",
                "voluntary_pension": "pension_in_payment",
                "voluntary_benefit": "prior_benefit",
            }[k],
        ),
    )


def relevant(case, question):
    patterns = {
        "unemployment_claim": r"trợ cấp thất nghiệp|bhtn|bảo hiểm thất nghiệp",
        "employer_training": r"đào tạo|bồi dưỡng",
        "worker_training": r"đào tạo|bồi dưỡng",
        "violation": r"vi phạm|xử phạt",
        "complaint": r"khiếu nại",
        "legacy_authorization": r"ủy quyền|uỷ quyền",
        "ongoing_leave": r"thai sản|ốm đau",
        "voluntary_pension": r"lương hưu",
        "voluntary_benefit": r"tự nguyện",
    }
    return bool(re.search(patterns[case.kind], question))


def rule_rows(store, manifest, guidance, on, query_date):
    """All required texts or none. Validate exact identity, bytes, scope and freshness."""
    records = registry()
    wanted = {v for v, r in records.items() if r["topic"] in guidance.rules}
    docs = {d.doc_number: d for d in manifest.get_effective_documents(on)}
    rows = [r for r in store.chunks.values() if r["version_id"] in wanted]
    if len(rows) != len(guidance.rules) or {r["version_id"] for r in rows} != wanted:
        return ()
    for r in rows:
        vid = r["version_id"]
        rec = records[vid]
        doc = docs.get(r["doc_number"])
        if (
            not doc
            or doc.is_stale(query_date, manifest.stale_after_days)
            or r["source_url"] != doc.official_source_url
            or r["last_verified_at"] != doc.last_verified_at.isoformat()
            or r["chunk_id"] != vid + "_c01"
            or not r["transitional_rules"]
            or r["valid_from"] != rec["valid_from"]
            or (r["valid_to"] or "") != rec["valid_to"]
            or not rec["valid_from"] <= on.isoformat() < (rec["valid_to"] or "9999-12-31")
            or r["content_hash"] != rec["sha256"]
            or sha256(r["verbatim_text"].encode()).hexdigest() != rec["sha256"]
        ):
            return ()
    return tuple(
        sorted(rows, key=lambda r: guidance.rules.index(records[r["version_id"]]["topic"]))
    )
