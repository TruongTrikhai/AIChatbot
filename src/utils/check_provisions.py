"""Exercise the local provision corrections, transition register and source previews."""

from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
import json

from src.ingestion.amendments import (
    CHANGE,
    CONSOLIDATED,
    REPLACEMENTS,
    STARTS,
    STOPS,
    OCR_CHANGE,
    VBHN,
    held,
)
from src.ingestion.corpus import checked, CORPUS, GRAPH_HASH
from src.ingestion.dated_references import DatedGraph, portals, REVIEWED_THROUGH
from src.ingestion.reference_reader import Reader
from src.rag.baseline import Baseline
from src.rag.expansion import Expander
from src.rag.query_router import Facts
from src.rag.transitions import Case, registry
from src.rag.vector_store import VectorStore

DAY = timedelta(days=1)


def check_transitions(store, expander, counts):
    pipeline = Baseline(store, expander, None)
    entries = registry()
    flagged = {
        v for v, parts in expander.parts.items() if any(p["transitional_rules"] for p in parts)
    }
    if flagged != entries.keys():
        raise ValueError("Incomplete transition registry")
    for vid, rec in entries.items():
        raw = "".join(r["verbatim_text"] for r in expander.parts[vid])
        if sha256(raw.encode()).hexdigest() != rec["sha256"]:
            raise ValueError("Changed transition text")
        counts["registered"] += 1
        if rec["topic"] != "heading":
            (row,) = expander.parts[vid]
            if not pipeline.verifier.transition_quote(
                row, date.fromisoformat(rec["valid_from"]), 1
            ):
                raise ValueError(f"Invalid transition identity {vid}")
            counts["transition_passages"] += 1

    for text in (
        "Trích nguyên văn khoản 14 Điều 141 Luật Bảo hiểm xã hội 2024",
        "Trích quy định chuyển tiếp khoản 4 Điều 55 Luật Việc làm 2025",
    ):
        if pipeline.run(text, REVIEWED_THROUGH).reason_code != "verified_transition_text":
            raise ValueError("Exact transition lookup failed")
    for topic, case, expected in (
        ("trợ cấp thất nghiệp", Case("unemployment_claim", date(2025, 12, 18), True), 2),
        ("BHTN đào tạo cho người lao động", Case("worker_training", date(2025, 11, 9), True), 2),
        ("đào tạo BHTN cho doanh nghiệp", Case("employer_training", date(2025, 11, 9), True), 2),
        (
            "xử phạt vi phạm tiền lương",
            Case("violation", date(2026, 8, 12), True, reviewed_on=date(2026, 9, 12)),
            1,
        ),
        (
            "xử phạt vi phạm tiền lương",
            Case(
                "violation",
                date(2026, 8, 12),
                ended_on=date(2026, 9, 9),
                reviewed_on=date(2026, 9, 12),
            ),
            1,
        ),
        (
            "khiếu nại phạt tiền lương",
            Case("complaint", date(2026, 8, 12), reviewed_on=date(2026, 9, 12)),
            1,
        ),
        ("ủy quyền nhận lương hưu", Case("legacy_authorization", date(2025, 4, 1)), 1),
        ("nghỉ thai sản", Case("ongoing_leave", date(2025, 5, 1), True), 1),
        ("bảo hiểm xã hội tự nguyện", Case("voluntary_benefit", date(2024, 1, 1), True), 1),
        ("lương hưu tự nguyện", Case("voluntary_pension", date(2024, 1, 1), True), 1),
    ):
        facts = Facts(transition=case)
        result = pipeline.run(
            "Trích quy định chuyển tiếp về " + topic, REVIEWED_THROUGH, facts=facts
        )
        if not result.answer or len(result.claims) != expected:
            raise ValueError(f"Missing rule for {case.kind} {result.reason_code}")
        for claim in result.claims:
            (cite,) = claim.citations
            if claim.claim_text != store.chunks[cite.chunk_id]["verbatim_text"].strip():
                raise ValueError("Altered transition quote")
        result = pipeline.run("Tôi hỏi về chuyển tiếp " + topic, REVIEWED_THROUGH, facts=facts)
        if result.answer or len(result.transition_citations) != expected:
            raise ValueError("Applied a transition without all conditions")
        counts["case_pairs"] += 1


def run():
    graph_path = CORPUS.parent / "backlog/reference_graph.json"
    checked(graph_path, GRAPH_HASH)
    graph = DatedGraph.load(graph_path)
    counts = Counter()
    with VectorStore() as store:
        graph.urls = portals(store.chunks.values())
        expander = Expander(graph, store.chunks.values(), len)
        reader = Reader(expander.parts)
        check_transitions(store, expander, counts)
        for vid, when in (STARTS | STOPS).items():
            if graph.effective(vid, when - DAY) != (vid in STOPS) or graph.effective(vid, when) != (
                vid in STARTS
            ):
                raise ValueError(f"Invalid boundary {vid}")
            counts["corrected_intervals"] += 1
        for old, new in REPLACEMENTS.items():
            (row,) = expander.parts[old]
            path = " ".join(
                reversed(
                    [
                        part
                        for part in row["hierarchy_path"]
                        if part.startswith(("Điều ", "Khoản ", "Điểm "))
                    ]
                )
            )
            for d, wanted in [(CHANGE - DAY, old), (CHANGE, new)]:
                hit = store.lookup(path + " " + row["doc_number"], d)
                if [r["version_id"] for r in hit.chunks] != [wanted]:
                    raise ValueError(f"Incorrect exact version for {old} {path} {d}")
                counts["amendment_lookups"] += 1
        for pid, (_, offset, _) in CONSOLIDATED.items():
            reader._excerpt(VBHN, pid, offset, ())
            counts["consolidated_anchors"] += 1
        for vid in graph.nodes:
            if held(vid) and graph.effective(vid, OCR_CHANGE - DAY):
                if graph.effective(vid, OCR_CHANGE):
                    raise ValueError("Future hold bypassed")
                counts["future_holds"] += 1
        for src in graph.outgoing:
            if not graph.effective(src, REVIEWED_THROUGH):
                continue
            for edge in graph.resolve(src, REVIEWED_THROUGH):
                link = edge.get("reading_link")
                if not link or link.status != "dated":
                    continue
                previews = reader.previews(link)
                if not previews or any(not p.text.strip() for p in previews):
                    raise ValueError("Incomplete preview")
                counts["external_links" if edge.get("locator") else "consolidated_links"] += 1
                counts["preview_fragments"] += len(previews)
    return counts


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
