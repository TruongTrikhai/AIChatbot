"""Replay locked Dev queries through Baseline with only search and model calls cached."""

import json
from collections import Counter
from datetime import date
from unittest.mock import patch

from src.rag.baseline import Baseline
from src.rag.expansion import Expander
from src.rag.vector_store import Hit, VectorStore
from src.utils import remediation_round2 as run


def check():
    run._ensure_vendor()
    records = run.load_records()
    prepared = run.read(run.PREPARED)
    outputs, lock = run._locked_full(records, prepared)
    compared = Counter()
    with VectorStore() as store:
        cache = run._cached_selection(records, prepared, store)
        live = Baseline(store, Expander.local(store), None)
        for index, (entry, record, output) in enumerate(
            zip(prepared["contexts"], records, outputs, strict=True)
        ):
            seeds = entry["trace"].get("seed_ids", [])
            hits = [Hit(store.chunks[key], 1.0, {}, {}) for key in seeds]

            def select(messages, schema):
                payload = json.loads(messages[-1]["content"])
                candidates = list(payload["passages"])
                request = dict(index=index, candidates=candidates, payload=payload)
                if (
                    index not in cache
                    or cache[index]["request_sha256"] != run.fingerprint(request)
                    or messages != run.e2e.selector_messages(payload)
                    or schema != run.e2e.selector_schema(candidates)
                ):
                    raise ValueError(f"Live selector input differs at {index}")
                compared["selector_inputs"] += 1
                return cache[index]["raw"]

            live.generate = select
            with patch.object(store, "search", return_value=hits):
                response = live.run(record["cau_hoi"], date.fromisoformat(record["ngay_hoi"]))
            if response.reason_code != output["meta"]["reason_code"]:
                raise ValueError(f"Live reason differs at {index}: {response.reason_code}")
            if run.e2e._output_text(response.action, response.user_reply) != output["text"]:
                raise ValueError(f"Live action or body differs at {index}: {response.reason_code}")
            compared["responses"] += 1

    if compared["selector_inputs"] != len(cache):
        raise ValueError("Not all selector requests were replayed")
    return dict(run_id=lock["run_id"], **compared)


if __name__ == "__main__":
    print(json.dumps(check()))
