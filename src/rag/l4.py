"""D24 L4 MVP: deterministic condition/exception gate over the reference graph.

An L4 obligation exists when a cited version has a graph edge that signals a legal
condition or exception (reference_type condition/exception, or the same lexical cue
that Expander already uses). Such an obligation is satisfied only when its resolved
target version is also covered by the claim evidence. Traversal is bounded by a step
limit and a token budget; exceeding either limit fails closed.

This is a partial MVP, not a complete catalogue of legal exceptions.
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


@dataclass(frozen=True)
class L4Report:
    ok: bool
    reason_code: str
    edges_checked: int
    tokens: int
    conditions: tuple[tuple[str, str | None], ...] = ()


class L4Gate:
    """Bounded condition/exclusion check on a DatedGraph."""

    def __init__(
        self,
        graph,
        count: Callable[[str], int] | None = None,
        *,
        max_steps: int = 24,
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
    def _is_condition(edge, text):
        kind = edge.get("reference_type") or ""
        if kind in CONDITION_KINDS:
            return True
        if kind in REFERENCE_KINDS:
            end = edge.get("normalized_start") or 0
            prefix = text[max(0, end - 140) : end]
            window = re.split(r"[.;:]", prefix)[-1]
            return bool(CONDITION_DISCOVERY.search(window) or CONDITION.search(window))
        return False

    def review_versions(self, evidence_ids, texts, when: date) -> L4Report:
        """Return ok=False when a source is missing/empty or a condition is unresolved."""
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
        for version_id in evidence_ids:
            text = texts[version_id]
            tokens += int(self.count(text))
            if tokens > self.token_budget:
                return L4Report(False, "l4_token_budget", edges_checked, tokens)
            for edge in self.graph.resolve(version_id, when):
                edges_checked += 1
                if edges_checked > self.max_steps:
                    return L4Report(False, "l4_step_budget", edges_checked, tokens)
                if not self._is_condition(edge, text):
                    continue
                target = edge.get("target_version_id")
                conditions.append((version_id, target))
                if not target or edge.get("resolve_status") != "resolved":
                    return L4Report(
                        False,
                        "missing_exception_basis",
                        edges_checked,
                        tokens,
                        tuple(conditions),
                    )
                if target not in covered:
                    return L4Report(
                        False,
                        "missing_exception_basis",
                        edges_checked,
                        tokens,
                        tuple(conditions),
                    )
        return L4Report(
            True, "l4_conditions_covered", edges_checked, tokens, tuple(conditions)
        )

    def discover_conditions(self, evidence_ids, texts, when: date):
        """Expose condition edges found by the gate, including missing-source errors."""
        return self.review_versions(evidence_ids, texts, when)
