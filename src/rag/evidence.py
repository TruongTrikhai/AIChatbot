"""Multi-evidence verification with explicit citation relations and bounded supplementation.

The primary passage is always verified as verbatim support. Related parent, child,
condition, exception, transitional, internal-clause, cross-document, implementing
guideline and definition evidence is either required, optional context, or recorded
as a precise missing-basis reason. Appearance in retrieval candidates alone never
establishes support: every cited row is checked again for source integrity, temporal
validity, manifest freshness, relation edge validity and verbatim content.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import re

from src.ingestion.amendments import corrected_interval
from src.ingestion.dated_references import DatedGraph
from src.rag.bm25 import interval
from src.rag.l4 import L4Gate
from src.rag.vector_store import Hit
from src.rag.verifier import CheckedClaim, Citation, Claim, Verifier

MAX_EVIDENCE_VERSION_NODES = 24
MAX_EVIDENCE_TOKENS = 2400
MAX_GRAPH_STEPS = 48
RELATION_PRIORITY = {
    "primary": 0,
    "child": 1,
    "exception": 2,
    "condition": 3,
    "transitional": 4,
    "internal_clause": 5,
    "cross_document": 6,
    "implementing_guideline": 7,
    "definition": 8,
    "parent": 9,
}
MANDATORY_RELATIONS = {
    "exception",
    "condition",
    "transitional",
    "internal_clause",
}
RENDER_RELATIONS = {
    "primary",
    "child",
    "exception",
    "condition",
    "transitional",
    "internal_clause",
}
MANDATORY_CUE = re.compile(
    r"\b(?:theo quy định|theo|tại|quy định tại|căn cứ)\b", re.I
)


@dataclass(frozen=True)
class EvidenceNode:
    row: dict
    relation: str
    required: bool
    source_version: str | None = None
    edge: dict | None = None
    render: bool = True


@dataclass(frozen=True)
class EvidenceResult:
    ok: bool
    reason_code: str
    level: str
    claims: tuple[CheckedClaim, ...] = ()
    nodes: tuple[EvidenceNode, ...] = ()
    conditions: tuple[tuple[str, str | None], ...] = ()
    notes: tuple[tuple[str, str], ...] = ()
    review_urls: tuple[str, ...] = ()
    tokens: int = 0
    steps: int = 0
    skipped_irrelevant: int = 0


def _active(row, when):
    start, stop = corrected_interval(row, interval(row))
    return start <= when.toordinal() < stop


def _failed(reason_code, level="L4", *, nodes=(), notes=(), review_urls=(), tokens=0, steps=0):
    return EvidenceResult(
        False,
        reason_code,
        level,
        nodes=tuple(nodes),
        notes=tuple(notes),
        review_urls=tuple(review_urls),
        tokens=tokens,
        steps=steps,
    )


# A selector may quote the right statute but a different legal situation.
# These are applicability guards for extracts, not a semantic entailment score.
_OPERATIVE_HEADING = re.compile(
    r"\b(?:nghiêm cấm|bị cấm|không được|phạt tiền|hành vi vi phạm|phải thông báo|"
    r"không áp dụng|được phép|không được phép|các trường hợp|quy định riêng)\b"
)
_SCOPE_TERMS = (
    (r"\bthử việc\b", r"\bthử việc\b"),
    (r"\b(?:làm khoán|lương khoán|giao khoán|theo khoán)\b", r"\bkhoán\b"),
    (r"\bchủ hộ kinh doanh\b", r"\bchủ hộ kinh doanh\b"),
    (r"\bphương pháp kê khai\b", r"\bkê khai\b"),
    (r"\bcầm cố\b", r"\bcầm cố\b"),
    (r"\b(?:phép năm|nghỉ (?:hằng|hàng) năm)\b", r"\b(?:phép năm|nghỉ (?:hằng|hàng) năm)\b"),
    (r"\b(?:ghi|lập|có phải lập) biên bản\b", r"\bbiên bản\b"),
    (r"\bthời hiệu\b", r"\bthời hiệu\b"),
    (
        r"\b(?:hưởng|trả|tính) (?:tiền )?(?:lương|mức) (?:làm thêm|tăng ca)\b",
        r"\b(?:làm thêm|tăng ca)\b",
    ),
)
_RESTRICTED_SCOPE = re.compile(
    r"\b(?:giúp việc gia đình|người lao động cao tuổi|người lao động chưa thành niên|"
    r"lao động là người khuyết tật|lao động là người nước ngoài)\b"
)


def _plain(text):
    return " ".join(text.casefold().split())


def _answers_scope(question, nodes):
    """Reject known scope mismatches. Hidden citations cannot satisfy a user-facing answer."""
    query = _plain(question or "")
    if not query or re.match(r"^(?:trích|đọc|tra cứu|cho xem)\s+(?:nguyên văn\s+)?điều \d", query):
        return True
    visible = _plain(" ".join(n.row["verbatim_text"] for n in nodes if n.render))
    primary = _plain(nodes[0].row["verbatim_text"])
    if "chấm dứt hợp đồng" in query and "chấm dứt hợp đồng" not in visible:
        return False
    for node in nodes:
        if node.relation == "parent":
            scope = _RESTRICTED_SCOPE.search(_plain(node.row["verbatim_text"]))
            if scope:
                subject = re.escape(scope[0])
                if scope[0] == "lao động là người khuyết tật":
                    subject = r"(?:người|lao động(?: là người)?) khuyết tật"
                if not re.search(rf"\b{subject}\b", query) or re.search(
                    rf"\b(?:không|chưa) (?:phải )?(?:là )?(?:người )?{subject}\b", query
                ):
                    return False
    if "một hợp đồng" in query and "nhiều hợp đồng" in primary:
        return False
    return all(
        not re.search(trigger, query) or re.search(required, visible)
        for trigger, required in _SCOPE_TERMS
    )


def _composite_judge(claim, question, facts, passages):
    quotes = [citation.quote.strip() for citation in claim.citations]
    if not quotes or not quotes[0]:
        return "insufficient"
    if claim.claim_text.strip() != quotes[0]:
        return "insufficient"
    if any(not quote or quote not in passage for quote, passage in zip(quotes, passages, strict=True)):
        return "insufficient"
    return "supported"


def _mock_expansion_nodes(primary_row, candidates, plan, store, expander):
    """Backward-compatible path for synthetic unittest mocks (not production graphs)."""
    expansion = expander.expand(
        [Hit(primary_row, 1.0, {}, {})], plan.applicable_date, max_hops=1, budget=1200, **plan.filters
    )
    nodes = [EvidenceNode(primary_row, "primary", True)]
    notes = []
    reasons = {
        "condition": "missing_condition_basis",
        "exception": "missing_exception_basis",
        "internal_clause": "missing_internal_clause_basis",
        "transitional": "transition_requires_review",
        "cross_document": "missing_cross_reference_basis",
    }
    if expansion.reading_links:
        urls = []
        for link in expansion.reading_links:
            url = getattr(link, "url", None)
            if isinstance(url, str) and url:
                urls.append(url)
            related = getattr(link, "related_urls", ())
            if isinstance(related, (tuple, list)):
                urls.extend(value for value in related if isinstance(value, str) and value)
        return None, _failed("reading_link_requires_review", review_urls=tuple(urls))
    if expansion.skipped:
        return None, _failed("expansion_skipped_reference")
    if expansion.deferred:
        return None, _failed("evidence_token_budget")
    for addition in expansion.additions:
        if addition.relation == "parent":
            continue
        target_row = next(
            (
                row
                for row in store.chunks.values()
                if row["version_id"] == addition.target
            ),
            None,
        )
        if addition.relation in MANDATORY_RELATIONS or addition.relation in {
            "cross_document",
            "definition",
            "implementing_guideline",
        }:
            if target_row is None or target_row["chunk_id"] not in candidates:
                if addition.relation in {"condition", "exception"} or addition.relation in MANDATORY_RELATIONS:
                    return None, _failed(
                        reasons.get(addition.relation, "missing_condition_basis")
                    )
                notes.append((addition.relation, "optional_reference_absent"))
                continue
            nodes.append(
                EvidenceNode(
                    target_row,
                    addition.relation,
                    addition.relation in MANDATORY_RELATIONS,
                    addition.source,
                    render=addition.relation in RENDER_RELATIONS,
                )
            )
    return nodes, notes


def verify_evidence(
    primary_row,
    candidates,
    plan,
    store,
    verifier: Verifier,
    expander,
    gate: L4Gate | None,
    manifest,
    *,
    question: str | None = None,
    facts=None,
    max_tokens: int = MAX_EVIDENCE_TOKENS,
):
    """Assemble and verify the relevant evidence set for one selected passage."""
    when = plan.applicable_date
    query_date = plan.timing.query_date
    question = plan.query.original_query if question is None else question
    if type(when) is not date:
        return _failed("unresolved_date", "L2")
    if primary_row.get("chunk_id") not in candidates:
        return _failed("not_retrieved", "L1")
    if store.chunks.get(primary_row["chunk_id"]) != primary_row:
        return _failed("source_mismatch", "L1")
    if not isinstance(primary_row.get("verbatim_text"), str) or not primary_row["verbatim_text"].strip():
        return _failed("source_mismatch", "L1")

    docs = {doc.doc_number: doc for doc in manifest.get_effective_documents(when)}
    validated = {}

    def validate_row(row):
        cid = row["chunk_id"]
        if cid in validated:
            return validated[cid]
        reason = None
        if store.chunks.get(cid) != row:
            reason = "source_mismatch"
        elif not isinstance(row.get("verbatim_text"), str) or not row["verbatim_text"].strip():
            reason = "source_mismatch"
        else:
            doc = docs.get(row["doc_number"])
            if not doc or doc.official_source_url != row["source_url"]:
                reason = "source_mismatch"
            elif (
                doc.is_stale(query_date, manifest.stale_after_days)
                or doc.last_verified_at.isoformat() != row["last_verified_at"]
            ):
                reason = "stale_source"
            elif (
                not row.get("source_url")
                or sha256(row["verbatim_text"].encode()).hexdigest() != row["content_hash"]
            ):
                reason = "source_mismatch"
            else:
                temporal = verifier._temporal(row, when)
                if temporal:
                    reason = temporal
        validated[cid] = reason
        return reason

    primary_reason = validate_row(primary_row)
    if primary_reason:
        level = "L2" if primary_reason in {
            "inactive_version",
            "ambiguous_version",
            "inconsistent_interval",
            "transition_requires_review",
        } else "L1"
        return _failed(primary_reason, level)

    graph = getattr(expander, "graph", None)
    real_graph = isinstance(graph, DatedGraph)

    if not real_graph:
        nodes, extra = _mock_expansion_nodes(primary_row, candidates, plan, store, expander)
        if nodes is None:
            return extra
        notes = list(extra)
        version_texts = {}
        for node in nodes:
            version_texts[node.row["version_id"]] = (
                version_texts.get(node.row["version_id"], "")
                + node.row["verbatim_text"]
            )
        try:
            result = _verify_composite(
                nodes,
                version_texts,
                primary_row,
                store,
                verifier,
                gate,
                when,
                question,
                facts,
                notes,
            )
        except Exception:
            return _failed("evidence_validation_failed", "L1", nodes=nodes, notes=notes)
        return result

    def rows_for_version(vid):
        cids = sorted(verifier.parts.get(vid, ()))
        rows = [store.chunks.get(cid) for cid in cids]
        if not cids or any(row is None for row in rows):
            return None
        return rows

    def text_for_version(vid):
        rows = rows_for_version(vid)
        if not rows:
            return ""
        return "".join(row["verbatim_text"] for row in rows)

    nodes = []
    seen_chunks = set()
    seen_versions = set()
    version_texts = {}
    version_primary_row = {}
    tokens = 0
    steps = 0
    notes = []
    review_urls = []
    skipped_irrelevant = 0

    def add_version(
        vid,
        relation,
        *,
        required,
        source_version=None,
        edge=None,
        render=None,
        primary_cid=None,
    ):
        nonlocal tokens
        if vid in seen_versions:
            return None
        if len(seen_versions) >= MAX_EVIDENCE_VERSION_NODES:
            return "evidence_node_budget" if required else "over_budget_optional"
        rows = rows_for_version(vid)
        if not rows:
            return "incomplete_provision" if required else "over_budget_optional"
        if primary_cid is not None:
            rows = sorted(
                rows, key=lambda row: (row["chunk_id"] != primary_cid, row["chunk_id"])
            )
        for row in rows:
            reason = validate_row(row)
            if reason:
                return reason if required else "over_budget_optional"
        cost = sum(int(expander.count(row["verbatim_text"])) for row in rows)
        if nodes and tokens + cost > max_tokens:
            return "evidence_token_budget" if required else "over_budget_optional"
        if not nodes and cost > max_tokens:
            return "evidence_token_budget"
        render_flag = relation in RENDER_RELATIONS if render is None else render
        for row in rows:
            if row["chunk_id"] in seen_chunks:
                continue
            seen_chunks.add(row["chunk_id"])
            nodes.append(
                EvidenceNode(
                    row,
                    relation,
                    required,
                    source_version,
                    edge,
                    render_flag,
                )
            )
            version_texts[vid] = version_texts.get(vid, "") + row["verbatim_text"]
        seen_versions.add(vid)
        version_primary_row[vid] = rows[0]
        tokens += cost
        return None

    primary_vid = primary_row["version_id"]
    primary_pid = primary_row["provision_id"]
    error = add_version(
        primary_vid,
        "primary",
        required=True,
        primary_cid=primary_row["chunk_id"],
    )
    if error:
        return _failed(error, "L1" if error != "evidence_token_budget" else "L4")

    # A point may depend on both its introductory clause and the article title.
    # Read up to two ancestors, with the same date, source and token checks.
    parent_pid = graph.nodes.get(primary_vid, {}).get("parent_provision_id")
    for depth in range(2):
        if not parent_pid:
            break
        active_parents = [
            vid for vid in graph.versions.get(parent_pid, ()) if graph.effective(vid, when)
        ]
        if len(active_parents) != 1 or active_parents[0] in seen_versions:
            return _failed("missing_parent_context", nodes=nodes)
        parent = active_parents[0]
        parent_text = _plain(text_for_version(parent))
        if not parent_text:
            return _failed("missing_parent_context", nodes=nodes)
        operative = bool(_OPERATIVE_HEADING.search(parent_text)) or (
            depth == 0 and (
                parent_text.endswith(":") or not parent_text.startswith("điều ")
                or "nghỉ hằng năm" in parent_text or "nghỉ hàng năm" in parent_text
            )
        )
        error = add_version(parent, "parent", required=False, render=operative)
        if error:
            return _failed("missing_parent_context", nodes=nodes)
        parent_pid = graph.nodes.get(parent, {}).get("parent_provision_id")

    # Active child provisions complete an enumerated parent clause.
    child_versions = []
    for child_pid, spans in verifier.child_provisions.get(primary_pid, {}).items():
        if not any(start <= when.toordinal() < stop for start, stop in spans):
            continue
        active_rows = [
            row
            for row in verifier.provision_rows.get(child_pid, ())
            if _active(row, when)
        ]
        if not active_rows:
            continue
        child_vids = sorted({row["version_id"] for row in active_rows})
        if len(child_vids) != 1:
            return _failed("incomplete_provision", "L2", nodes=nodes, notes=notes)
        child_versions.append(child_vids[0])
    for child_vid in sorted(set(child_versions)):
        error = add_version(child_vid, "child", required=True, render=True)
        if error:
            reason = "incomplete_provision" if error != "evidence_token_budget" else error
            return _failed(
                reason,
                "L4",
                nodes=nodes,
                notes=notes,
                tokens=tokens,
                steps=steps,
            )

    combined_primary = "".join(
        node.row["verbatim_text"]
        for node in nodes
        if node.row["version_id"] == primary_vid
    ).strip()
    if combined_primary.endswith(":") and not child_versions:
        return _failed("incomplete_provision", "L4", nodes=nodes, notes=notes)

    # Traverse graph edges of the primary provision, its children and mandatory
    # evidence; optional parent titles are context only.
    queue = deque(
        node.row["version_id"]
        for node in nodes
        if node.relation in {"primary", "child"} or node.required
    )
    scanned = set()
    while queue:
        source_vid = queue.popleft()
        if source_vid in scanned:
            continue
        scanned.add(source_vid)
        source_text = version_texts.get(source_vid, "")
        for edge in graph.resolve(source_vid, when):
            steps += 1
            if steps > MAX_GRAPH_STEPS:
                return _failed(
                    "l4_step_budget",
                    "L4",
                    nodes=nodes,
                    notes=notes,
                    tokens=tokens,
                    steps=steps,
                )
            link = edge.get("reading_link")
            if link is not None:
                url = getattr(link, "url", None)
                if isinstance(url, str) and url:
                    review_urls.append(url)
                related = getattr(link, "related_urls", ())
                if isinstance(related, (tuple, list)):
                    review_urls.extend(
                        value for value in related if isinstance(value, str) and value
                    )
                return _failed(
                    "reading_link_requires_review",
                    "L4",
                    nodes=nodes,
                    notes=notes,
                    review_urls=review_urls,
                    tokens=tokens,
                    steps=steps,
                )
            kind = L4Gate._kind(edge, source_text) or edge.get("reference_type") or ""
            if kind == "parent":
                continue
            target = (
                edge.get("target_version_id")
                if edge.get("resolve_status") == "resolved"
                else None
            )
            target_text = text_for_version(target) if target else ""

            if kind in {"condition", "exception"}:
                if not gate or not gate._relevant(
                    kind,
                    edge,
                    source_text,
                    question or "",
                    primary_row["verbatim_text"],
                    target_text,
                ):
                    skipped_irrelevant += 1
                    continue

            if kind == "condition":
                mandatory = True
                reason_missing = "missing_condition_basis"
                reason_unresolved = "unresolved_condition_reference"
            elif kind == "exception":
                mandatory = True
                reason_missing = "missing_exception_basis"
                reason_unresolved = "unresolved_exception_reference"
            elif kind == "internal_clause":
                mandatory = True
                reason_missing = "missing_internal_clause_basis"
                reason_unresolved = "unresolved_internal_clause_reference"
            elif kind == "transitional":
                mandatory = True
                reason_missing = "transition_requires_review"
                reason_unresolved = "transition_requires_review"
            elif kind == "cross_document":
                end = edge.get("normalized_start") or 0
                window = source_text[max(0, end - 140) : end]
                mandatory = bool(MANDATORY_CUE.search(window))
                reason_missing = "missing_cross_reference_basis"
                reason_unresolved = "unresolved_cross_reference"
            else:
                mandatory = False
                reason_missing = "optional_reference_absent"
                reason_unresolved = "optional_reference_unresolved"

            if target is None:
                if mandatory:
                    return _failed(
                        reason_unresolved,
                        "L4",
                        nodes=nodes,
                        notes=notes,
                        tokens=tokens,
                        steps=steps,
                    )
                notes.append((kind or "reference", "unresolved"))
                continue
            if target in seen_versions:
                continue
            if target not in verifier.parts:
                if mandatory:
                    return _failed(
                        reason_missing,
                        "L4",
                        nodes=nodes,
                        notes=notes,
                        tokens=tokens,
                        steps=steps,
                    )
                notes.append((kind or "reference", "target_absent"))
                continue
            if not mandatory:
                candidate_versions = {
                    row["version_id"] for row in candidates.values()
                }
                notes.append(
                    (
                        kind or "reference",
                        "optional_context_in_candidates"
                        if target in candidate_versions
                        else "optional_context_not_in_candidates",
                    )
                )
                continue
            error = add_version(
                target,
                kind or "reference",
                required=mandatory,
                source_version=source_vid,
                edge=edge,
                render=mandatory and kind in RENDER_RELATIONS,
            )
            if error:
                if mandatory:
                    if error == "over_budget_optional":
                        error = reason_missing
                    return _failed(
                        error,
                        "L4",
                        nodes=nodes,
                        notes=notes,
                        tokens=tokens,
                        steps=steps,
                    )
                notes.append((kind or "reference", error))
                continue
            if mandatory and target not in scanned:
                queue.append(target)

    # Verify the complete evidence set, its completeness and L4 conditions.
    try:
        result = _verify_composite(
            nodes,
            version_texts,
            primary_row,
            store,
            verifier,
            gate,
            when,
            question,
            facts,
            notes,
            steps=steps,
            skipped_irrelevant=skipped_irrelevant,
            review_urls=review_urls,
            tokens=tokens,
        )
    except Exception:
        return _failed(
            "evidence_validation_failed",
            "L1",
            nodes=nodes,
            notes=notes,
            tokens=tokens,
            steps=steps,
        )
    return result


def _verify_composite(
    nodes,
    version_texts,
    primary_row,
    store,
    verifier,
    gate,
    when,
    question,
    facts,
    notes,
    *,
    steps=0,
    skipped_irrelevant=0,
    review_urls=(),
    tokens=0,
):
    ordered = sorted(
        enumerate(nodes),
        key=lambda item: (RELATION_PRIORITY.get(item[1].relation, 99), item[0]),
    )
    ordered_nodes = tuple(node for _, node in ordered)
    if not _answers_scope(question, ordered_nodes):
        return _failed("question_scope_mismatch", "L3", nodes=ordered_nodes, notes=notes,
                       tokens=tokens, steps=steps)
    citations = tuple(
        Citation(
            chunk_id=node.row["chunk_id"],
            doc_number=node.row["doc_number"],
            quote=node.row["verbatim_text"].strip(),
        )
        for node in ordered_nodes
    )
    if any(
        len(c.quote) > 4096 or not c.quote or c.quote not in node.row["verbatim_text"]
        for c, node in zip(citations, ordered_nodes, strict=True)
    ):
        return _failed(
            "evidence_text_budget",
            "L1",
            nodes=ordered_nodes,
            notes=notes,
            tokens=tokens,
            steps=steps,
        )
    claim_text = primary_row["verbatim_text"].strip()
    if len(claim_text) > 4096:
        return _failed("evidence_text_budget", "L1", nodes=ordered_nodes, notes=notes)
    claim = Claim(
        claim_id="c1",
        claim_text=claim_text,
        evidence_version_ids=tuple(node.row["version_id"] for node in ordered_nodes),
        citations=citations,
    )
    retrieved = {node.row["chunk_id"]: node.row for node in ordered_nodes}
    primary_vid = primary_row["version_id"]
    checked = verifier.check(
        claim,
        retrieved,
        when,
        question=question,
        facts=facts or primary_row_facts(when),
        judge=_composite_judge,
        completeness_versions=(primary_vid,),
    )
    if checked.verdict != "supported":
        return EvidenceResult(
            False,
            checked.reason_code,
            checked.level,
            nodes=ordered_nodes,
            notes=tuple(notes),
            review_urls=tuple(review_urls),
            tokens=tokens,
            steps=steps,
            skipped_irrelevant=skipped_irrelevant,
        )
    if gate is not None:
        texts_by_version = {}
        for node in ordered_nodes:
            texts_by_version[node.row["version_id"]] = (
                texts_by_version.get(node.row["version_id"], "")
                + node.row["verbatim_text"]
            )
        report = gate.review_evidence(
            tuple(texts_by_version),
            texts_by_version,
            when,
            question=question or "",
            claim_text=claim_text,
            target_text=lambda vid: _store_text_for_version(verifier, store, vid),
        )
        if not report.ok:
            return EvidenceResult(
                False,
                report.reason_code,
                "L4",
                nodes=ordered_nodes,
                conditions=report.conditions,
                notes=tuple(notes),
                review_urls=tuple(review_urls),
                tokens=tokens,
                steps=steps,
                skipped_irrelevant=max(skipped_irrelevant, report.skipped_irrelevant),
            )
    else:
        report = None

    reason_code = (
        "verified_extract"
        if len(ordered_nodes) == 1
        else "verified_multi_evidence"
    )
    render_nodes = [node for node in ordered_nodes if node.render] or [ordered_nodes[0]]
    claims = []
    # Keep the primary as the verified claim, but read introductory material first.
    primary_claim = render_nodes[0]
    claims.append(
        CheckedClaim(
            claim_id="c1",
            claim_text=primary_claim.row["verbatim_text"].strip(),
            evidence_version_ids=tuple(node.row["version_id"] for node in ordered_nodes),
            citations=citations,
            verdict="supported",
            reason_code=reason_code,
            level="L4",
        )
    )
    for index, node in enumerate(render_nodes[1:], 2):
        claims.append(
            CheckedClaim(
                claim_id=f"c{index}",
                claim_text=node.row["verbatim_text"].strip(),
                evidence_version_ids=(node.row["version_id"],),
                citations=(
                    Citation(
                        chunk_id=node.row["chunk_id"],
                        doc_number=node.row["doc_number"],
                        quote=node.row["verbatim_text"].strip(),
                    ),
                ),
                verdict="supported",
                reason_code="verified_related_evidence",
                level="L4",
            )
        )
    intro = [i for i, node in enumerate(render_nodes) if node.relation == "parent"]
    if intro:
        # Parents were collected nearest first. Preserve chunk order within a version.
        parents = list(dict.fromkeys(render_nodes[i].row["version_id"] for i in intro))
        claims = [
            claims[i] for vid in reversed(parents) for i in intro
            if render_nodes[i].row["version_id"] == vid
        ] + [c for i, c in enumerate(claims) if i not in intro]
    return EvidenceResult(
        True,
        reason_code,
        "L4",
        claims=tuple(claims),
        nodes=ordered_nodes,
        conditions=report.conditions if report else (),
        notes=tuple(notes),
        review_urls=tuple(review_urls),
        tokens=tokens,
        steps=steps,
        skipped_irrelevant=max(
            skipped_irrelevant, report.skipped_irrelevant if report else 0
        ),
    )


def primary_row_facts(when):
    from src.rag.query_router import Facts

    return Facts(applicable_date=when)


def _store_text_for_version(verifier, store, vid):
    cids = sorted(verifier.parts.get(vid, ()))
    rows = [store.chunks.get(cid) for cid in cids]
    if not rows or any(row is None for row in rows):
        return ""
    return "".join(row["verbatim_text"] for row in rows)
