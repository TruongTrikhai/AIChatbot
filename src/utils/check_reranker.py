"""D14 integration probes. Only D12 public probes and their E3 passages enter the GPU job."""

import argparse
import base64
from datetime import date
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess

from configs.settings import D13_RETRIEVAL
from src.rag import dense, reranker
from src.rag.expansion import Expander
from src.rag.vector_store import Hit, VectorStore

WORK = Path("outputs/day14")
DAY = date(2026, 12, 21)


def prepare_cloud(pairs):
    """Produce a standalone private Kaggle script. Push separately after checking the input."""
    payload = base64.b64encode(gzip.compress(json.dumps(pairs).encode(), mtime=0)).decode()
    source = Path(reranker.__file__).read_text("utf8").split("if __name__ ==")[0]
    source += f"""import gzip, base64, os
os.environ["HF_HUB_DISABLE_XET"]="1"
from huggingface_hub import hf_hub_download
folder=Path("/tmp/d14_weights")
for filename in PINS:
    hf_hub_download(MODEL,filename,revision=REVISION,local_dir=folder)
pairs=[tuple(p) for p in json.loads(gzip.decompress(base64.b64decode("{payload}")))]
result=benchmark(folder,pairs)
print("D14_RESULT",json.dumps(result),flush=True)
Path("result.json").write_text(json.dumps(result))
"""
    dest = WORK / "kernel"
    dest.mkdir(exist_ok=True, parents=True)
    (dest / "d14.py").write_text(source, encoding="utf8")


def validate(report, pairs):
    if (
        report["model"] != reranker.MODEL
        or report["revision"] != reranker.REVISION
        or report["input_sha256"] != hashlib.sha256(json.dumps(pairs).encode()).hexdigest()
        or len(report["logits"]) != len(pairs)
        or not all(math.isfinite(v) for v in report["logits"])
        or not 0 < report["peak_mib"] <= report["reserved_mib"] < 16384
    ):
        raise ValueError("Incompatible benchmark")
    return report["logits"]


def sweep(expander, budget):
    """Compare a one-hop expansion against eligible relationships for every version."""
    graph = expander.graph
    added = skipped = peak = pages = partial = followup_peak = 0
    recovered = set()
    for vid, node in graph.nodes.items():
        day = date.fromisoformat(node["valid_from"])
        seed = Hit(expander.parts[vid][0], 0.0, {}, {})
        result = expander.expand([seed], day, budget=budget, max_hops=1)
        allowed = {
            edge["target_version_id"]
            for edge in graph.resolve(vid, day)
            if edge["resolve_status"] == "resolved"
        }
        parent = node["parent_provision_id"]
        active = [v for v in graph.versions.get(parent, ()) if graph.effective(v, day)]
        if len(active) == 1:
            allowed.add(active[0])
        allowed.discard(vid)
        found = {item.target for item in result.additions}
        excluded = {v for v, reason in result.skipped if reason == "over_budget"}
        if (
            found | excluded != allowed
            or found & excluded
            or len(found) != len(result.additions)
            or result.tokens > budget
            or any(not graph.effective(v, day) for v in found)
        ):
            raise ValueError("Inconsistent single-hop expansion")
        restored = {}
        for page in expander.followups(result, budget=budget):
            if page.tokens > budget or page.tokens != expander.count(page.context):
                raise ValueError("Incorrect continuation token accounting")
            restored.setdefault(page.addition.target, []).extend(page.chunks)
            pages += 1
            partial += int(not page.complete)
            followup_peak = max(followup_peak, page.tokens)
        if restored.keys() != excluded or any(
            parts != expander.parts[target] for target, parts in restored.items()
        ):
            raise ValueError("Continuation drift or missing fragment")
        recovered.update(restored)
        added += len(found)
        skipped += len(excluded)
        peak = max(peak, result.tokens)
    return dict(
        versions=len(graph.nodes),
        added=added,
        over_budget=skipped,
        peak=peak,
        recovered_targets=len(recovered),
        followup_pages=pages,
        partial_pages=partial,
        followup_peak=followup_peak,
    )


def run(python=None, prepare=False, cloud=None, full=False):
    with VectorStore(config=D13_RETRIEVAL) as store:
        _, _, probes = dense.load(list(store.chunks.values()), dense.WORK / "local")
        store.encoder = probes.__getitem__
        hits = {q: store.search(q, DAY) for q in probes}
        pairs = [(q, h.chunk["embedding_text"]) for q, group in hits.items() for h in group]
        if len(probes) != 3 or any(len(group) != 25 for group in hits.values()):
            raise ValueError("Expected three lists of 25 E3 hits")
        if prepare:
            prepare_cloud(pairs)
        local = WORK / "local.json"
        if python:
            proc = subprocess.run(
                [str(python), "-m", "src.rag.reranker"],
                input=json.dumps(pairs).encode(),
                stdout=subprocess.PIPE,
                check=True,
                timeout=300,
            )
            validate(json.loads(proc.stdout), pairs)
            local.write_bytes(proc.stdout)
        reports = [json.loads(p.read_bytes()) for p in ([local, cloud] if cloud else [local])]
        logits = [validate(report, pairs) for report in reports]
        expander = Expander.local(store)
        stats = []
        for i, query in enumerate(hits):
            start = i * 25
            orders = []
            for scores in logits:

                def scorer(batch):
                    if batch != pairs[start : start + 25]:
                        raise ValueError("E3 candidate drift")
                    return scores[start : start + 25]

                store.reranker = scorer
                ranked = store.search(query, DAY, "E4")
                orders.append([h.chunk["chunk_id"] for h in ranked])
            stats.append(
                {
                    "same_top5": orders[0] == orders[-1],
                    "overlap": len(set(orders[0]) & set(orders[-1])),
                }
            )
            for parents, refs, label in (
                (False, False, "off"),
                (True, False, "parents"),
                (False, True, "references"),
                (True, True, "both"),
            ):
                extra = expander.expand(ranked, DAY, parents=parents, references=refs)
                if extra.tokens > store.config.expansion_token_budget or len(
                    {a.target for a in extra.additions}
                ) != len(extra.additions):
                    raise ValueError("Invalid expansion")
                stats[-1][label] = [len(extra.additions), extra.tokens]
        return dict(
            sweep=sweep(expander, store.config.expansion_token_budget) if full else None,
            pairs=len(pairs),
            gpu=[r["gpu"] for r in reports],
            probes=stats,
            max_delta=max(abs(a - b) for a, b in zip(logits[0], logits[-1], strict=True)),
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--python", type=Path)
    cli.add_argument("--prepare", action="store_true")
    cli.add_argument("--full", action="store_true")
    cli.add_argument("--cloud", type=Path)
    print(json.dumps(run(**vars(cli.parse_args()))))
