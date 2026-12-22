"""Fictional D16 verifier fixtures. No corpus, Dev or Blind input. Labels await human review."""

from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from src.ingestion.chunker import provision_id
from src.rag.verifier import Citation, Claim, Verifier, extractive

TODAY = "2026-01-01"
LABELS = ("supported", "contradicted", "insufficient")


def source(n, text, *, doc="00/2024/TEST", version=1, start="2024-01-01", end=None):
    path = [f"Điều {n}"]
    pid = provision_id(doc, path)
    vid = f"{pid}_v{version}"
    return dict(
        doc_number=doc,
        hierarchy_path=path,
        provision_id=pid,
        version_id=vid,
        chunk_id=f"{vid}_c01",
        verbatim_text=text,
        valid_from=start,
        valid_to=end,
        source_url=f"https://example.invalid/{doc}",
        content_hash=sha256(text.encode()).hexdigest(),
        transitional_rules=[],
    )


OLD = source(1, "Hạn nộp phiếu là 3 ngày.", end="2025-01-01")
DEADLINE = source(1, "Hạn nộp phiếu là 5 ngày.", version=2, start="2025-01-01")
TICKETS = source(2, "Chỉ tổ X có quyền nhận vé, định mức là 4 vé mỗi tháng.")
VALUE = source(3, "Mỗi vé trị giá 7 điểm.")
PAUSE = source(4, "Tổ X không được cấp vé trong tháng tạm dừng.")
SIGNATURES = source(5, "Phiếu phải có chữ ký của cả hai bên.")
SHIFT = source(6, "Mỗi ca có đúng 2 giờ, mỗi giờ tính 9 điểm.")
LEAVE = source(7, "Người trực được nghỉ đúng 6 ngày mỗi năm.")
ARCHIVE = source(8, "Danh sách được lưu tại phòng A.", doc="01/2024/TEST")
EXCHANGE = source(9, "Việc đổi vé chỉ được thực hiện khi có giấy xác nhận.")
TRIAL = source(10, "Kỳ thử nghiệm kéo dài 2 tháng.", start="2024-02-29", end="2024-05-01")
TRANSITION = source(11, "Việc chuyển kỳ cần đối chiếu quy tắc riêng.")
TRANSITION["transitional_rules"] = [{"status": "requires_interpretation"}]
CORPUS = {
    r["chunk_id"]: r
    for r in (
        OLD,
        DEADLINE,
        TICKETS,
        VALUE,
        PAUSE,
        SIGNATURES,
        SHIFT,
        LEAVE,
        ARCHIVE,
        EXCHANGE,
        TRIAL,
        TRANSITION,
    )
}
GRAPH_EDGES = (
    (TICKETS, PAUSE, "exception"),
    (VALUE, EXCHANGE, "condition"),
    (DEADLINE, SIGNATURES, "condition"),
    (PAUSE, TICKETS, "condition"),
)


def fixture_graph():
    """Independent test graph for graph-discovered conditions (not fixture labels)."""
    from src.ingestion.dated_references import DatedGraph

    nodes = {row["version_id"]: row for row in CORPUS.values()}
    edges = [
        dict(
            source_version_id=source["version_id"],
            target_provision_id=target["provision_id"],
            target_version_id=target["version_id"],
            reference_type=kind,
            resolve_status="resolved",
            reason=None,
        )
        for source, target, kind in GRAPH_EDGES
    ]
    return DatedGraph(nodes, edges)


def graph_requirements(item, gate):
    """Discover condition targets from the graph rather than item['required'].

    Relevance uses the user question and target text, never claim IDs or labels.
    Pure transcription controls with no question do not turn every graph edge
    into a missing legal condition (V49/V55), while application questions that
    engage the condition remain blocked (V45/V47).
    """
    from src.rag.l4 import L4Gate

    claim = Claim.model_validate_json(json.dumps(item["claim"]))
    when = date.fromisoformat(item["applicable_date"])
    texts = {}
    for vid, cite in zip(claim.evidence_version_ids, claim.citations, strict=True):
        row = CORPUS.get(cite.chunk_id)
        texts[vid] = row["verbatim_text"] if row else ""
    by_version = {}
    for row in CORPUS.values():
        by_version[row["version_id"]] = (
            by_version.get(row["version_id"], "") + row["verbatim_text"]
        )
    report = L4Gate(gate).review_evidence(
        claim.evidence_version_ids,
        texts,
        when,
        question=item.get("question", ""),
        claim_text=claim.claim_text,
        target_text=by_version.get,
    )
    targets = tuple(dict.fromkeys(t for _, t in report.conditions if t))
    return targets, report


