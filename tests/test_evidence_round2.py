"""Round-2 multi-evidence verification regressions with synthetic labour-law rows."""

from datetime import date
from hashlib import sha256
from types import SimpleNamespace

from src.ingestion.chunker import provision_id
from src.ingestion.dated_references import DatedGraph
from src.ingestion.manifest import load_legal_manifest
from src.rag import evidence
from src.rag.evidence import verify_evidence
from src.rag.l4 import L4Gate
from src.rag.query_rewriter import rewrite
from src.rag.query_router import Facts
from src.rag.vector_store import VectorStore
from src.rag.verifier import Verifier

DAY = date(2026, 12, 21)
MANIFEST = load_legal_manifest()
DOC = next(d for d in MANIFEST.documents if d.doc_number == "45/2019/QH14")


def row(path, text, *, parent=None, valid_from="2021-01-01", valid_to=None):
    pid = provision_id(DOC.doc_number, path)
    vid = pid + "_v1"
    return dict(
        chunk_id=vid + "_c01",
        version_id=vid,
        provision_id=pid,
        doc_number=DOC.doc_number,
        doc_title=DOC.doc_title,
        hierarchy_path=path,
        verbatim_text=text,
        content_hash=sha256(text.encode()).hexdigest(),
        valid_from=valid_from,
        valid_to=valid_to,
        source_url=DOC.official_source_url,
        last_verified_at=DOC.last_verified_at.isoformat(),
        transitional_rules=[],
        topic_tags=list(DOC.topics),
        parent_provision_id=parent,
        start=0,
    )


def plan_for(question, topics=("contract_probation",)):
    return SimpleNamespace(
        applicable_date=DAY,
        timing=SimpleNamespace(query_date=DAY, event_date=None, event_start=None, event_end=None, periods=()),
        query=rewrite(question),
        facts=Facts(),
        topics=topics,
        excluded_topics=(),
        excluded_domains=(),
        missing_facts=(),
        calculation=None,
        filters={},
    )


class ExpanderStub:
    def __init__(self, graph):
        self.graph = graph

    def count(self, text):
        return max(1, len(text.split()))


def edge(source, target, kind, start=0):
    return dict(
        source_version_id=source["version_id"],
        target_provision_id=target["provision_id"],
        target_version_id=target["version_id"],
        reference_type=kind,
        resolve_status="resolved",
        reason=None,
        normalized_start=start,
    )


def graph_for(rows, edges=()):
    return DatedGraph({r["version_id"]: r for r in rows}, list(edges))


def verify(
    rows,
    primary,
    edges=(),
    question="Hợp đồng lao động có bắt buộc bằng văn bản không?",
    *,
    store_rows=None,
):
    store = VectorStore(rows=rows if store_rows is None else store_rows)
    graph = graph_for(rows, edges)
    expander = ExpanderStub(graph)
    gate = L4Gate(graph, count=lambda t: max(1, len(t.split())))
    candidates = {
        r["chunk_id"]: r for r in (rows if store_rows is None else store_rows)
    }
    return verify_evidence(
        primary,
        candidates,
        plan_for(question),
        store,
        Verifier(store.chunks),
        expander,
        gate,
        MANIFEST,
        question=question,
    )


def test_parent_structural_context_is_not_a_missing_exception():
    parent = row(["Điều 201"], "Điều 201. Hình thức hợp đồng lao động")
    primary = row(
        ["Điều 201", "Khoản 1"],
        "1. Hợp đồng lao động phải được giao kết bằng văn bản, trừ trường hợp quy định tại khoản 2.",
        parent=parent["provision_id"],
    )
    result = verify([parent, primary], primary)
    assert result.ok and result.reason_code == "verified_multi_evidence"
    assert {node.relation for node in result.nodes} == {"primary", "parent"}
    assert "Hình thức hợp đồng lao động" not in result.claims[0].claim_text
    assert result.claims[0].claim_text.startswith("1. Hợp đồng lao động")


def test_exception_target_supplied_or_cleanly_missing_with_precise_code():
    parent = row(["Điều 201"], "Điều 201. Hình thức hợp đồng lao động")
    primary = row(
        ["Điều 201", "Khoản 1"],
        "1. Hợp đồng lao động phải được giao kết bằng văn bản, trừ trường hợp quy định tại khoản 2.",
        parent=parent["provision_id"],
    )
    exception = row(
        ["Điều 201", "Khoản 2"],
        "2. Hợp đồng lao động theo mùa vụ hoặc công việc dưới 3 tháng có thể giao kết bằng lời nói.",
    )
    edges = [edge(primary, exception, "exception", start=80)]
    ok = verify([parent, primary, exception], primary, edges)
    assert ok.ok and any(node.relation == "exception" for node in ok.nodes)
    assert exception["verbatim_text"] in "\n".join(c.claim_text for c in ok.claims)
    missing = verify(
        [parent, primary, exception],
        primary,
        edges,
        store_rows=[parent, primary],
    )
    assert not missing.ok and missing.reason_code == "missing_exception_basis"
    assert missing.claims == ()
    unresolved = verify(
        [parent, primary],
        primary,
        edges,
    )
    assert unresolved.reason_code == "unresolved_exception_reference"


