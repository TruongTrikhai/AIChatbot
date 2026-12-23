"""Offline D32 draft checks. Tests never require the corpus or model caches."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.training import sft_recovery as s
from src.training import sft_receipts as receipts


def test_receipts_track_conflict_and_never_release(tmp_path):
    rows = [dict(sample_id="a"), dict(sample_id="b")]
    data = dict(rows=rows, digest=s.digest(rows))
    ledger = tmp_path / "ledger"
    submission = tmp_path / "marks.json"
    payload = dict(
        packet=data["digest"], reviewer="Reviewer", marks={"a": dict(grade="ok", note="checked")}
    )
    submission.write_text(json.dumps(payload))
    first = receipts.audit(data, ledger, submission)
    assert first["missing"] == ["b"] and first["reviewed"] == 1 and not first["training_allowed"]
    with pytest.raises(ValueError, match="Repeated"):
        receipts.audit(data, ledger, submission)
    payload["marks"]["a"]["grade"] = "reject"
    submission.write_text(json.dumps(payload))
    second = receipts.audit(data, ledger, submission)
    assert second["needs_action"] == second["conflicts"] == ["a"]
    assert receipts.audit(data, ledger) == second
    with pytest.raises(ValueError, match="Invalid packet"):
        receipts.audit(data | dict(digest="../wrong"), ledger)
    next(ledger.rglob("*.json")).write_text("{}")
    with pytest.raises(ValueError, match="Changed"):
        receipts.audit(data, ledger)


@pytest.mark.parametrize(
    "bad",
    [
        dict(packet="stale"),
        dict(training_allowed=True),
        dict(reviewer=" "),
        dict(marks={}),
        dict(marks={"unknown": dict(grade="ok", note="checked")}),
        dict(marks={"a": dict(grade="ok", note=" ")}),
        dict(marks={"a": dict(grade="pass", note="checked")}),
    ],
)
def test_reject_bad_receipts(bad):
    rows = [dict(sample_id="a")]
    data = dict(rows=rows, digest=s.digest(rows))
    payload = dict(
        packet=data["digest"], reviewer="User", marks={"a": dict(grade="ok", note="checked")}
    )
    with pytest.raises(ValueError):
        receipts.validate(data, payload | bad)


def test_wrong_or_rewritten_quote_fails_closed(monkeypatch):
    monkeypatch.setattr(s.d.mining, "article", lambda _: "art")
    monkeypatch.setattr(s.d, "is_heldout", lambda *_: False)
    monkeypatch.setattr(
        s.d,
        "chat",
        lambda c, _: [dict(role="system", content=""), dict(role="assistant", content=c["text"])],
    )
    calc = SimpleNamespace(verifier=SimpleNamespace(_temporal=lambda *_: None))
    chunks = {"id": dict(version_id="v", verbatim_text="a short phrase")}
    case = dict(
        applicable_date=s.d.DAY.isoformat(),
        context=["id"],
        group="art",
        kind="one",
        anchors=["short"],
        query_text="Quote short",
        text="wrong",
        claims=[("id", "wrong")],
    )
    with pytest.raises(ValueError, match="Edited transcription"):
        s.verify_lookup(case, chunks, calc, len, {}, [])
    case.update(text="different")
    with pytest.raises(ValueError, match="Unbound"):
        s.verify_lookup(case, chunks, calc, len, {}, [])
    case.update(
        claims=[],
        kind="missing",
        text="Không có đoạn nào chứa nguyên cụm “short” trong các trích đoạn được cung cấp.",
    )
    assert not s.verify_lookup(case, chunks, calc, len, {}, [])["validation_scores"]["intent"]
    case.update(kind="inactive", applicable_date="2020-01-01", query_text="short 01/01/2020")
    assert not s.verify_lookup(case, chunks, calc, len, {}, [])["validation_scores"]["temporal"]


def test_duplicate_context_and_protected_neighbour_are_held():
    groups = [
        next(str(i) for i in range(1000) if s.side(str(i)) == part) for part in ("train", "val")
    ]
    groups.extend(["protected", "neighbour", "neighbour"])
    cases = [
        dict(group=g, query_text=f"query {i}", anchors=[str(i)], text=str(i))
        for i, g in enumerate(groups)
    ]
    rows = [
        dict(
            sample_id=str(i),
            validation_scores={"ok": True},
            messages=[
                {},
                dict(
                    content=json.dumps(
                        {
                            "can_cu": [
                                {"trich_dan": "same." if i == 0 else "SAME" if i == 1 else str(i)}
                            ]
                        }
                    )
                ),
            ],
        )
        for i in range(5)
    ]
    s.partition(rows, cases, {2: {"d17_cosine"}}, [(2, 3)], None)
    assert sum(bool(r["failures"]) for r in rows[:2]) == 1
    assert rows[2]["direct_flags"] == ["d17_cosine"]
    assert all("d17_neighbour" in r["duplicate_flags"] for r in rows[3:])
    with pytest.raises(ValueError, match="Insufficient"):
        s.select([r | dict(kind="one", template_group="g") for r in rows])


def test_frozen_draft_report():
    data = s.read(Path("docs/sft_recovery.json"))
    assert data["gate_c"] == "pilot_only" and data["human_approved"] == data["cu_used"] == 0
    assert not data["training_allowed"] and not data["hf_upload"] and data["lookup_only"]
    assert data["selected"]["failure_sets"] == {"none": 1500}
    assert data["reserve"] + data["excluded"] + 1500 == data["candidates"]["n"]
    assert data["pilot"]["failure_sets"] == {
        "none": 44,
        "duplicate_screen": 103,
        "duplicate_screen+nli": 13,
    }
    assert data["teacher"]["held"] == 1
    assert (
        sorted(s.read(s.RATING)["teacher"])
        == s.read(Path("docs/teacher_staged.json"))["fresh"]["manual_queue"]
    )
    audit = data["split"]
    assert audit["max_cosine"] < 0.78 and audit["max_masked_dice"] < 0.45
    assert (
        audit["cross_flags"] == audit["shared_keys"] == 0 and audit["cross_pairs_checked"] == 360000
    )
    assert [audit["parts"][k]["n"] for k in ("train", "val")] == [1200, 300]
    assert sum(data["literal_nli_diagnostic"].values()) == sum(
        p["by_kind"]["one"] + 2 * p["by_kind"]["both"] for p in audit["parts"].values()
    )


def test_stricter_screen_bound_to_draft_report():
    report = s.read(Path("docs/sft_recovery.json"))
    test = s.read(Path("docs/sft_sensitivity.json"))
    assert test["source_sha256"] == s.digest(report) and test["training_allowed"] is False
    assert test["within_flags"] == sum(v["within_flags"] for v in report["split"]["parts"].values())
    assert test["after_both"] == sum(v["retained"] for v in test["parts"].values())
    assert 0 < test["after_both"] <= test["after_internal_only"] < 1500
    assert test["after_both"] <= 1500 - test["failed_nli_answers"]
