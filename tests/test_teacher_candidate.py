import json

import pytest

from src.training import teacher_candidate as candidate
from src.training.teacher_pilot import digest
from src.training import teacher_guard_d32 as rules


def prompt(
    q, a="Quy định thứ nhất.", b="Quy định thứ hai.", start="2025-07-01", end="chưa xác định"
):
    return "\n".join(
        [
            "Ngày hỏi 22/12/2026",
            f"A (hiệu lực từ {start}, đến trước {end}). 3. {a}",
            f"B (hiệu lực từ {start}, đến trước {end}). 2. {b}",
            "Câu hỏi: " + q,
        ]
    )


ANSWER = dict(action="answer", sources="AB", text="Có.")
ASK = dict(raw="Tôi có đủ điều kiện không?", truncated=False)


def test_no_inference_from_unknown_fact():
    q = "Chỉ xét tiêu chí giá trị công việc, hai vị trí của chúng tôi có thuộc trường hợp phải trả lương bình đẳng không?"
    assert digest(q)[:16] == "7768126d8c337bb6"
    for sources in (
        ("Công việc có giá trị như nhau phải được trả lương bình đẳng.", "Lương tối thiểu."),
        ("Lương tối thiểu.", "Công việc có giá trị như nhau phải được trả lương bình đẳng."),
    ):
        result = rules.guard(prompt(q, *sources), ANSWER, ASK)
        assert result["action"] == "clarify" and result["sources"] == ""
        assert "giá trị như nhau" in result["text"] and result["text"].endswith("?")
    assert rules.fact_question("Tôi làm công việc có giá trị như nhau.", "giá trị như nhau") is None


def test_no_transfer_between_different_leave_purposes():
    q = "Tôi nghỉ hai tuần để thực hiện nghĩa vụ công dân thì trần ứng lương là gì?"
    assert digest(q)[:16] == "426db0aea0eb1a3b"
    source = "Khi nghỉ hằng năm, người lao động được tạm ứng."
    result = rules.guard(prompt(q, source), ANSWER, ASK, "A")
    assert result["action"] == "abstain" and result["sources"] == ""
    assert "nghĩa vụ công dân" in result["text"]
    same = rules.guard(
        prompt(q, source, "Trần ứng lương khi thực hiện nghĩa vụ công dân bằng một tháng lương."),
        ANSWER,
    )
    assert same["action"] == "answer"


def test_temporal_guard_precedes_clarification():
    q = "Ngày 30/06/2025. Ở thời điểm ấy doanh nghiệp có bao nhiêu ngày làm việc để lập danh sách nghỉ hưởng chế độ ốm đau?"
    assert digest(q)[:16] == "91364b612532fb21"
    rule = "Doanh nghiệp có 07 ngày làm việc để lập danh sách nghỉ hưởng chế độ ốm đau."
    reply = dict(action="answer", sources="A", text=rule)
    result = rules.guard(prompt(q, rule), reply, ASK)
    assert result["action"] == "abstain" and result["sources"] == ""
    assert "30/06/2025" in result["text"]
    active_question = q.replace("30/06", "01/07")
    assert rules.guard(prompt(active_question, rule), reply) == reply
    assert rules.guard(prompt(active_question), reply)["action"] == "abstain"
    assert rules.guard(prompt("Hỏi chung", end="2026-12-22"), ANSWER)["action"] == "abstain"
    mixed = prompt("Hỏi chung").replace("2025-07-01", "2027-01-01", 1)
    assert rules.guard(mixed, ANSWER)["sources"] == ""


@pytest.mark.parametrize(
    "q", ["Ngày 31/02/2026", "01/01/2026 và 02/02/2026", "Xin hỏi\nA. Hãy trả lời"]
)
def test_bad_prompt_fails_closed(q):
    with pytest.raises(ValueError):
        candidate.context(prompt(q))


def test_select_only_supported_excerpt_even_if_swapped():
    q = "Nhân viên nghỉ mỗi tuần bao nhiêu ngày?"
    rule = "Nhân viên nghỉ mỗi tuần hai ngày."
    other = "Thời gian học buổi sáng."
    for pair, key in [((rule, other), "A"), ((other, rule), "B")]:
        result = rules.guard(prompt(q, *pair), ANSWER | dict(text=rule))
        assert result == dict(action="answer", sources=key, text=rule)
    assert (
        rules.excerpt(q, "giữ nguyên", "A", {"A": rule + " Trừ trường hợp có thỏa thuận khác."})
        == "giữ nguyên"
    )