def test_condition_reference_and_missing_internal_clause_are_distinct():
    primary = row(
        ["Điều 202", "Khoản 1"],
        "1. Người lao động được hưởng trợ cấp nếu đáp ứng điều kiện tại khoản 2 Điều này.",
    )
    condition = row(["Điều 202", "Khoản 2"], "2. Điều kiện là đã làm việc đủ 12 tháng.")
    edges = [edge(primary, condition, "condition", start=60)]
    missing = verify(
        [primary, condition],
        primary,
        edges,
        store_rows=[primary],
    )
    assert missing.reason_code == "missing_condition_basis"
    ok = verify([primary, condition], primary, edges)
    assert ok.ok and any(node.relation == "condition" for node in ok.nodes)
    internal_missing = verify(
        [primary],
        primary,
        [
            dict(
                edge(primary, condition, "internal_clause", start=0),
                resolve_status="unresolved",
                target_version_id=None,
            )
        ],
    )
    assert internal_missing.reason_code == "unresolved_internal_clause_reference"


def test_enumeration_children_complete_the_primary_clause():
    primary = row(
        ["Điều 203", "Khoản 1"],
        "1. Nội dung chủ yếu của hợp đồng lao động gồm:",
    )
    child_a = row(
        ["Điều 203", "Khoản 1", "Điểm a"],
        "a) Tên và địa chỉ của người sử dụng lao động;",
        parent=primary["provision_id"],
    )
    child_b = row(
        ["Điều 203", "Khoản 1", "Điểm b"],
        "b) Công việc và địa điểm làm việc;",
        parent=primary["provision_id"],
    )
    result = verify([primary, child_a, child_b], primary)
    assert result.ok and {node.relation for node in result.nodes} == {"primary", "child"}
    answer = "\n".join(claim.claim_text for claim in result.claims)
    assert "Tên và địa chỉ" in answer and "Công việc và địa điểm" in answer


def test_tampered_candidate_content_and_budget_fail_closed(monkeypatch):
    primary = row(["Điều 204", "Khoản 1"], "1. Nội dung thử nghiệm.")
    tampered = dict(primary, verbatim_text=primary["verbatim_text"] + " bịa thêm")
    store = VectorStore(rows=[primary])
    graph = graph_for([primary])
    expander = ExpanderStub(graph)
    gate = L4Gate(graph, count=lambda t: 1)
    result = verify_evidence(
        tampered,
        {tampered["chunk_id"]: tampered},
        plan_for("Câu hỏi?"),
        store,
        Verifier(store.chunks),
        expander,
        gate,
        MANIFEST,
        question="Câu hỏi?",
    )
    assert not result.ok and result.reason_code == "source_mismatch"

    monkeypatch.setattr(evidence, "MAX_GRAPH_STEPS", 0)
    primary2 = row(["Điều 205", "Khoản 1"], "1. Nội dung khác.")
    target = row(["Điều 205", "Khoản 2"], "2. Điều kiện khác.")
    result2 = verify(
        [primary2, target],
        primary2,
        [edge(primary2, target, "condition", start=0)],
    )
    assert not result2.ok and result2.reason_code == "l4_step_budget"


def test_l4_gate_relevance_skips_pure_transcription_but_blocks_application():
    primary = row(["Điều 206", "Khoản 1"], "1. Hạn nộp phiếu là 5 ngày.")
    condition = row(
        ["Điều 206", "Khoản 2"], "2. Phiếu phải có chữ ký của cả hai bên."
    )
    edges = [edge(primary, condition, "condition", start=0)]
    graph = graph_for([primary, condition], edges)
    gate = L4Gate(graph, count=lambda t: 1)
    texts = {primary["version_id"]: primary["verbatim_text"]}
    transcription = gate.review_evidence(
        (primary["version_id"],),
        texts,
        DAY,
        question="",
        claim_text=primary["verbatim_text"],
        target_text=lambda vid: condition["verbatim_text"],
    )
    assert transcription.ok and transcription.skipped_irrelevant == 1
    application = gate.review_evidence(
        (primary["version_id"],),
        texts,
        DAY,
        question="Tôi nộp phiếu nhưng chỉ một bên ký thì có đủ không?",
        claim_text=primary["verbatim_text"],
        target_text=lambda vid: condition["verbatim_text"],
    )
    assert not application.ok and application.reason_code == "missing_condition_basis"


def test_prohibition_heading_precedes_list_item():
    parent = row(["Điều 209"], "Điều 209. Các hành vi bị nghiêm cấm")
    child = row(["Điều 209", "Khoản 1"], "1. Cầm cố hồ sơ bảo hiểm.", parent=parent["provision_id"])
    result = verify([parent, child], child, question="Có được cầm cố hồ sơ bảo hiểm không?")
    assert result.ok
    assert [c.claim_text for c in result.claims] == [
        parent["verbatim_text"],
        child["verbatim_text"],
    ]
    assert not verify([child], child).ok


def test_verbatim_quote_does_not_cover_a_different_scope():
    quote = row(["Điều 210"], "1. Khi nghỉ hằng năm, người lao động được tạm ứng lương.")
    for question in (
        "Tôi làm khoán thì được tạm ứng lương thế nào?",
        "Hợp đồng thử việc cần ghi những nội dung nào?",
    ):
        result = verify([quote], quote, question=question)
        assert not result.ok and result.reason_code == "question_scope_mismatch"
        assert not result.claims


def test_restricted_scope_accepts_equivalent_worker_description_but_not_negation():
    parent = row(["Điều 211"], "Điều 211. Chính sách cho lao động là người khuyết tật")
    child = row(["Điều 211", "Khoản 1"], "1. Hỗ trợ đào tạo.", parent=parent["provision_id"])
    for status, eligible in [
        ("là người lao động khuyết tật", True),
        ("không phải là người lao động khuyết tật", False),
        ("là người lao động", False),
    ]:
        result = verify([parent, child], child, question=f"Tôi {status}, được hỗ trợ gì?")
        assert result.ok == eligible