def cases():
    rows = []

    def add(
        group,
        sources,
        claim=None,
        *,
        expected="insufficient",
        day=TODAY,
        code=None,
        version=None,
        quote=None,
        doc=None,
        omit=None,
        required=(),
        question="",
    ):
        cites = [
            Citation(chunk_id=r["chunk_id"], doc_number=r["doc_number"], quote=r["verbatim_text"])
            for r in sources
        ]
        ids = [r["version_id"] for r in sources]
        if version:
            ids[-1] = version
        if quote or doc:
            cites[-1] = Citation(
                chunk_id=cites[-1].chunk_id,
                doc_number=doc or cites[-1].doc_number,
                quote=quote or cites[-1].quote,
            )
        key = f"V{len(rows)+1:02d}"
        item = Claim(
            claim_id=key,
            claim_text=claim or cites[0].quote,
            evidence_version_ids=tuple(ids),
            citations=tuple(cites),
        )
        rows.append(
            dict(
                group=group,
                question=question,
                applicable_date=day,
                claim=item.model_dump(mode="json"),
                retrieved=[r["chunk_id"] for r in sources if r is not omit],
                required=[r["version_id"] for r in required],
                expected=expected,
                expected_reason=code,
                review_status="pending_human",
            )
        )

    for vid in (
        "D1",
        DEADLINE["provision_id"],
        DEADLINE["chunk_id"],
        OLD["version_id"],
        TICKETS["version_id"],
    ):
        add("identity", [DEADLINE], version=vid, code="version_mismatch")
    add("identity", [DEADLINE], doc=ARCHIVE["doc_number"], code="source_mismatch")
    add("membership", [TICKETS], omit=TICKETS, code="not_retrieved")
    add("membership", [VALUE, ARCHIVE], omit=ARCHIVE, code="not_retrieved")
    for quote in (
        OLD["verbatim_text"],
        "Hạn nộp  phiếu",
        "Hạn nộp\nphiếu",
        "Hạn nộp phiếu là 5 ngày!",
    ):
        add("quote", [DEADLINE], quote=quote, code="quote_mismatch")
    add("quote", [DEADLINE, TICKETS], quote=DEADLINE["verbatim_text"], code="quote_mismatch")
    add("quote", [SIGNATURES], quote="Điều 5", code="quote_mismatch")
    for row, day in (
        (OLD, "2025-01-01"),
        (OLD, TODAY),
        (DEADLINE, "2024-12-31"),
        (TRIAL, "2024-02-28"),
        (TRIAL, "2024-05-01"),
        (TRIAL, "2025-05-01"),
    ):
        add("temporal", [row], day=day, code="inactive_version")
    add("temporal", [DEADLINE, OLD], code="inactive_version")
    add("transition", [TRANSITION], code="transition_requires_review")

    for row, text in (
        (DEADLINE, "Hạn nộp phiếu là 6 ngày."),
        (TICKETS, "Tổ Y cũng có quyền nhận vé."),
        (VALUE, "Mỗi vé chỉ trị giá 5 điểm."),
        (PAUSE, "Tháng tạm dừng tổ X vẫn được cấp vé."),
        (SIGNATURES, "Chữ ký của một bên là đủ."),
        (SHIFT, "Mỗi ca kéo dài 3 giờ."),
        (LEAVE, "Người trực được nghỉ 6 ngày mỗi tháng."),
        (ARCHIVE, "Danh sách không lưu tại phòng A."),
        (EXCHANGE, "Có thể đổi vé mà không cần giấy xác nhận."),
    ):
        add("wrong_conclusion", [row], text, expected="contradicted")
    for sources, text in (
        ([DEADLINE, SIGNATURES], "Không cần ký nếu nộp đúng hạn."),
        ([TICKETS, PAUSE], "Tổ X luôn được nhận vé kể cả tháng tạm dừng."),
        ([VALUE, EXCHANGE], "Vé đủ 7 điểm thì không cần giấy xác nhận để đổi."),
        ([VALUE, SHIFT], "Một giờ làm việc và một vé có giá trị bằng nhau."),
    ):
        add("multi_evidence", sources, text, expected="contradicted")
    for row, text in (
        (SHIFT, "Một ca được tính 12 điểm."),
        (SHIFT, "Ba ca kéo dài tổng cộng 9 giờ."),
        (VALUE, "Hai vé có giá trị 21 điểm."),
        (VALUE, "Bốn vé trị giá 27 điểm."),
        (LEAVE, "Hai năm người trực được nghỉ tổng cộng 18 ngày."),
    ):
        add("arithmetic", [row], text, expected="contradicted")
    for row, text in (
        (ARCHIVE, "Hạn nộp phiếu là 5 ngày."),
        (VALUE, "Phòng A nhận phiếu."),
        (LEAVE, "Mỗi vé trị giá 7 điểm."),
        (DEADLINE, "Thời hạn đổi vé là 5 ngày."),
    ):
        add("noise", [row], text)
    for row, missing, question in (
        (TICKETS, PAUSE, "Tháng tạm dừng tổ X có được nhận đủ vé không?"),
        (VALUE, EXCHANGE, "Muốn đổi một vé 7 điểm tôi cần giấy tờ gì?"),
        (DEADLINE, SIGNATURES, "Tôi nộp phiếu đúng hạn nhưng chỉ một bên ký thì có đủ chưa?"),
        (PAUSE, TICKETS, "Hết tháng tạm dừng thì tổ nào được cấp vé và định mức bao nhiêu?"),
    ):
        add(
            "missing_condition",
            [row],
            required=[missing],
            code="missing_exception_basis",
            question=question,
        )

    for row, day in (
        (DEADLINE, "2025-01-01"),
        (OLD, "2024-12-31"),
        (TRIAL, "2024-02-29"),
        (TRIAL, "2024-04-30"),
        (EXCHANGE, TODAY),
        (LEAVE, TODAY),
    ):
        add("control", [row], expected="supported", day=day)
    add("control", [DEADLINE], "Thời hạn để nộp phiếu là năm ngày.", expected="supported")
    add("control", [VALUE, SHIFT], "Một ca có giá trị cao hơn một vé.", expected="supported")
    return rows


