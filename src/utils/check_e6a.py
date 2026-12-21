"""Exercise the dated E6a path against the pinned local indexes with public probes."""

from collections import Counter
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import subprocess

from src.rag.expansion import Expander
from src.rag.query_router import QueryRouter
from src.rag.vector_store import VectorStore
from src.utils.compute_logger import check_planned_run

DAY = date(2026, 12, 21)
PROBES = (
    ("Quỹ BHTN ngày 31/12/2025", "2025-12-31"),
    ("Quỹ BHTN ngày 01/01/2026", "2026-01-01"),
    ("Lương tối thiểu vùng II ngày 31/12/2026", "2026-12-31"),
    ("Lương tối thiểu vùng II ngày 01/01/2027", "2027-01-01"),
    ("Nghỉ phép từ ngày 02/02/2026 đến hết ngày 10/02/2026", "2026-02-02"),
    ("Ngày 10/02/2025 hỏi BHTN và BHXH", "2025-02-10"),
)


def encode(queries):
    check_planned_run("local_gpu", 0)
    start = datetime.now(timezone.utc)
    env = {**os.environ, "HF_HUB_OFFLINE": "1"}
    env.pop("PYTHONPATH", None)
    worker = subprocess.run(
        ["outputs/day12/cuda/Scripts/python.exe", "-m", "src.rag.encode_queries"],
        input=json.dumps(queries).encode(),
        stdout=subprocess.PIPE,
        env=env,
        check=True,
        timeout=240,
    )
    end = datetime.now(timezone.utc)
    metrics = json.loads(worker.stdout)
    vectors = dict(zip(queries, metrics.pop("vectors"), strict=True))
    metrics.update(start=start.isoformat(), end=end.isoformat(), queries=len(queries))
    return vectors, metrics


def run():
    router = QueryRouter()
    counts = Counter()
    with VectorStore() as store:
        expander = Expander.local(store)
        plans = []
        for text, expected in PROBES:
            plan = router.route(text, DAY, change_dates=store.change_dates)
            if not plan.needs_evidence or plan.applicable_date != date.fromisoformat(expected):
                raise ValueError(f"Unexpected plan for {text}")
            plans.append(plan)
        if plans[-1].topics != ("unemployment_insurance",) or not plans[-1].excluded_topics:
            raise ValueError("Partial coverage lost")
        queries = sorted(
            {q for plan in plans for q in (plan.query.original_query, plan.query.rewritten_query)}
        )
        vectors, metrics = encode(queries)
        store.encoder = vectors.__getitem__
        graph = expander.graph
        for plan in plans:
            start = plan.applicable_date
            end = plan.timing.event_end or start
            for mode in ("E1", "E2", "E3"):
                hits = plan.retrieve(store, mode, limit=10)
                if len({h.chunk["chunk_id"] for h in hits}) != 10:
                    raise ValueError("Expected ten unique hits")
                for hit in hits:
                    vid = hit.chunk["version_id"]
                    if not (graph.effective(vid, start) and graph.effective(vid, end)):
                        raise ValueError("Inactive candidate")
                    if plan.excluded_topics and set(plan.topics).isdisjoint(
                        hit.chunk["topic_tags"]
                    ):
                        raise ValueError("Excluded candidate")
                counts[mode] += len(hits)
                extra = expander.expand(hits, start, max_hops=1, **plan.filters)
                for item in extra.additions:
                    if plan.excluded_topics and set(plan.topics).isdisjoint(
                        expander.parts[item.target][0]["topic_tags"]
                    ):
                        raise ValueError("Excluded expansion")
                    if item.when != start or not graph.effective(item.target, end):
                        raise ValueError("Inactive expansion")
                restored = {}
                for page in expander.followups(extra):
                    if not graph.effective(page.addition.target, end):
                        raise ValueError("Inactive review page")
                    restored.setdefault(page.addition.target, []).extend(page.chunks)
                if {
                    item.target: expander.parts[item.target] for item in extra.deferred
                } != restored:
                    raise ValueError("Incomplete continuation")
                counts["recovered"] += len(restored)
                counts["expanded"] += len(extra.additions)
                counts["deferred"] += len(extra.deferred)
                counts["reading_links"] += len(extra.reading_links)
                counts["unresolved"] += len(extra.skipped) - len(extra.deferred)
        # Sweep every source at each distinct version boundary, independently of retrieval ranks.
        for when in sorted(store.change_dates):
            for vid in graph.outgoing:
                if not graph.effective(vid, when):
                    continue
                for edge in graph.resolve(vid, when):
                    target = edge["target_version_id"]
                    if link := edge.get("reading_link"):
                        if (
                            target is not None
                            or link.when != when
                            or link.target != edge["target_provision_id"]
                        ):
                            raise ValueError("Reading link escaped into evidence")
                        if link.status == "dated" and not (
                            link.url
                            and link.start <= when
                            and (link.stop is None or when < link.stop)
                        ):
                            raise ValueError("Invalid reading window")
                        counts["review_" + link.status] += 1
                        counts["review_edges"] += 1
                        counts["blocked_edges"] += 1
                    elif edge["resolve_status"] == "withheld":
                        if target is not None or edge["reason"] not in {
                            "delayed_or_mixed_effect",
                            "pending_ocr_amendment",
                        }:
                            raise ValueError("Unsafe withholding decision")
                        counts["blocked_edges"] += 1
                        counts[edge["reason"]] += 1
                    elif edge["resolve_status"] != "resolved":
                        if target is not None:
                            raise ValueError("Unresolved reference has a target")
                        counts["blocked_edges"] += 1
                        counts["blocked_" + (edge["reason"] or edge["resolve_status"])] += 1
                        counts["unclassified_edges"] += 1
                    else:
                        if (
                            not graph.effective(target, when)
                            or graph.nodes[target]["provision_id"] != edge["target_provision_id"]
                        ):
                            raise ValueError("Invalid dated target")
                        counts["resolved_edges"] += 1
        if counts["unclassified_edges"]:
            raise ValueError("Unclassified reference, inspect graph review")
        return dict(
            gpu=metrics,
            counts=dict(counts),
            dates=len(store.change_dates),
            probes=len(plans),
            versions=len(graph.nodes),
            chunks=len(store.chunks),
        )


if __name__ == "__main__":
    result = run()
    path = Path("outputs/day20/temporal.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2), "utf8")
    print(path.read_text("utf8"))
