"""Scenario guardrails tested without access to private drafts or model weights."""

import json
from pathlib import Path

import pytest

from src.training import sft_receipts as receipts
from src.training import sft_scenarios as s


@pytest.fixture
def item():
    return dict(
        source="1.2.3,1.2.4",
        topic="demo",
        question="Ai thực hiện và khi nào?",
        answer="A thực hiện.|Trong 03 ngày.",
    )


@pytest.fixture
def lookup():
    return {f"1.2.{n}": dict(version_id=f"1-demo_D2_K{n}_v1", chunk_id=str(n)) for n in [3, 4]}


def test_each_claim_requires_its_own_evidence(item, lookup):
    case = s.bind(item, lookup)
    assert case["kind"] == "both" and case["claims"] == [
        ("3", "A thực hiện."),
        ("4", "Trong 03 ngày."),
    ]
    case["context"] = ["4", "noise", "3"]
    chunks = {k: {"verbatim_text": k} for k in case["context"]}
    tests = list(s.ablations(case, chunks))
    assert len(tests) == 6
    assert tests[2] == ("4\nnoise", "A thực hiện.")
    assert tests[5] == ("noise\n3", "Trong 03 ngày.")


@pytest.mark.parametrize(
    "edit",
    [
        {"answer": "Chỉ một nhận định."},
        {"source": "1.2.3,1.2.3"},
        {"source": "1.2.3,1.2.9"},
        {"question": "A thực hiện. Khi nào?"},
        {"answer": "Sai.|"},
    ],
)
def test_reject_unbound_scenarios(item, lookup, edit):
    with pytest.raises(ValueError):
        s.bind(item | edit, lookup)


def test_reject_cross_article_and_stale_edits(item, lookup, monkeypatch):
    case = s.bind(item, lookup)
    lookup["1.2.4"]["version_id"] = "1-demo_D3_K4_v1"
    with pytest.raises(ValueError, match="group"):
        s.bind(item, lookup)
    monkeypatch.setattr(s, "questions", lambda: [item])
    monkeypatch.setattr(s, "read", lambda path: {"unknown": "Draft."})
    with pytest.raises(ValueError, match="Stale"):
        s.proposals([case])


@pytest.mark.parametrize("bad", ["03 ngày", "3 ngày làm việc", "03 tháng", "20%", "1", "½ tháng"])
def test_digits_are_bound_to_units_and_not_clause_numbers(bad):
    src = "1. Chậm nhất 03 ngày làm việc."
    assert s.numeric_support("03 ngày làm việc", src)
    assert not s.numeric_support(bad, src)


def test_no_new_cross_split_context(monkeypatch):
    monkeypatch.setattr(s, "source_keys", lambda r: {("source", r["id"])})
    monkeypatch.setattr(s.prev, "identifiers", lambda r: {("source", r["id"])})

    def row(k, part):
        return dict(
            id=k,
            sample_id=k,
            validation_scores={"duplicate_screen": True},
            duplicate_flags=[],
            cited_version_ids=[k],
            split=part,
            messages=[{}, {}, dict(content=k)],
        )

    rows = [row("old", "train"), row("left", "train"), row("right", "val")]
    chosen = s.choose(rows, [(1, 2)], {"train": [], "val": [dict(id="old")]})
    assert rows[0]["duplicate_flags"] == ["opposite_lookup"]
    assert sum(map(len, chosen.values())) == 1
    assert sum(bool(r["failures"]) for r in rows) == 2


def test_review_links_claims_and_rejects_stale_receipt(tmp_path):
    rows = [dict(sample_id="demo", claims=[{"claim": "</script>"}])]
    s.prev.view(rows, "scenarios", folder=tmp_path)
    html = (tmp_path / "scenarios.html").read_text("utf8")
    assert "Căn cứ đề xuất" in html and "scenarios_marks.json" in html
    packet = json.loads(html.split('id="packet">')[1].split("</script>")[0])
    assert packet["rows"] == rows
    assert receipts.audit(packet, tmp_path)["missing"] == ["demo"]
    with pytest.raises(ValueError):
        receipts.validate(packet, dict(packet="old", reviewer="Reader", marks={}))


def test_public_summary_has_no_release_or_leakage():
    r = s.read(Path("docs/sft_scenarios.json"))
    assert r["prior_sha256"] == s.digest(s.read(s.BASE))
    assert not r["training_allowed"] and r["human_approved"] == r["cu_used"] == 0
    assert r["gate_c"] == "pilot_only" and r["controls"] == 570 and r["previous_lookups"] == 1500
    n = r["selected"]["n"]
    assert r["selected"]["failure_sets"] == {"none": n}
    assert n == sum(r["topics"].values()) == sum(r["documents"].values())
    assert r["changes"]["initial_selected"] + r["changes"]["revised"] == n
    assert n + r["held"] == r["candidates"]["n"] == 101
    assert r["split"]["internal_alerts"] == r["split"]["shared_keys"] == 0
    assert r["split"]["all_pairs"] == n * (n - 1) // 2
    multi = sum(p["multi"] for p in r["split"]["parts"].values())
    assert r["claims"] == n + multi and r["ablations"] == n + 5 * multi
    assert all(v["passed"] == v["checked"] == n for v in r["selected"]["gates"].values())
