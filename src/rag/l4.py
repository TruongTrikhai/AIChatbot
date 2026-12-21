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


@dataclass(frozen=True)
class L4Report:
    ok: bool
    reason_code: str
    edges_checked: int
    tokens: int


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
            prefix = text[max(0, end - 100) : end]
            window = re.split(r"[.;:]", prefix)[-1]
            return bool(CONDITION.search(window))
        return False

    def review_versions(self, evidence_ids, texts, when: date) -> L4Report:
        """Return ok=False when a condition/exception target is missing or unresolvable."""
        covered = set(evidence_ids)
        tokens = 0
        edges_checked = 0
        for version_id in evidence_ids:
            text = texts.get(version_id, "")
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
                if not target or edge.get("resolve_status") != "resolved":
                    return L4Report(False, "missing_exception_basis", edges_checked, tokens)
                if target not in covered:
                    return L4Report(False, "missing_exception_basis", edges_checked, tokens)
        return L4Report(True, "l4_conditions_covered", edges_checked, tokens)
