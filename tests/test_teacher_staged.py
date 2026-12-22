"""No external calls or local artifacts are required for these checks."""

from collections import Counter
import json
from pathlib import Path

import pytest

from src.training import teacher_staged as t


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.setattr(
        t.previous.d31, "environment", lambda: ({i: i for i in range(40)}, None, None)
    )
    monkeypatch.setattr(t.previous, "active", lambda *_: True)

    def extract(spec, keys):
        return {
            k: dict(
                chunk_id=i,
                version_id=k,
                valid_from="2026-01-01",
                valid_to=None,
                verbatim_text=f"Đoạn trích thuộc nhóm {k}.",
            )
            for i, k in enumerate(sorted(keys))
        }

    monkeypatch.setattr(t.base, "extract_sources", extract)
    return t.prepare()


def test_balanced_independent_cases(pilot):
    assert t.prepare() == pilot
    assert len({c["id"] for c in pilot["cases"]}) == 100
    assert Counter(c["expected"] for c in pilot["cases"]) == {
        "answer": 60,
        "abstain": 20,
        "clarify": 20,
    }
    assert set(
        Counter((c["kind"], t.personal(c["question"])) for c in pilot["cases"]).values()
    ) == {10}
    assert len(t.request_rows(pilot, "route")) == 96
    for c in pilot["cases"]:
        if c["kind"] in ("complete", "other"):
            idx = int(c["scenario_group_id"][-2:]) - 1
            source = t.previous.groups(t.TABLE)[idx][
                "first" if c["kind"] == "complete" else "second"
            ]
            assert c["sources"]["AB".index(c["required"])] == source


def test_isolated_stages(pilot):
    decisions = {c["id"]: ["Q", "Bạn làm gì?"] for c in pilot["cases"]}
    item = next(c for c in pilot["cases"] if c["kind"] == "complete")
    decisions[item["id"]] = ["A", ""]
    writer = t.request_rows(pilot, "write", routes=decisions)
    assert len(writer) == 1 and set(writer[0][1][2]) == {"A"}
    assert item["sources"][1] not in str(writer)
    outputs = {c["id"]: dict(draft=None, issues=["hidden"]) for c in pilot["cases"]}
    for stage in t.MODELS:
        packets = list(t.packets(t.request_rows(pilot, stage, decisions, outputs), stage))
        for p in packets:
            assert all(
                key not in p["prompt"]
                for key in (
                    "expected",
                    "required",
                    "hidden",
                    "scenario_group_id",
                    *t.MODELS.values(),
                    *p["ids"],
                )
            )
        for c in pilot["cases"]:
            c.update(expected="hidden", required="hidden", kind="hidden")
        assert packets == list(t.packets(t.request_rows(pilot, stage, decisions, outputs), stage))


def prompt(
    a="Người tham gia phải nộp lệ phí, trừ trường hợp bị lỗi hệ thống.",
    q="Có phải nộp lệ phí không?",
):
    return f"Ngày hỏi 22/12/2026\nA (hiệu lực từ 2026-01-01, đến trước chưa xác định). {a}\nB (hiệu lực từ 2025-01-01, đến trước 2026-12-22). Học viên đến lớp.\nCâu hỏi: {q}"


def test_inactive_or_fabricated_decision():
    assert t.route(prompt(), ["B", ""]) == ["error", "invalid_source"]
    assert t.route(prompt(), ["A", "có thỏa thuận"])[0] == "error"
    assert t.route(prompt(), ["Q", "Đã biết? Hỏi lại?"])[0] == "error"
    q = prompt(q="Ngày 01/01/2024, có được không?")
    assert t.route(q, None)[0] == "X" and "01/01/2024" in t.route(q, None)[1]
    assert t.compose(prompt(), ["Q", "Cần gì?"], {"A": "Dữ kiện"})[0] is None
    assert t.compose(prompt(), ["A", ""], {"B": "Không."})[0] is None


@pytest.mark.parametrize(
    ("source", "wrong", "issue"),
    [
        ("Phải nộp lệ phí, trừ trường hợp lỗi hệ thống.", "Phải nộp lệ phí.", "lost_exception"),
        (
            "Phải nộp lệ phí, trừ trường hợp lỗi hệ thống.",
            "Không phải nộp lệ phí, trừ trường hợp lỗi hệ thống.",
            "inverted_exception",
        ),
        (
            "Không được hưởng lương, trừ khi có thỏa thuận.",
            "Được hưởng lương, trừ khi có thỏa thuận.",
            "inverted_exception",
        ),
        ("Không được ủy quyền lại.", "Được ủy quyền lại.", "lost_negation"),
        ("Thời hạn 06 tháng.", "Thời hạn 6 ngày.", "unsupported_quantity"),
        ("Thời hạn 06 tháng.", "Thời hạn 8 tháng.", "unsupported_number"),
        ("Thời hạn 06 tháng.", "Lệ phí được miễn.", "unsupported_claim"),
    ],
)
def test_mutated_claims(source, wrong, issue):
    good, problems = t.compose(prompt(source), ["A", ""], {"A": source})
    assert good and not problems
    bad, problems = t.compose(prompt(source), ["A", ""], {"A": wrong})
    assert bad is None and issue in problems


