"""D24 L4 MVP: deterministic condition/exception gate over the reference graph.

An L4 obligation exists when a cited version has a graph edge that signals a legal
condition or exception (reference_type condition/exception, or the same lexical cue
that Expander already uses). Such an obligation is satisfied only when its resolved
target version is also covered by the claim evidence. Traversal is bounded by a step
limit and a token budget; exceeding either limit fails closed.

The newer ``review_evidence`` method distinguishes condition/exception reason codes
and checks whether a graph condition is actually relevant to the question/claim
instead of blindly requiring every edge for a pure transcription. ``review_versions``
is preserved as the legacy gate used by earlier D24 fixtures.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import re
from typing import Callable

from src.rag.expansion import CONDITION

CONDITION_KINDS = {"condition", "exception"}
REFERENCE_KINDS = {"internal_clause", "cross_document", "implementing_guideline"}
CONDITION_DISCOVERY = re.compile(
    r"\b(?:điều kiện|chỉ khi|nếu|trừ khi|trừ trường hợp|miễn là|với điều kiện|"
    r"ngoại lệ|ngoại trừ|không áp dụng)\b",
    re.I,
)
STOPWORDS = frozenset(
    """và của có được không trong ngày người lao động quy định phải là một cho với về
    theo tại này đó thì mà hoặc nếu khi tôi bạn thế nào bao nhiêu làm gì hay các những
    đến từ trên dưới lại còn cũng nhưng chỉ đã sẽ đang bị được có thể trường hợp quy
    định luật điều khoản điểm""".split()
)


def _tokens(text):
    return {
        token
        for token in re.findall(r"[0-9a-zà-ỹ]+", (text or "").casefold())
        if len(token) >= 2 and token not in STOPWORDS
    }


@dataclass(frozen=True)
class L4Report:
    ok: bool
    reason_code: str
    edges_checked: int
    tokens: int
    conditions: tuple[tuple[str, str | None], ...] = ()
    skipped_irrelevant: int = 0


class L4Gate:
    """Bounded condition/exclusion check on a DatedGraph."""

    def __init__(
        self,
        graph,
        count: Callable[[str], int] | None = None,
        *,
        max_steps: int = 64,
        token_budget: int = 2400,
    ):
        if type(max_steps) is not int or max_steps < 1:
            raise ValueError("max_steps must be a positive integer")
        if type(token_budget) is not int or token_budget < 1:
            raise ValueError("token_budget must be a positive integer")
        self.graph = graph
        self.count = count or (lambda text: len(text.split()))
        self.max_steps = max_steps
        self.token_budget = token_budget

    @staticmethod
    def _window(edge, text):
        end = edge.get("normalized_start") or 0
        prefix = text[max(0, end - 140) : end]
        return re.split(r"[.;:]", prefix)[-1] or prefix

    @classmethod
    def _kind(cls, edge, text):
        kind = edge.get("reference_type") or ""
        if kind in CONDITION_KINDS:
            return kind
        if kind in REFERENCE_KINDS:
            window = cls._window(edge, text)
            if CONDITION_DISCOVERY.search(window) or CONDITION.search(window):
                if re.search(r"\b(?:trừ|ngoại lệ|ngoại trừ|không áp dụng)\b", window, re.I):
                    return "exception"
                return "condition"
        return None

    @classmethod
    def _is_condition(cls, edge, text):
        return cls._kind(edge, text) is not None

    def _relevant(
        self,
        kind,
        edge,
        source_text,
        question,
        claim_text,
        target_text,
    ):
        window = self._window(edge, source_text)
        textual_cue = kind in CONDITION_KINDS and edge.get("reference_type") not in CONDITION_KINDS
        lexical_cue = bool(CONDITION_DISCOVERY.search(window) or CONDITION.search(window))
        if textual_cue or lexical_cue:
            return True
        if not (question or "").strip():
            # Standalone transcription without an application question: a bare
            # graph edge does not turn every transcription into an exception claim.
            return False
        if kind == "exception":
            return True
        if not target_text:
            return True
        return bool(_tokens(question + " " + claim_text) & _tokens(target_text))

    def _review(
        self,
        evidence_ids,
        texts,
        when: date,
        *,
        question="",
        claim_text="",
        target_text: Callable[[str], str] | None = None,
        precise=False,
        relevance=True,
    ):
        evidence_ids = tuple(evidence_ids)
        covered = set(evidence_ids)
        for version_id in evidence_ids:
            if version_id not in texts:
                return L4Report(False, "l4_source_missing", 0, 0)
            text = texts[version_id]
            if not isinstance(text, str) or not text.strip():
                return L4Report(False, "l4_source_empty", 0, 0)
        tokens = 0
        edges_checked = 0
        conditions = []
        skipped = 0
        for version_id in evidence_ids:
            text = texts[version_id]
            tokens += int(self.count(text))
            if tokens > self.token_budget:
                return L4Report(False, "l4_token_budget", edges_checked, tokens)
            for edge in self.graph.resolve(version_id, when):
                edges_checked += 1
                if edges_checked > self.max_steps:
                    return L4Report(False, "l4_step_budget", edges_checked, tokens)
                kind = self._kind(edge, text)
                if kind is None:
                    continue
                target = edge.get("target_version_id")
                resolved = bool(target and edge.get("resolve_status") == "resolved")
                target_text_value = (
                    target_text(target)
                    if resolved and target_text is not None
                    else ""
                )
                if relevance and not self._relevant(
                    kind,
                    edge,
                    text,
                    question,
                    claim_text,
                    target_text_value,
                    ):
                    skipped += 1
                    continue
                conditions.append((version_id, target))
                if not resolved:
                    reason = (
                        "unresolved_exception_reference"
                        if precise and kind == "exception"
                        else "unresolved_condition_reference"
                        if precise
                        else "missing_exception_basis"
                    )
                    return L4Report(
                        False, reason, edges_checked, tokens, tuple(conditions), skipped
                    )
                if target not in covered:
                    reason = (
                        "missing_exception_basis"
                        if kind == "exception" or not precise
                        else "missing_condition_basis"
                    )
                    return L4Report(
                        False, reason, edges_checked, tokens, tuple(conditions), skipped
                    )
        return L4Report(
            True,
            "l4_conditions_covered",
            edges_checked,
            tokens,
            tuple(conditions),
            skipped,
        )

    def review_versions(self, evidence_ids, texts, when: date) -> L4Report:
        """Legacy behaviour: any condition/exception edge must be covered."""
        return self._review(
            evidence_ids, texts, when, precise=False, relevance=False
        )

    def review_evidence(
        self,
        evidence_ids,
        texts,
        when: date,
        *,
        question="",
        claim_text="",
        target_text: Callable[[str], str] | None = None,
    ) -> L4Report:
        """Content/relevance-aware L4 check with precise reason codes."""
        return self._review(
            evidence_ids,
            texts,
            when,
            question=question,
            claim_text=claim_text,
            target_text=target_text,
            precise=True,
            relevance=True,
        )

    def discover_conditions(self, evidence_ids, texts, when: date):
        """Expose condition edges found by the gate, including missing-source errors."""
        return self.review_versions(evidence_ids, texts, when)