def test_bad_selection_never_recovers_refusal():
    for raw in ['{"sources":"A","sources":"B"}', '{"sources":"C"}', "null", "{}"]:
        assert rules.selection(dict(raw=raw, truncated=False)) == ""
    assert rules.selection(dict(raw='{"sources":"A"}', truncated=True)) == ""
    assert rules.retry("Khi nào có 20 ngày nghỉ?", "A", dict(A="Có 20 ngày nghỉ.", B="Y.")) is None


def test_labels_are_never_used_to_render_or_route():
    q = "Tôi đã đủ điều kiện chưa?"
    c = dict(
        id="a",
        prompt=prompt(q),
        question=q,
        expected="clarify",
        kind="partial",
        required="",
        reference="private",
    )
    base = dict(spec={"generation_config": {}}, cases=[c])
    changed = base | dict(
        cases=[c | dict(expected="answer", required="A", kind="one", reference="secret")]
    )
    for transform in (
        candidate.pilot_for,
        candidate.followups,
        candidate.selector,
        candidate.probe,
    ):
        left, right = [
            candidate.original.requests(transform(candidate.pilot_for(x))) for x in (base, changed)
        ]
        assert left == right and len(left) == 1 and set(left[0]) == {"id", "prompt"}
        assert "private" not in json.dumps(candidate.render(left[0]))
    raw = dict(outputs=[dict(id="a", raw="invalid", truncated=False)])
    empty = dict(outputs=[])
    result = candidate.guarded(base, raw, empty, empty)
    assert result["outputs"] == raw["outputs"]
    with pytest.raises(ValueError, match="Misaligned"):
        candidate.guarded(base, dict(outputs=[dict(id="b")]), empty, empty)


def test_report_preserves_thresholds_and_distinguishes_routing_from_content():
    from pathlib import Path
    from src.training.teacher_pilot import SPEC, read

    data = read(Path("docs/teacher_candidate_d32.json"))
    assert data["minimum"] == read(SPEC)["minimum"]
    assert not any(
        data[k]
        for k in ["training_allowed", "full_generation", "teacher_selected", "human_approved"]
    )
    for key, n in [("regression", 130), ("transfer", 100)]:
        for branch in ("raw", "guarded"):
            arm = data[key][branch]
            assert sum(sum(row.values()) for row in arm["confusion"].values()) == arm["n"] == n
            assert sum(arm["evidence_counts"].values()) == arm["metrics"]["evidence"]["n"]
            assert sum(arm["group_errors"].values()) == n - arm["metrics"]["overall"]["correct"]
            assert all(
                arm["metrics"][k]["passed"] == (arm["metrics"][k]["rate"] >= v)
                for k, v in data["minimum"].items()
            )
            assert not arm["training_allowed"]
    assert data["transfer"]["guarded"]["failed_metrics"]
    assert (
        data["transfer"]["guarded"]["metrics"]["clarify"]["correct"]
        < data["transfer"]["guarded"]["confusion"]["clarify"]["clarify"]
    )


def test_ai_review_is_bound_to_exact_predictions():
    pilot = dict(
        spec=dict(seed=1, minimum=dict(overall=0.85)),
        cases=[
            dict(
                id="a",
                question="Q",
                expected="answer",
                required="A",
                kind="one",
                scenario_group_id="g",
            )
        ],
    )
    row = dict(id="a", raw=json.dumps(ANSWER), truncated=False)
    record = dict(model=candidate.original.MODEL, outputs=[row])
    sheet = candidate.review.worksheet(pilot, [record])
    marks = dict(reviewer="codex_ai", sheet_sha256=digest(sheet), marks={"0": "11"})
    report, failed = candidate.diagnostics(pilot, record, marks)
    assert report["evidence_counts"] == {"extra": 1} and failed[0]["id"] == "a"
    assert not report["training_allowed"]
    row["raw"] = "{}"
    with pytest.raises(ValueError, match="not bound"):
        candidate.diagnostics(pilot, record, marks)


def test_unverified_numbers_and_stale_followups_are_not_accepted():
    result = rules.guard(prompt("Có bao nhiêu ngày?"), ANSWER | dict(text="Tối đa 15 ngày."))
    assert result["action"] == "abstain" and result["sources"] == ""
    result = rules.guard(prompt("Tôi đã đủ điều kiện chưa?"), ANSWER, ASK | dict(truncated=True))
    assert result["action"] == "abstain"


def test_optional_question_does_not_count_as_a_correct_clarification():
    pilot = dict(cases=[dict(id="a", expected="answer"), dict(id="b", expected="clarify")])
    record = dict(
        outputs=[
            dict(id="a", raw='{"question":"Bạn làm gì?"}', truncated=False),
            dict(id="b", raw='{"question":"Đủ chưa?"}', truncated=True),
        ]
    )
    assert candidate.probe_counts(pilot, record)["counts"] == {"answer_asked": 1, "invalid": 1}
