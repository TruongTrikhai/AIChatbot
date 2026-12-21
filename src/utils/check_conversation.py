"""Run synthetic D22 dialogues against the pinned local indexes. No evaluation data."""

from collections import Counter
from datetime import date
import json
from pathlib import Path

from src.rag.conversation import Conversations
from src.rag.expansion import Expander
from src.rag.vector_store import VectorStore
from src.utils.check_e6a import encode
from src.utils.check_queries import DAY, SAMPLES

# One row per independent session. Verify both the active time and the removal of old values.
PROBES = (
    (
        ("Mức lương tối thiểu bao nhiêu ngày 31/12/2026?", "Vùng II"),
        "2026-12-31",
        "vùng 2",
        "vùng 4",
    ),
    (
        ("Lương tối thiểu vùng IV ngày 31/12/2026", "Sửa thành 01/01/2027"),
        "2027-01-01",
        "vùng 4",
        "31/12/2026",
    ),
    (("BHXH ngày 30/06/2025", "Nhầm, là 01/07/2025"), "2025-07-01", "2025-07-01", "30/06/2025"),
    (("Quỹ BHTN ngày 31/12/2025", "Đổi sang 01/01/2026"), "2026-01-01", "2026-01-01", "31/12/2025"),
    (("Nghỉ phép từ 02/02/2026 đến", "10/02/2026"), "2026-02-02", "2026-02-10", "2026-12-21"),
    (
        (
            "Tôi nghỉ ngang cần báo trước bao lâu? Lương 8 triệu",
            "HĐLĐ không xác định thời hạn",
            "Sửa lương 12 triệu",
        ),
        "2026-12-21",
        "12000000",
        "8 triệu",
    ),
)


def run():
    counts = Counter()
    with VectorStore() as store:
        sessions = Conversations(change_dates=store.change_dates)
        actions = Counter()
        for expected, text in SAMPLES:
            turn = sessions.turn("probe", sessions.open("probe"), text, DAY)
            if turn.decision.action != expected:
                raise ValueError("Single-turn regression")
            actions[expected] += 1
        plans = []
        for dialogue, when, required, removed in PROBES:
            key = sessions.open("probe")
            for message in dialogue:
                plan = sessions.turn("probe", key, message, DAY).decision
            if plan.action != "answer" or plan.applicable_date != date.fromisoformat(when):
                raise ValueError((dialogue, plan.reason))
            if required not in plan.query.rewritten_query or removed in plan.query.rewritten_query:
                raise ValueError("Incorrect rewrite")
            plans.append(plan)
        queries = sorted(
            {q for p in plans for q in (p.query.original_query, p.query.rewritten_query)}
        )
        graph = Expander.local(store).graph
        vectors, metrics = encode(queries)
        store.encoder = vectors.__getitem__
        for plan in plans:
            start = plan.applicable_date
            end = plan.timing.event_end or start
            for mode in ("E1", "E2", "E3"):
                hits = plan.retrieve(store, mode, limit=10)
                if len({h.chunk["chunk_id"] for h in hits}) != 10:
                    raise ValueError("Expected ten distinct candidates")
                for hit in hits:
                    vid = hit.chunk["version_id"]
                    if not (graph.effective(vid, start) and graph.effective(vid, end)):
                        raise ValueError("Inactive candidate")
                counts[mode] += len(hits)
        return dict(actions=dict(actions), dialogues=len(plans), hits=dict(counts), gpu=metrics)


if __name__ == "__main__":
    result = run()
    path = Path("outputs/day22/conversation.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2), "utf8")
    print(path.read_text("utf8"))
