"""Synthetic references only. No corpus, model or network required."""

from datetime import date
import json
import unicodedata

import pytest

from src.ingestion import reference_graph as rg
from src.ingestion.chunker import Version, chunk_block

DOCS = {d.doc_slug: d for d in rg.load_legal_manifest().get_required_documents()}
OLD = date(2025, 12, 31)
NOW = date(2026, 1, 1)


def rows(text, article="1", slug="blld_2019", *, version=None, limit=1200, transition=False):
    doc = DOCS[slug]
    b = dict(
        doc_slug=slug,
        kind="clause",
        verbatim_text=text,
        start=0,
        end=len(text),
        content_hash=rg.sha256(text.encode()),
        hierarchy_path=["Điều " + article, "Khoản 1"],
        ocr=False,
        needs_review=False,
        transition=transition,
    )
    return list(
        chunk_block(
            doc,
            b,
            [dict(file="fixture", page=1, start=0, end=len(text))],
            version or Version(1, doc.valid_from, doc.valid_to),
            limit=limit,
        )
    )


def citations(text, slug="blld_2019", article="1"):
    row = rows(text, article, slug)[0]
    return list(rg.extract(row, text, DOCS[slug]))


@pytest.mark.parametrize(
    "text,expected",
    [
        ("điểm d và điểm đ khoản 2 Điều 35", ["D35_K2_dd", "D35_K2_ddd"]),
        (
            "các điểm a, b khoản 5; khoản 6; điểm đ khoản 9 Điều 42",
            ["D42_K5_da", "D42_K5_db", "D42_K6", "D42_K9_ddd"],
        ),
        (
            "Theo điểm a, đ khoản 1, khoản 3 Điều 5 và Điều 7, 8.",
            ["D5_K1_da", "D5_K1_ddd", "D5_K3", "D7", "D8"],
        ),
        ("Khoản 1 và khoản 2 Điều này", ["D1_K1", "D1_K2"]),
        ("điểm đ khoản này", ["D1_K1_ddd"]),
        ("Điều 35a của Bộ luật này", ["D35a"]),
        ("phần này; điểm số; Điều ước quốc tế; điều kiện; 10.000 đồng", []),
    ],
)
def test_hierarchy_and_lists(text, expected):
    edges = citations(unicodedata.normalize("NFD", text))
    assert [e["target_provision_id"] for e in edges] == ["45-2019-QH14_" + k for k in expected]
    for e in edges:
        assert text[e["normalized_start"] :].startswith(e["mention"])


def test_scoped_implementing_references():
    assert (
        citations("Khoản 1 Điều 36", "nd_159_2025")[0]["target_provision_id"]
        == "41-2024-QH15_D36_K1"
    )
    edge = citations("điểm a khoản 1 Điều 35 của Bộ luật Lao động", "nd_145_2020", "7")[0]
    assert edge["reference_type"] == "implementing_guideline"
    assert edge["target_provision_id"] == "45-2019-QH14_D35_K1_da"
    assert citations("Trừ khoản 2 Điều này")[0]["reference_type"] == "exception"


def test_external_law_cannot_fall_back_to_internal_article():
    assert citations("Điều 6 Luật Ví dụ")[0]["target_provision_id"] is None
    assert citations("Điều 7 của Luật Việc làm")[0]["reason"] == "ambiguous_edition"
    assert citations("Điều 7 Luật Việc làm năm 2013")[0]["target_provision_id"] == "38-2013-QH13_D7"
    edge = citations("khoản 7 Điều 15 và Phụ lục I kèm theo của Nghị định số 128/2025/ NĐ-CP")[0]
    assert edge["target_provision_id"] == "128-2025-ND-CP_D15_K7"
    assert citations("Điều 2 của Luật này", article="219")[0]["reason"] == "ambiguous_amendment"


def test_no_self_edges_for_headings():
    row = dict(
        kind="article", hierarchy_path=["Điều 1"], version_id="fixture", transitional_rules=[]
    )
    assert list(rg.extract(row, "Điều 1. Tiêu đề", DOCS["blld_2019"])) == []


def example(first_end=NOW, second_start=NOW):
    source = rows("Chiếu theo khoản 1 Điều 2.", limit=7)
    a = rows("old", "2", version=Version(1, date(2021, 1, 1), first_end))
    b = rows("new", "2", version=Version(2, second_start))
    rule = rows("khoản 1 Điều 2", "3", transition=True)
    graph = rg.assemble(reversed(source + a + b + rule), DOCS)
    return graph, source[0]["version_id"], a[0]["provision_id"], rule[0]["version_id"]


def test_reassembly_and_dynamic_resolution_survive_save(tmp_path):
    graph, src, pid, rule = example()
    path = tmp_path / "graph.json"
    graph.save(path)
    assert "target_version_id" not in path.read_text("utf8")
    loaded = rg.ReferenceGraph.load(path)
    assert len(loaded.outgoing[src]) == 1
    assert loaded.resolve(src, OLD)[0]["target_version_id"] == pid + "_v1"
    assert loaded.resolve(src, NOW)[0]["target_version_id"] == pid + "_v2"
    assert loaded.resolve(rule, NOW)[0]["reference_type"] == "transitional"
    assert loaded.resolve(src, date(2020, 12, 31))[0]["reason"] == "source_outside_interval"
    assert json.loads(path.read_bytes())["adjacency"][src][0]["target_provision_id"] == pid


