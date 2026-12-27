import pytest

from src.training import blind_eval as blind, pipeline_report as pr, pipeline_score as ps

ROWS = [
    dict(sample_id="a", query_text="Bao nhiêu?", query_date="2026-12-20", expected_action="answer", reference_answer="85%",
         required_evidence_sets=[["L_v1"]], supporting_version_ids=[], scenario_group_id="g1", applicable_date="2026-12-20",
         expected_calculation=None),
    dict(sample_id="b", query_text="Còn tôi?", query_date="2026-12-20", expected_action="clarify", reference_answer=None,
         required_evidence_sets=[], supporting_version_ids=[], scenario_group_id="g2", applicable_date=None,
         expected_calculation=None),
]
CHUNKS = dict(c1=dict(chunk_id="c1", version_id="L_v1", start=0, verbatim_text="Ít nhất 85%."))


def reply(text, action="answer", quote="Ít nhất 85%.", day="2026-12-20"):
    answered = action == "answer"
    claims = [dict(citations=[dict(chunk_id="c1", quote=quote)])] if answered else []
    return dict(reply=text, action=action, answered=answered, claims=claims, written=None, calculation=None, applicable_date=day)


REPLIES = dict(
    old=dict(a=reply("85%"), b=reply("90%", quote="Ít nhất 90%.")),
    new=dict(a=reply("85%"), b=reply("Bạn làm loại hợp đồng nào?", "clarify")),
)


def grade(name, mark, critical=False):
    return dict(id=name, mark=mark, critical=critical, reason="", reference_problem="")


def test_equal_replies_are_graded_once_and_the_pipeline_is_hidden():
    packet, key = ps.items(ROWS, REPLIES, ps.version_texts(CHUNKS), 1)
    assert len(packet) == 3 and sorted(len(v) for v in key.values()) == [1, 1, 2]
    assert not any(word in str(packet) for word in ("old", "new"))
    assert {p["law"] for p in packet} == {"Ít nhất 85%.", ""}


def test_scores_need_the_right_action_and_a_good_mark():
    packet, key = ps.items(ROWS, REPLIES, ps.version_texts(CHUNKS), 1)
    grades = [grade(p["id"], {"85%": "A", "90%": "X"}.get(p["reply"], "C"), p["reply"] == "90%") for p in packet]
    report = ps.score(ROWS, REPLIES, ps.marks(grades, key), CHUNKS)
    assert (report["old"]["successes"], report["new"]["successes"]) == (1, 2)
    assert (report["old"]["critical"], report["new"]["critical"]) == (1, 0)
    assert report["old"]["quotes"] == dict(n=2, good=1) and report["old"]["temporal"] == dict(n=1, right=1)
    assert report["difference"]["overall_success"]["delta"] == 0.5
    with pytest.raises(ValueError):
        ps.marks(grades[1:], key)


def test_packets_keep_the_key_apart(tmp_path):
    packet, key = ps.items(ROWS, REPLIES, {"L_v1": "x"}, 1)
    assert ps.write_packets(packet, key, tmp_path, size=2) == 2
    assert not (tmp_path / "part_0/key.json").exists() and (tmp_path / "part_1/items.json").exists()


@pytest.fixture()
def frozen(tmp_path, monkeypatch):
    criteria = tmp_path / "criteria.yaml"
    criteria.write_text("frozen_before_blind_test: true\nfrozen_at: '2026-12-27'\n", "utf8")
    state = dict(files={"a.py": "1"}, corpus_sha256="c")
    for name, value in (("CRITERIA", criteria), ("MANIFEST", tmp_path / "manifest.json"), ("RUN", tmp_path / "run.json")):
        monkeypatch.setattr(blind, name, value)
    monkeypatch.setattr(blind, "snapshot", lambda: state)
    # The tests never touch the real release files.
    monkeypatch.setattr(blind, "_manifest", lambda *_: {})
    monkeypatch.setattr(blind, "_verified_bytes", lambda root, manifest, name: b"{}\n" * blind.SIZES[name])
    return state


def test_release_sets_open_only_for_the_frozen_version(frozen):
    with pytest.raises(FileNotFoundError):
        blind.load()
    blind.freeze()
    first = blind.load()
    assert {k: len(v) for k, v in first.items()} == dict(blind_test=120, release_adversarial=30)
    opened = blind.RUN.read_bytes()
    blind.load()
    assert blind.RUN.read_bytes() == opened
    with pytest.raises(ValueError, match="already opened"):
        blind.freeze()
    frozen["files"]["a.py"] = "2"
    with pytest.raises(ValueError, match="a.py"):
        blind.load()


def test_unfinished_criteria_cannot_be_frozen(frozen):
    blind.CRITERIA.write_text("frozen_before_blind_test: false\nfrozen_at: null\n", "utf8")
    with pytest.raises(ValueError, match="criteria"):
        blind.freeze()


def test_the_check_is_judged_by_what_reaches_the_user():
    marks = dict(final=dict(a="A", b="W", c="A", d="H"), checked=dict(a="A", b="Q", c="Q", d="H"))
    effect = pr.check_effect({arm: {s: dict(mark=m) for s, m in v.items()} for arm, v in marks.items()})
    assert effect["wrong_or_unsupported"] == dict(final=2, checked=1)
    assert (effect["lost"], effect["lost_share"]) == (1, 0.5)


def test_expected_results_come_from_plain_arithmetic_only():
    assert pr.expected("0.5*1.5*12000000") == 9_000_000 and pr.expected("12*9/12") == 9
    with pytest.raises(ValueError):
        pr.expected("__import__('os')")