def test_immutable_batch_and_reply(tmp_path):
    rows = [("a", ["question"]), ("b", ["other"])]
    (packet,) = t.packets(rows, "route")
    t.freeze(
        tmp_path / "route/0.json", dict(sha256=t.digest(packet), text='[[0,"Q","Hỏi?"],[1,"B",""]]')
    )
    assert len(t.collect(tmp_path, "route", rows)) == 2
    with pytest.raises(ValueError):
        t.collect(tmp_path, "route", rows[::-1])
    for text in ('[[0,"Q","Hỏi?"]]', '[[0,"A",""],[0,"B",""]]', '[[0,"C",""],[1,"A",""]]'):
        with pytest.raises(ValueError):
            t.decode(packet, text, "route")
    with pytest.raises(ValueError):
        t.decode(packet, '[[0,{"A":"x","A":"y"}],[1,{}]]', "write")


def test_quarantine_keeps_denominator(pilot):
    routes = {c["id"]: [t.target(c), "Thông tin?"] for c in pilot["cases"]}
    written = {
        c["id"]: [{k: "Đoạn trích." for k in c["required"]}]
        for c in pilot["cases"]
        if c["required"]
    }
    uid = next(iter(written))
    written[uid] = [{"C": "Nguồn lạ."}]
    out = t.build(pilot, routes, written)
    assert not out[uid]["response"] and not any(r["eligible_for_training"] for r in out.values())
    marks = {k: [v[0], "11", ""] for k, v in routes.items()}
    report, rows, failures = t.evaluate(pilot, routes, out, marks)
    assert len(rows) == 100 and len(failures) == report["quarantined"] == 1
    assert report["metrics"]["overall"]["correct"] == 99
    assert report["metrics"]["overall"]["n"] == 100
    assert not report["teacher_selected"] and not report["training_allowed"]


def test_erratum_does_not_modify_prompt_or_orig_labels(pilot):
    revised = t.corrected(pilot)
    changed = [(c, d) for c, d in zip(pilot["cases"], revised["cases"], strict=True) if c != d]
    ((old, new),) = changed
    assert old["sources"]["AB".index(old["required"])] == "L99_1"
    assert new["sources"]["AB".index(new["required"])] == "L99_2"
    assert old | dict(required=new["required"]) == new
    assert t.request_rows(pilot, "route") == t.request_rows(revised, "route")
    with pytest.raises(ValueError):
        t.corrected(revised)


def test_offline_blind_review(pilot, tmp_path):
    for src in pilot["sources"].values():
        src["source_url"] = "https://example.org"
    outputs = {
        c["id"]: dict(
            draft=dict(action="answer", sources="A", text="</script><x>"), issues=["hidden"]
        )
        for c in pilot["cases"]
    }
    path = tmp_path / "review.html"
    t.human_packet(pilot, outputs, path)
    html = path.read_text(encoding="utf8")
    assert "</script><x>" not in html and all(name not in html for name in t.MODELS.values())
    bundle = json.loads(html.split('id="packet">')[1].split("</script>")[0])
    assert bundle["digest"] == t.digest(bundle["rows"]) and len(bundle["rows"]) == 100
    assert all(
        r["failures"] == [] and "required" not in r and "expected" not in r for r in bundle["rows"]
    )


def test_no_external_call_with_wrong_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(t, "ROOT", tmp_path)
    t.freeze(tmp_path / "fresh/locked.json", {})
    monkeypatch.setattr(
        t.subprocess, "run", lambda *args, **kwargs: pytest.fail("Unexpected model call")
    )
    with pytest.raises(ValueError, match="hash"):
        t.process("fresh", "route", "wrong")
    with pytest.raises(ValueError, match="send"):
        t.process("fresh", "score", "wrong")