def test_gap_never_uses_nearest_version():
    g, src, _, _ = example(first_end=OLD)
    row = g.resolve(src, OLD)[0]
    assert row["reason"] == "no_effective_version" and row["target_version_id"] is None


def test_overlap_returns_ambiguity_even_when_order_changes():
    g, src, _, _ = example(second_start=OLD)
    row = g.resolve(src, OLD)[0]
    assert row["resolve_status"] == "ambiguous" and row["target_version_id"] is None


def test_transition_requires_effective_evidence_and_matching_context():
    g, src, pid, rule = example()
    saved = rg.Transition(src, pid, rule, OLD)
    assert g.resolve(src, NOW, transitions=[saved])[0]["target_version_id"] == pid + "_v1"
    assert g.resolve(src, NOW)[0]["target_version_id"] == pid + "_v2"
    assert (
        g.resolve(src, NOW, transitions=[saved, saved])[0]["reason"]
        == "conflicting_transition_rules"
    )
    unrelated = rg.Transition(src, "another", rule, OLD)
    assert g.resolve(src, NOW, transitions=[unrelated])[0]["target_version_id"] == pid + "_v2"
    for invalid in [
        rg.Transition(src, pid, src, OLD),
        rg.Transition(src, pid, rule, date(2027, 1, 1)),
    ]:
        assert g.resolve(src, NOW, transitions=[invalid])[0]["reason"] == "invalid_transition_rule"
    g.nodes[rule]["valid_to"] = "2026-01-01"
    assert g.resolve(src, NOW, transitions=[saved])[0]["target_version_id"] is None


def test_orphan_targets_are_retained():
    source = rows("khoản 1 Điều 88 của Nghị định số 93/2020/NĐ-CP")
    g = rg.assemble(source, DOCS)
    edge = g.resolve(source[0]["version_id"], NOW)[0]
    assert edge["target_provision_id"] == "93-2020-ND-CP_D88_K1"
    assert edge["reason"] == "orphan_target" and edge["target_version_id"] is None


@pytest.mark.parametrize("mode", ["duplicate", "truncated", "changed", "offset"])
def test_invalid_input(mode):
    parts = rows("dẫn chiếu khoản 1 Điều 2", limit=10)
    if mode == "duplicate":
        parts.append(parts[0])
    elif mode == "truncated":
        parts.pop()
    elif mode == "changed":
        parts[0]["content_hash"] = "wrong"
    else:
        parts[1]["start"] = 1
    with pytest.raises(ValueError):
        rg.assemble(parts, DOCS)


def test_explicit_old_law_does_not_redirect_to_same_number_in_new_law():
    source = rows("khoản 1 Điều 2 của Luật Việc làm số 38/2013/QH13", "5", "luat_bhxh_2024")
    old = rows("văn bản cũ", "2", "luat_viec_lam_2013")
    new = rows("văn bản mới", "2", "luat_viec_lam_2025")
    g = rg.assemble(source + old + new, DOCS)
    assert g.resolve(source[0]["version_id"], OLD)[0]["target_version_id"] == old[0]["version_id"]
    assert g.resolve(source[0]["version_id"], NOW)[0]["reason"] == "no_effective_version"


def test_citation_in_current_article_does_not_inherit_another_law():
    edges = citations(
        "khoản 2 Điều này và khoản 3 Điều 35 của Bộ luật Lao động", "nd_145_2020", "7"
    )
    assert [e["target_provision_id"] for e in edges] == [
        "145-2020-ND-CP_D7_K2",
        "45-2019-QH14_D35_K3",
    ]


def test_orphan_report_and_integrity(tmp_path):
    parts = rows("khoản 1 Điều 88 của Nghị định số 93/2020/NĐ-CP")
    path = tmp_path / "chunks.jsonl"
    raw = "".join(json.dumps(row) + "\n" for row in parts).encode()
    path.write_bytes(raw)
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            dict(
                run_id="mock",
                chunks_sha256=rg.sha256(raw),
                manifest_sha256=rg.sha256(rg.settings.paths.manifest_file.read_bytes()),
                totals=dict(provisions=1, chunks=len(parts)),
            )
        ),
        encoding="utf8",
    )
    saved = rg.build(report, tmp_path / "out")
    stats = json.loads(saved.read_bytes())
    assert stats["orphan_targets"] == ["93-2020-ND-CP_D88_K1"]
    assert stats["orphan_parents"] == [parts[0]["version_id"]]
    assert stats["statuses"] == {"unresolved": 1}
    assert json.loads((saved.parent / "unresolved.jsonl").read_bytes())["reason"] == "orphan_target"
    path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="Mismatch"):
        rg.build(report, tmp_path / "out")


def test_annex_number_is_not_a_clause_in_current_article():
    text = "theo khoản 3 Phụ lục kèm theo Nghị định này."
    edge = citations(text, "nd_74_2024", "3")[0]
    assert edge["target_provision_id"] == "74-2024-ND-CP_PL_3"
    assert edge["mention"] == text[5:-1]
    other = citations("khoản 3 Phụ lục II", "nd_145_2020", "3")[0]
    assert other["target_provision_id"] is None and other["reason"] == "ambiguous_annex"