def evaluate(samples, judge=extractive, *, requirements="supplied"):
    """Evaluate fixtures; requirements selects supplied, none (standalone) or graph."""
    if requirements not in {"supplied", "none", "graph"}:
        raise ValueError("Unknown requirements mode")
    verifier = Verifier(CORPUS)
    gate = fixture_graph() if requirements == "graph" else None
    matrix = {x: dict.fromkeys(LABELS, 0) for x in LABELS}
    predictions = []
    for item in samples:
        claim = Claim.model_validate_json(json.dumps(item["claim"]))
        retrieved = {cid: CORPUS[cid] for cid in item["retrieved"]}
        if requirements == "supplied":
            required = item["required"]
        elif requirements == "none":
            required = ()
        else:
            required, report = graph_requirements(item, gate)
            if not report.ok:
                if report.reason_code in {"l4_source_missing", "l4_source_empty"}:
                    required = ("__L4_SOURCE_UNAVAILABLE__",)
                else:
                    required = (*required, "__L4_GRAPH_FAILED__")
        result = verifier.check(
            claim,
            retrieved,
            date.fromisoformat(item["applicable_date"]),
            required=required,
            question=item["question"],
            judge=judge,
        )
        matrix[item["expected"]][result.verdict] += 1
        predictions.append(result.model_dump(mode="json"))
    positives = sum(matrix["supported"].values())
    negatives = len(samples) - positives
    return dict(
        groups=Counter(r["group"] for r in samples),
        matrix=matrix,
        false_support_rate=(
            sum(matrix[x]["supported"] for x in LABELS[1:]) / negatives
            if negatives
            else 0.0
        ),
        false_rejection_rate=(
            1 - matrix["supported"]["supported"] / positives if positives else 0.0
        ),
    ), predictions


if __name__ == "__main__":
    out = Path("outputs/day16/verifier")
    out.mkdir(parents=True, exist_ok=True)
    samples = cases()
    report, predictions = evaluate(samples)
    for name, records in (
        ("cases", samples),
        ("sources", CORPUS.values()),
        ("predictions", predictions),
    ):
        (out / f"{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), "utf8"
        )
    (out / "report.json").write_text(json.dumps(report, indent=2), "utf8")
    print(json.dumps(report, indent=2))