def test_second_filter_detects_swaps_and_local_negation():
    a = "Người lao động phải đăng ký trước ngày thi."
    b = "Người lao động có quyền hỏi thông tin về kết quả."
    assert not t.distinctive(a, a, [b])
    assert "alternate_source" in t.distinctive(a, b, [b])
    rule = "Người này không được nhận quà. Người khác không được nhận vé."
    assert "local_negation_flip" in t.distinctive(rule, rule.replace("không ", "", 1), [])
    assert not t.distinctive(rule, rule, [])
    clause = (
        "Phải trả tiền tàu xe cho người đi tàu xe, trừ trường hợp người đi tàu xe tự ý bỏ chuyến."
    )
    assert "unbacked_exception" in t.distinctive(clause, clause.split(",")[0], [])
    assert not t.distinctive(clause, clause, [])


def test_published_results_stay_bound():
    data = t.read(Path("docs/teacher_staged.json"))
    old = data["prior"]
    fresh = data["fresh"]
    assert old["qwen14"]["correct_action"] == 82
    assert fresh["threshold"] == t.read(t.base.SPEC)["minimum"]
    assert fresh["models"] == t.MODELS and t.MODELS["review"].startswith("claude-")
    assert fresh["prompt_sha256"] == t.digest([t.PREFIX, t.INSTRUCTIONS])
    assert fresh["table_sha256"] == t.digest(t.previous.groups(t.TABLE))
    assert fresh["errata_sha256"] == t.digest(t.read(Path("configs/teacher_staged_errata.json")))
    assert fresh["human_approved"] == 0
    assert not any(
        fresh[k]
        for k in (
            "teacher_selected",
            "training_allowed",
            "training_started",
            "gate_b_open",
            "full_generation",
        )
    )
    for result in (fresh, fresh["after_erratum"], fresh["second_filter"]):
        m = result["metrics"]
        assert m["overall"]["n"] == 100
        assert m["evidence"]["n"] == m["factual"]["n"] == 60
        assert m["clarify"]["n"] == m["abstain"]["n"] == 20
        assert set(result["failed"]) == {k for k, v in m.items() if not v["passed"]}
        if "by_kind" in result:
            assert (
                sum(sum(group.values()) for group in result["by_kind"].values())
                == m["overall"]["correct"]
            )
    for report in (fresh, old):
        controls = report["stress"]
        assert controls["intact"] == dict(n=40, blocked_before=0, blocked_after=0)
        assert controls["swapped"]["blocked_after"] == controls["swapped"]["n"] == 40
    assert fresh["second_filter"]["quarantined"] >= fresh["quarantined"]
    assert fresh["code_sha256"] == t.digest(Path(t.__file__).read_text(encoding="utf8"))
    final = fresh["after_retry"]
    assert final["retry_count"] == fresh["flag_counts"]["length"] == 7
    assert final["failed"] == [] and final["metrics"]["overall"]["n"] == 100
    assert final["human_approved"] == 0 and not final["training_allowed"]
    assert fresh["strict_overall"] == 100 - len(fresh["manual_queue"])
    assert set(fresh["manual_queue"]) == set(data["blind_check"]["checks"])
    assert fresh["retry_prompt_sha256"] == t.digest(t.SHORT)


def test_conflicting_arrays_are_not_scored():
    packet = dict(ids=["x"])
    with pytest.raises(ValueError):
        t.decode(packet, '[[0,"A","11",""]]\n[[0,"B","01","no"]]', "review")


def test_retry_only_for_length(pilot, monkeypatch, tmp_path):
    routes = {c["id"]: [t.target(c), "Thông tin?"] for c in pilot["cases"]}
    written = {
        uid: [{key: "Đoạn trích." for key in route[0]}]
        for uid, route in routes.items()
        if route[0] in ("A", "B", "AB")
    }
    first, second = [uid for uid, claims in written.items() if len(claims[0]) == 1][:2]
    key = next(iter(written[first][0]))
    original = written[first]
    written[first] = [{key: "Đoạn trích. " * 40}]
    written[second] = [{"C": "Không có căn cứ."}]
    out = t.filter_again(pilot, t.build(pilot, routes, written))

    def fake_collect(folder, stage, requests, execute, extra):
        assert [uid for uid, _ in requests] == [first]
        if stage == "write":
            assert extra == t.SHORT
            return {first: original}
        return {first: [key, "11", ""]}

    monkeypatch.setattr(t, "collect", fake_collect)
    final, selected = t.shorten(tmp_path, pilot, routes, written, out)
    assert selected == {first} and final[first]["response"] and final[second] == out[second]
    marks = {uid: [route[0], "00", ""] for uid, route in routes.items()}
    new = t.recheck(tmp_path, pilot, final, selected, marks)
    assert new[first][1] == "11" and new[second] == marks[second] and marks[first][1] == "00"
