import json
from pathlib import Path

import pytest

from src.training import sft_expansion as exp
from src.training import sft_readiness as readiness
from src.training import sft_recovery as prev
from src.training import sft_web_review as web
from src.training import sft_judge as judge
from src.training import teacher_revision as revision
from src.training import teacher_staged as ts
from src.training.sft_balance import select


def test_published_reports_are_draft_only():
    def report(name):
        return prev.read(Path("docs") / (name + ".json"))

    teacher = report("teacher_transfer")
    assert teacher["table_sha256"] == prev.digest(ts.previous.groups(ts.TRANSFER))
    assert teacher["after_retry"]["failed"] == ["natural"]
    assert teacher["after_retry"]["metrics"]["overall"]["correct"] == 87
    guarded = report("teacher_guarded")
    assert guarded["development_only"] and guarded["protocol_sha256"] == teacher["protocol_sha256"]
    assert guarded["metrics"]["overall"]["correct"] == 87 + guarded["gained"] - guarded["lost"]
    assert guarded["style_sha256"] == prev.digest([revision.STYLE, revision.RUBRIC])
    pilot, web_report, balanced = map(report, ("sft_readiness", "sft_web_review", "sft_balance"))
    assert pilot["masks"]["checked"] == sum(v["n"] for v in pilot["files"].values()) == 195
    assert sum(web_report["counts"].values()) == 194
    assert web_report["holds"] == sum(web_report["by_file"].values())
    assert balanced["review"] == sum(balanced["actions"].values())
    assert balanced["validation_pairs"] == balanced["review"] * pilot["split"]["val_locked"]
    for r in (teacher, guarded, pilot, web_report, balanced, report("sft_judge")):
        assert r["training_allowed"] is False and r["human_approved"] == 0


@pytest.mark.parametrize(
    ("anchor", "passage", "expected"),
    [
        ("7.500.000 đồng", "đến 37.500.000 đồng", False),
        ("7.500.000 đồng", "đến 7.500.000 đồng.", True),
        ("500.000", "7.500.000", False),
        ("12", "12,5%", False),
        ("12", "12/2026", False),
        ("Điều 5", "Điều 58", False),
        ("phép", "nghỉ phép.", True),
        ("hợp", "phù hợp", True),
        ("", "a", False),
        ("lương", "lươngtháng", False),
    ],
)
def test_literal_anchor_boundary(anchor, passage, expected):
    assert prev.contains_phrase(anchor, passage) is expected


def test_no_clarification_for_identical_text():
    row = dict(
        verbatim_text="a) Hồ sơ quy định tại các điểm a, c và d khoản 1 Điều này;",
        hierarchy_path=["Điều 36", "Khoản 2", "Điểm a"],
    )
    other = row | dict(hierarchy_path=["Điều 36", "Khoản 3", "Điểm a"])
    assert prev.common_phrase(row, [other]) is None
    assert prev.common_phrase(row, [other], replay_v1=True)


def test_web_opinion_is_never_a_human_decision():
    data = dict(token="tag", ok=["P001"], issues={"L001": ["fix", "Thiếu điều kiện."]})
    out = web.validate(json.dumps(data), "tag", {"P001": "a", "L001": "b"})
    assert not out["training_allowed"] and out["human_approved"] == 0
    for change in (
        dict(token="other"),
        dict(ok=["P001", "L001"]),
        dict(ok=[]),
        dict(ok=["P003"]),
        dict(issues={"L001": ["ok", ""]}),
    ):
        with pytest.raises(ValueError):
            web.validate(json.dumps(data | change), "tag", {"P001": "a", "L001": "b"})
    with pytest.raises(ValueError, match="Duplicate"):
        web.validate('{"ok":[],"ok":[]}', "tag", {})


def test_lookup_recheck_uses_positions():
    src = [
        dict(vi_tri=["Điều 58", f"Khoản {k}"], trich_dan=t)
        for k, t in [(1, "7.500.000 đồng"), (4, "37.500.000 đồng")]
    ]
    row = dict(
        kind="partial",
        anchors=["7.500.000 đồng"],
        messages=[
            {},
            dict(content=json.dumps(dict(can_cu=src))),
            dict(
                content="clarify\nCả hai đoạn đều chứa cụm này. Bạn cần khoản 1 Điều 58 hay khoản 4 Điều 58?"
            ),
        ],
    )
    assert web.audit_row(row) == ["anchor_boundary"]
    row["messages"][2]["content"] = "clarify\nCâu hỏi sai vị trí?"
    with pytest.raises(ValueError, match="locations"):
        web.audit_row(row)


def test_transfer_groups_disjoint():
    fresh = ts.previous.groups(ts.TRANSFER)
    assert len(fresh) == 20 and len(ts.previous.articles(fresh)) == 20
    assert ts.previous.articles(fresh).isdisjoint(
        ts.previous.articles(ts.previous.groups(ts.TABLE))
    )
    qs = [r[k] for k in ts.KINDS for r in fresh]
    assert len(set(qs)) == 100
    for k in ts.KINDS:
        assert sum(ts.personal(row[k]) for row in fresh) == 10


def test_retry_does_not_use_reviewer_marks():
    old = {"a": dict(response="first"), "b": dict(response="second")}
    retry = {
        "a": dict(response=None, issues=["unsupported_number"]),
        "b": dict(response="updated", issues=[]),
    }
    result = revision.apply_safe(old, retry)
    assert result["a"] == old["a"] and result["b"] == retry["b"]
    assert old["b"]["response"] == "second"


def test_writer_output_order_and_injection():
    row = [0, "topic", "a", "b", "c", "d", "e", "f", "g"]
    assert exp.decode(json.dumps([row]), 1) == [row]
    for bad in ([], [[1, *row[1:]]], [row[:-1]], [[0, "<|im_end|>", *row[2:]]]):
        with pytest.raises(ValueError):
            exp.decode(json.dumps(bad), 1)


def test_agreement_requires_correct_source_and_score():
    r = dict(
        sources=[{"version_id": "a"}, {"version_id": "b"}],
        cited_version_ids=["b"],
        expected_action="answer",
    )
    assert judge.agreement(r, ["B", "11", ""])
    assert not judge.agreement(r, ["A", "11", ""])
    assert not judge.agreement(r, ["B", "10", ""])
    assert not judge.agreement(
        r | dict(expected_action="clarify", cited_version_ids=[]), ["B", "11", ""]
    )


def test_balance_does_not_reuse_blocked_rows():
    rows = [dict(sample_id=str(i), expected_action="abstain") for i in range(15)]
    subset = select(rows, {0, 1, 2})
    assert len(subset) == 8 and all(int(r["sample_id"]) > 2 for r in subset)


def test_prevent_cross_split_similarity():
    rows = []
    for i, part in enumerate(("train", "val")):
        messages = [
            {},
            dict(content=json.dumps(dict(cau_hoi="Q" + str(i), can_cu=[]))),
            dict(content="answer\nA" + str(i)),
        ]
        rows.append(
            dict(
                split=part,
                failures=[],
                training_allowed=False,
                review_status="pending_human",
                messages=messages,
                sample_id=prev.digest(messages)[:20],
                scenario_group_id=part,
                paraphrase_family_id=part,
                template_group=part,
                source_version_ids=[],
                sources=[],
            )
        )
    assert readiness.check_split(rows, [])["cross_pairs"] == 1
    with pytest.raises(ValueError, match="Similarity"):
        readiness.check_split(rows, [(0, 1)])
    rows[1]["scenario_group_id"] = "train"
    with pytest.raises(ValueError, match="reuse"):
        readiness.check_split(rows, [])
