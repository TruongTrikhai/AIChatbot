from copy import deepcopy
from datetime import date
from hashlib import sha256
from types import SimpleNamespace

import pytest

from src.utils import remediation_round2 as r


def test_selector_cache_binds_entire_prompt_order_and_index():
    req = dict(index=1, candidates=["x", "y"], payload={"question": "Lương?"})
    saved = {1: dict(index=1, request_sha256=r.fingerprint(req), raw="selection")}
    assert r._validate_cache([req], saved) == r.fingerprint([saved[1]])
    for changed in (dict(req, candidates=["y", "x"]), dict(req, payload={"question": "Phép?"})):
        with pytest.raises(ValueError):
            r._validate_cache([changed], saved)
    for cache in (
        {},
        {0: saved[1]},
        {1: dict(saved[1], index=0)},
        {1: dict(saved[1], request_sha256="0" * 64)},
    ):
        with pytest.raises(ValueError):
            r._validate_cache([req], cache)


def test_full_run_ignores_old_mirror_and_rejects_inconsistent_pairs(monkeypatch, tmp_path):
    for name, path in {
        "ROOT": tmp_path,
        "ARMS": tmp_path / "arms",
        "LOCK": tmp_path / "lock.json",
        "OUTPUTS": tmp_path / "outputs.json",
    }.items():
        monkeypatch.setattr(r, name, path)
    records = [dict(ngay_hoi="2026-12-22", cau_hoi="Tính lương?")]
    prepared = {"contexts": []}
    protocol = r.e2e.selection_protocol()
    results = [
        dict(
            index=0,
            input_sha256=r.fingerprint(records[0]),
            truncated=False,
            text="clarify\nCần thêm thông tin",
        )
    ]
    lock = r.e2e.lock_outputs(
        records, results, protocol, run_id=r.arm_run_id("R4", protocol, records)
    )
    lock.update(prepared_sha256=r.fingerprint(prepared), manifest_sha256=r.fingerprint({"n": 1}))
    r.write(tmp_path / "prepare_manifest.json", {"n": 1})
    r.write(r.OUTPUTS, results)
    r.write(r.LOCK, lock)
    r.write(r.ARMS / "R4/outputs.json", ["old"])
    assert r._locked_full(records, prepared)[0] == results
    r.write(r.OUTPUTS, [dict(results[0], text="answer\nChanged")])
    with pytest.raises(ValueError):
        r._locked_full(records, prepared)
    r.write(r.OUTPUTS, results)
    r.write(tmp_path / "prepare_manifest.json", {"n": 2})
    with pytest.raises(ValueError):
        r._locked_full(records, prepared)


def test_source_integrity_independent_of_reason_prefix(monkeypatch):
    day = date(2026, 12, 22)
    doc = SimpleNamespace(
        doc_number="D",
        official_source_url="https://example.org",
        last_verified_at=day,
        is_stale=lambda *args: False,
    )
    manifest = SimpleNamespace(get_effective_documents=lambda _: [doc], stale_after_days=90)
    monkeypatch.setattr(r, "_active", lambda row, when: when == day)
    row = dict(
        doc_number="D",
        verbatim_text="text",
        content_hash=sha256(b"text").hexdigest(),
        source_url=doc.official_source_url,
        last_verified_at=day.isoformat(),
        chunk_id="c",
        version_id="v",
    )
    output = dict(meta=dict(reason_code="calculated_leave", basis_ids=["v"], citation_chunks=["c"]))
    assert r._intact_sources(output, {"c": row}, day, day, manifest)
    bad = deepcopy(output)
    bad["meta"]["reason_code"] = "verified_multi_evidence"
    for field in ("source_url", "version_id", "verbatim_text", "content_hash", "last_verified_at"):
        assert not r._intact_sources(bad, {"c": {**row, field: "tampered"}}, day, day, manifest)
    assert not r._intact_sources(bad, {}, day, day, manifest)


def test_reviews_cannot_be_reused_with_changed_inputs_or_locks():
    sheet = {"locks": {"R4": "original"}, "items": {"a": {"question": "old"}}}
    review = dict(sheet_sha256=r.fingerprint(sheet), reviewer="ai", marks={"a": "A"})
    assert r._validated_reviews(sheet, review) == {"a": "A"}
    for changed in [
        dict(sheet, locks={"R4": "new"}),
        dict(sheet, items={"a": {"question": "new"}}),
    ]:
        with pytest.raises(ValueError):
            r._validated_reviews(changed, review)
    with pytest.raises(ValueError):
        r._validated_reviews(sheet, dict(review, marks={}))


def test_live_selector_sees_the_same_expansion_as_dev():
    from unittest.mock import Mock
    from src.ingestion.dated_references import DatedGraph
    from src.ingestion.manifest import load_legal_manifest
    from src.rag.baseline import Baseline, selection_candidates
    from src.rag.vector_store import Hit, VectorStore
    from src.utils.verifier_cases import source
    from src.rag.expansion import Expansion
    from src.utils.e2e_dev_d26 import _selection_payload
    import json

    doc = next(d for d in load_legal_manifest().documents if d.doc_number == "45/2019/QH14")
    day = date(2026, 12, 21)
    rows = [
        source(i, f"Thử việc theo điều {i}.", doc=doc.doc_number, start="2026-01-01")
        for i in (98, 99)
    ]
    for row in rows:
        row.update(
            source_url=doc.official_source_url,
            last_verified_at=doc.last_verified_at.isoformat(),
            temporal_scope="document",
            start=0,
        )
    store = VectorStore(rows=rows)
    store.search = Mock(return_value=[Hit(rows[0], 1, {}, {})])
    exp = Mock()
    exp.graph = DatedGraph({x["version_id"]: x for x in rows}, [])
    exp.expand.return_value = Expansion((), (rows[1],), "", 0, ())
    exp.count.return_value = 20
    select = Mock(return_value=json.dumps({"chunk_id": "NONE"}))
    bot = Baseline(store, exp, select)
    q = "Tôi hỏi về tiền lương thử việc."
    plan = bot.router.route(q, day)
    candidates, _, _ = selection_candidates(plan, rows[:1], store, exp, bot.router.manifest)
    assert len(candidates) == 2
    bot.run(q, day)
    payload = json.loads(select.call_args.args[0][1]["content"])
    assert payload == _selection_payload(plan, candidates)
    assert list(payload["passages"]) == [row["chunk_id"] for row in rows]


def test_gate_rejects_another_review_for_the_same_output(monkeypatch, tmp_path):
    sheet = {"items": {"x": {}}, "locks": {"R4": "original"}}
    review = dict(sheet_sha256=r.fingerprint(sheet), reviewer="ai", marks={"x": "A"})
    lock = dict(run_id="first", outputs_sha256="same")
    report = dict(arms={"R4": {"lock": lock}}, reviews_sha256=r.fingerprint(review))
    monkeypatch.setattr(r, "ROOT", tmp_path)
    monkeypatch.setattr(r, "PREPARED", tmp_path / "prepared.json")
    monkeypatch.setattr(r, "GRADING", tmp_path)
    monkeypatch.setattr(r, "load_records", lambda: [])
    monkeypatch.setattr(r, "review_sheet", lambda: sheet)
    monkeypatch.setattr(r, "_locked_full", lambda *args: ([], lock))
    r.write(r.PREPARED, {})
    r.write(tmp_path / "ablation_summary.json", report)
    r.write(tmp_path / "ai_marks.json", dict(review, marks={"x": "W"}))
    with pytest.raises(ValueError, match="Stale ablation summary"):
        r.build_gate_report()
