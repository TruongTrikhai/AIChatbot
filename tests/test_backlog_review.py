from datetime import date

import pytest

from src.ingestion.reference_graph import ReferenceGraph
from src.ingestion.reference_sources import materialize, normalize
from src.ingestion.review_references import fingerprint, review, table, unique, verify_anchor
from src.utils.check_ai_review import validate


def node(pid):
    return {"provision_id": pid, "valid_from": "2021-01-01", "valid_to": None}


def sample():
    edge = dict(
        source_version_id="A_D1_v1",
        normalized_start=12,
        resolve_status="ambiguous",
        target_provision_id=None,
        reason="ambiguous_amendment",
        mention="Điều 2",
    )
    graph = ReferenceGraph({"A_D1_v1": node("A_D1"), "A_D2_v1": node("A_D2")}, [edge])
    decisions = [
        dict(
            source_version_id="A_D1_v1",
            normalized_start="12",
            issue_sha256=fingerprint(edge),
            decision="inside_amendment",
            targets="A_D2 B_D3",
        )
    ]
    anchors = [
        dict(target="A_D2", source="A_D2_v1", kind="core", offset=""),
        dict(target="B_D3", source="B", kind="supplement", offset="0"),
    ]
    return graph, decisions, anchors


def test_edition_lookup_keeps_external_versions_out_of_retrieval(tmp_path):
    graph, decisions, anchors = sample()
    revised, records = review(graph, decisions, anchors)
    assert records[0]["targets"] == ["A_D2", "B_D3"]
    path = tmp_path / "graph.json"
    revised.save(path)
    actual = ReferenceGraph.load(path).resolve("A_D1_v1", date(2026, 12, 20))
    assert [e["target_version_id"] for e in actual] == ["A_D2_v1", None]
    assert actual[1]["resolve_status"] == "located"
    assert actual[1]["reason"] == "external_version_unverified"
    assert graph.outgoing["A_D1_v1"][0]["target_provision_id"] is None


def test_review_rejects_stale_or_silently_dropped_edges():
    graph, decisions, anchors = sample()
    with pytest.raises(ValueError):
        review(graph, decisions * 2, anchors)
    with pytest.raises(ValueError):
        review(graph, [dict(decisions[0], targets="")], anchors)
    graph.outgoing["A_D1_v1"][0]["mention"] = "Điều 3"
    with pytest.raises(ValueError):
        review(graph, decisions, anchors)


def test_heading_only_suppressed_as_explicit_decision():
    graph, decisions, _ = sample()
    decisions[0].update(targets="", decision="quoted_heading")
    updated, records = review(graph, decisions, [])
    assert not updated.outgoing
    assert len(records) == 1


def test_anchor_marker_and_legacy_point():
    row = dict(target="B_D2_K1_ddd", source="B", offset="0", kind="supplement")
    verify_anchor(row, {}, {"B": "đ) văn bản"})
    with pytest.raises(ValueError):
        verify_anchor(row, {}, {"B": "d) văn bản"})


def test_inventory_coverage():
    decisions = unique(table("decisions"), "issue_sha256")
    anchors = unique(table("anchors"), "target")
    docs = {r["document"] for r in table("sources")}
    assert len(decisions) == 190
    assert len(docs) == 36
    assert {p for d in decisions.values() for p in d["targets"].split()} == set(anchors)
    assert all(a["source"] in docs for a in anchors.values() if a["kind"] == "supplement")
    assert sum(not d["targets"] for d in decisions.values()) == 4


def test_source_guard(tmp_path):
    assert normalize("\r\n Điều   2.\n\n") == "Điều 2.\n"
    with pytest.raises(ValueError):
        materialize({"source": "https://example.org/document.pdf"}, tmp_path, False)


def test_ai_log_cannot_imply_human_approval():
    graph, _, _ = sample()
    original = dict(
        sample_id="1",
        applicable_date="2026-12-20",
        required_evidence_sets=[["A_D1_v1"]],
        reference_answer="answer",
    )
    check = dict(status="OK", reason="matches")
    log = dict(
        initial={"one": check, "two": check},
        rechecks=[dict(check, model="one")],
        original_sha256=fingerprint(original),
    )
    row = dict(
        original,
        review_log=log,
        review_status="ai_reviewed",
        reviewer="AI",
        human_approved=False,
        supporting_version_ids=["A_D2_v1"],
        disagreement_notes="added detail",
    )
    assert validate([original], [row], graph)["combined"] == 2
    for change in (
        dict(human_approved=True),
        dict(supporting_version_ids=["A_D3_v1"]),
        dict(review_log=dict(log, rechecks=[])),
        dict(review_log=dict(log, initial={"one": check})),
    ):
        with pytest.raises(ValueError):
            validate([original], [dict(row, **change)], graph)


def test_reviewed_ocr_remains_separate():
    from src.utils.check_ocr_review import check_payload

    article = dict(
        retrieval_eligible=False,
        human_approved=False,
        review_status="ai_image_checked",
        mode="future_article",
        kind="article",
        number="2",
        payload="Điều 2. Điều khoản thi hành\n1. Luật này có hiệu lực thi hành từ ngày 01 tháng 3 năm 2027.",
    )
    check_payload(article)
    for change in (
        dict(retrieval_eligible=True),
        dict(payload=article["payload"].replace("2027", "2026")),
    ):
        with pytest.raises(ValueError):
            check_payload(dict(article, **change))
    forms = [dict(id="01/PLI", columns=["A"] * 27), dict(id="02/PLI", columns=["B"] * 14)]
    appendix = dict(article, kind="appendix", mode="forms", payload=forms)
    check_payload(appendix)
    forms[0]["columns"].pop()
    with pytest.raises(ValueError):
        check_payload(appendix)


def test_reference_text_hashes_are_required(tmp_path, monkeypatch):
    import src.ingestion.reference_sources as sources

    row = dict(
        source="https://g7.cdnchinhphu.vn/api/download/stream?file_name=test.pdf",
        file_sha256=sources.digest(b"pdf"),
    )
    path = tmp_path / (sources.digest(row["source"].encode()) + ".pdf")
    path.write_bytes(b"pdf")
    monkeypatch.setattr(sources, "extract", lambda file: file.suffix)
    assert sources.materialize(row, tmp_path, False) == ".pdf"
    path.write_bytes(b"other")
    with pytest.raises(ValueError):
        sources.materialize(row, tmp_path, False)
