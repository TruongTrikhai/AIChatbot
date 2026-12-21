"""Independent D15 probes. Measure literal preservation without reading the evaluation suite."""

from collections import Counter
from datetime import date, datetime, timezone
import argparse
import json
from pathlib import Path
import subprocess

from src.rag.query_router import QueryRouter
from src.rag.query_rewriter import preservation, rewrite
from src.rag.vector_store import VectorStore

DAY = date(2026, 12, 21)
SAMPLES = (
    ("answer", "Nếu tăng ca vào ngày lễ 02/09/2026 thì tỷ lệ tối thiểu là bao nhiêu?"),
    ("answer", "Ngày 2026-11-04, công ty nợ lương 8.750.000 đồng dù tôi đã nghỉ."),
    ("answer", "Tôi chưa nhận 5 triệu đồng. Khi nghỉ ngang tôi có mất số tiền lương đó không?"),
    ("answer", "Có được đuổi việc người lao động nếu họ đang nghỉ phép năm?"),
    ("answer", "Từ ngày 12 tháng 10 năm 2025, đóng BHXH trên mức 9,5 triệu đồng có được không?"),
    ("answer", "Nếu tôi nghỉ ngang, tôi có được chốt sổ BHXH và phải khai thuế thế nào?"),
    ("answer", "Tăng ca ngày thường, trừ khi có sự cố, có cần đồng ý không?"),
    ("answer", "HĐLĐ ghi 7 500 000 VNĐ ngày 16-12-2026. Nếu chưa ký thì sao?"),
    ("answer", "Thời gian thử việc đối với chức danh cần trình độ cao đẳng là mấy ngày?"),
    ("answer", "Tôi bị nợ lương 350.000đ ngày 07/08/2026 và 350.000đ ngày 07/08/2026."),
    ("calculate", "Tính tiền tăng ca 2,5 giờ ban ngày ngày thường, lương 62.000 đồng/giờ."),
    (
        "calculate",
        "Tính tiền OT 4 giờ ban ngày ngày nghỉ hằng tuần 06/12/2026, lương 56.000 đ/giờ.",
    ),
    ("clarify", "Tính tiền OT 3 giờ, lương 48.000 đồng/giờ."),
    ("clarify", "Trước đây tôi được 6 triệu đồng. Hỏi mức lương tối thiểu lúc đó?"),
    ("clarify", "Tôi nghỉ ngang cần báo trước mấy hôm?"),
    ("clarify", "Tính số ngày phép năm của tôi nếu tôi chưa đủ một năm."),
    ("abstain", "BHXH ngày 30/06/2025 có chi cho tôi 2 triệu đồng không?"),
    ("abstain", "BHTN 2013-07-01 khi bị đuổi việc áp dụng thế nào?"),
    ("escalate", "HĐLĐ có chữ ký bị nghi giả mạo, tòa sẽ chọn bản nào?"),
    ("escalate", "Vụ đuổi việc có chứng cứ mâu thuẫn, ai thắng kiện?"),
    ("out_of_scope", "Tôi chỉ hỏi về thuế trên lương 14 triệu đồng."),
    ("out_of_scope", "Tôi cần đổi hộ chiếu khi hết hạn."),
)


def audit():
    router = QueryRouter()
    decisions = []
    for expected, text in SAMPLES:
        result = router.route(text, DAY)
        if result.action != expected:
            raise ValueError((text, expected, result.action, result.reason))
        decisions.append(result)
    pairs = [d.query for d in decisions]
    if not all(p.rewritten_query.startswith(p.original_query) for p in pairs):
        raise ValueError("Original changed")
    report = preservation(pairs)
    changed = preservation(p for p in pairs if p.terms)
    if any(m["rate"] != 0 for m in changed["metrics"].values()):
        raise ValueError("Missing or changed protected facts")
    return dict(
        actions=dict(Counter(d.action for d in decisions)),
        all_queries=report,
        rewritten_only=changed,
    )


def lexical():
    with VectorStore() as store:
        router = QueryRouter()
        queried = 0
        for action, text in SAMPLES:
            if action not in {"answer", "calculate"} or not rewrite(text).terms:
                continue
            decision = router.route(text, DAY)
            hits = decision.retrieve(store, "E1", limit=10)
            if not hits or len({h.chunk["chunk_id"] for h in hits}) != len(hits):
                raise ValueError("Unexpected ranking")
            if not any("rewritten.bm25" in h.ranks for h in hits):
                raise ValueError("Missing rewritten query")
            queried += 1
        return queried


def gpu(python):
    """Use the isolated CUDA environment once per model for all paired probes."""

    def worker(name, payload):
        response = subprocess.run(
            [str(python), "-m", "src.rag." + name],
            input=json.dumps(payload).encode(),
            stdout=subprocess.PIPE,
            check=True,
            timeout=300,
        )
        return json.loads(response.stdout)

    router = QueryRouter()
    plans = [
        router.route(text, DAY)
        for action, text in SAMPLES
        if action in {"answer", "calculate"} and rewrite(text).terms
    ]
    queries = [s for d in plans for s in (d.query.original_query, d.query.rewritten_query)]
    start = datetime.now(timezone.utc)
    encoded = worker("encode_queries", queries)
    encoded.update(start=start.isoformat(), end=datetime.now(timezone.utc).isoformat())
    vectors = dict(zip(queries, encoded.pop("vectors"), strict=True))
    with VectorStore(encoder=vectors.__getitem__) as store:
        batches = []
        for d in plans:
            candidates = d.retrieve(store)
            sources = {key for hit in candidates for key in hit.ranks}
            if len(candidates) != 25 or len(sources) != 4:
                raise ValueError("Expected four E3 rankings and 25 candidates")
            batches.append(
                [(d.query.original_query, h.chunk["embedding_text"]) for h in candidates]
            )
        scores = worker("reranker", [pair for batch in batches for pair in batch])
        logits = scores.pop("logits")
        if len(logits) != 25 * len(plans):
            raise ValueError("Unexpected score count")
        for i, plan in enumerate(plans):

            def scorer(pairs):
                if pairs != batches[i]:
                    raise ValueError("E3 drift")
                return logits[i * 25 : (i + 1) * 25]

            store.reranker = scorer
            if len({h.chunk["chunk_id"] for h in plan.retrieve(store, "E4")}) != 5:
                raise ValueError("Missing E4 hits")
    return dict(queries=len(queries), pairs=len(logits), encoder=encoded, reranker=scores)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--python", type=Path)
    args = cli.parse_args()
    report = dict(**audit(), bm25=lexical())
    if args.python:
        report["gpu"] = gpu(args.python)
    print(json.dumps(report, indent=2))
