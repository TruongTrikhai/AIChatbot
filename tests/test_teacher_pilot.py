from copy import deepcopy
import csv
import json

import pytest

from src.training import teacher_pilot as p
from src.training import teacher_review as r


def output(action="answer", refs="A", body="Đoạn thử nghiệm."):
    return dict(
        id="case1",
        raw=json.dumps(dict(action=action, sources=refs, text=body)),
        truncated=False,
        prompt_tokens=1,
        output_tokens=2,
    )


def experiment():
    spec = p.read(p.SPEC)
    case = dict(
        id="case1",
        scenario_group_id="g1",
        sources=["s1", "s2"],
        question="Q",
        required="A",
        expected="answer",
    )
    pilot = dict(
        spec=spec, sources={"s1": {"version_id": "1"}, "s2": {"version_id": "2"}}, cases=[case]
    )
    records = [
        dict(
            model=name,
            teacher_model_revision=r.REVISIONS[name],
            generation_config=spec["generation_config"],
            seed=spec["seed"],
            pilot_sha256=p.digest(pilot),
            platform="kaggle_free",
            seconds=1,
            started_at="2026-12-22T00:00:00+00:00",
            ended_at="2026-12-22T00:00:02+00:00",
            hardware="fake",
            peak_vram_mb=1,
            runtime="fake",
            outputs=[output()],
        )
        for name in spec["teachers"]
    ]
    return pilot, records


def test_cases_are_disjoint_and_balanced(monkeypatch):
    def sources(config, keys):
        return {k: {"verbatim_text": "mock " + k} for k in keys}

    monkeypatch.setattr(p, "extract_sources", sources)
    pilot = p.prepare()
    assert p.prepare() == pilot
    assert len(pilot["cases"]) == 100
    assert len(pilot["sources"]) == 40
    assert len({c["scenario_group_id"] for c in pilot["cases"]}) == 20
    assert sum(c["expected"] == "answer" for c in pilot["cases"]) == 60
    assert sum(c["required"] == "AB" for c in pilot["cases"]) == 20
    assert not any("expected" in c["prompt"] for c in pilot["cases"])
    with p.SCENARIOS.open(encoding="utf8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    roots = p.read(p.CONFIG)["heldout_provisions"]
    for row in rows:
        for key in (row["first"], row["second"]):
            provision = p.DOCS[key[0]] + "_D" + key[1:].split("_")[0]
            assert provision not in roots


def test_missing_or_reserved_source_rejected(monkeypatch, tmp_path):
    corpus = tmp_path / "corpus"
    corpus.write_text('{"provision_id":"45-2019-QH14_D22_K1"}')
    import hashlib

    cfg = dict(
        heldout_provisions=["45-2019-QH14_D22"],
        corpus_sha256=hashlib.sha256(corpus.read_bytes()).hexdigest(),
    )
    p.freeze(tmp_path / "config", cfg)
    monkeypatch.setattr(p, "CONFIG", tmp_path / "config")
    monkeypatch.setattr(p, "CORPUS", corpus)
    with pytest.raises(ValueError, match="held-out"):
        p.extract_sources(p.read(p.SPEC), {"L22_1"})


@pytest.mark.parametrize(
    "raw",
    ["bad", "[]", '{"action":"answer","action":"answer","sources":"A","text":"x"}', '{"text":"x"}'],
)
def test_invalid_json_cannot_pass(raw):
    scores = r.evaluate(dict(expected="answer", required="A"), dict(output(), raw=raw), "11")
    assert not scores["overall"] and not scores["format"] and not scores["factual"]


def test_citation_existence_is_not_completeness_or_correctness():
    case = dict(expected="answer", required="AB")
    one = r.evaluate(case, output(), "11")
    assert one["citation"] and not one["evidence"] and not one["overall"]
    wrong = r.evaluate(case, output(refs="BA"), "01")
    assert wrong["evidence"] and not wrong["factual"] and not wrong["overall"]
    assert not r.evaluate(case, output(refs="AA"), "11")["citation"]
    assert not r.evaluate(case, dict(output(), truncated=True), "11")["overall"]


def test_refusal_and_clarification_not_interchangeable():
    case = dict(expected="clarify", required="")
    assert not r.evaluate(case, output("abstain", ""), "11")["clarify"]
    assert not r.evaluate(case, output("clarify", "A"), "11")["overall"]
    assert r.evaluate(case, output("clarify", ""), "11")["clarify"]


def test_locked_output_and_protocol():
    pilot, records = experiment()
    original = records[0]
    r.validate(pilot, original, original["model"])
    for change in (
        {"seed": 2},
        {"teacher_model_revision": "0" * 40},
        {"outputs": []},
        {"pilot_sha256": "other"},
        {"outputs": [dict(output(), id="x")]},
    ):
        with pytest.raises(ValueError):
            r.validate(pilot, dict(original, **change), original["model"])
    sheet = r.worksheet(pilot, records)
    review = dict(sheet_sha256=p.digest(sheet), reviewer="ai", marks={"0": "11", "1": "11"})
    r.validate_reviews(sheet, review)
    other = deepcopy(records)
    other[0]["outputs"][0]["raw"] = "changed"
    with pytest.raises(ValueError):
        r.validate_reviews(r.worksheet(pilot, other), review)
    with pytest.raises(ValueError):
        r.validate_reviews(sheet, dict(review, marks={"0": "11"}))
    report, arms = r.grade(pilot, records, sheet, review)
    assert not report["full_generation"] and not report["human_approved"]
    assert not arms[0][0]["eligible_for_training"]
    assert arms[0][0]["required_evidence_sets"] == [["1"]]
    assert report["second_minus_first"]["delta"] == 0


def test_no_answer_does_not_pass_citation_gate():
    assert not r.summarize([{"validation_scores": {"citation": None}}], {"citation": 1})[
        "citation"
    ]["passed"]


def test_frozen_files_are_idempotent(tmp_path):
    path = tmp_path / "a.json"
    p.freeze(path, {"x": 1})
    p.freeze(path, {"x": 1})
    with pytest.raises(ValueError):
        p.freeze(path, {"x": 2})


def test_colab_round_trip_and_missing_or_tampered_blocks():
    from src.training.teacher_colab import decode
    import base64
    import gzip
    import hashlib

    payload = {"records": [p.digest(i) for i in range(200)], "label": "thử nghiệm"}
    raw = json.dumps(payload, ensure_ascii=False).encode()
    encoded = base64.b64encode(gzip.compress(raw)).decode()
    blocks = [f"D26|1|{n}|{encoded[n:n+600]}|END" for n in range(0, len(encoded), 600)]
    end = f"D26|1|SHA|{hashlib.sha256(raw).hexdigest()}|END"
    stream = "\\n".join(["GPU ready", *blocks, end])
    assert decode(stream, 1) == payload
    for bad in (
        stream.replace(blocks[0], ""),
        stream.replace(end, ""),
        stream.replace(end, "D26|1|SHA|0000|END"),
        blocks[0] + stream,
    ):
        with pytest.raises(ValueError):
            decode(bad, 1)


def test_export_sends_only_unlabelled_questions_and_sources(monkeypatch, tmp_path):
    import ast

    monkeypatch.setattr(p, "ROOT", tmp_path)
    monkeypatch.setattr(
        p, "extract_sources", lambda config, keys: {k: {"verbatim_text": "test"} for k in keys}
    )
    p.export()
    tree = ast.parse((tmp_path / "colab.py").read_text(encoding="utf8"))
    spec = ast.literal_eval(tree.body[-1].value.args[0])
    assert len(spec["requests"]) == 100
    assert spec["platform"] == "colab"
    assert all(set(r) == {"id", "prompt"} for r in spec["requests"])
    assert not set(spec).intersection({"expected", "required", "minimum", "cases", "sources"})
    assert spec["pilot_sha256"] == p.digest(p.read(tmp_path / "locked.json"))


def test_shared_colab_balance_is_charged_once(tmp_path):
    from src.training.teacher_colab import account
    from src.utils.compute_logger import load_runs

    _, records = experiment()
    for record in records:
        record["platform"] = "colab"
    records[1].update(started_at="2026-12-22T00:00:03+00:00", ended_at="2026-12-22T00:00:05+00:00")
    ledger = tmp_path / "usage.csv"
    for _ in range(2):
        account(records, 199.73, 199.61, ledger)
    rows = load_runs(ledger)
    assert len(rows) == 1 and float(rows[0]["cu_used"]) == 0.12
    with pytest.raises(ValueError):
        account(records, 199.73, 199.59, ledger)


def test_diagnostics_never_repair_a_failed_format():
    assert r.format_issue(output()) == "valid"
    for item, reason in (
        (output(body="  "), "empty_text"),
        (dict(output(), raw="```json" + output()["raw"] + "```"), "markdown_fence"),
        (dict(output(), raw="answer"), "not_json"),
        (dict(output(), truncated=True), "truncated"),
        (output(action="other"), "invalid_schema"),
    ):
        assert r.format_issue(item) == reason and r.parse(item) is None


def test_interval_uses_groups_instead_of_treating_followups_as_independent():
    def entry(index, success):
        return dict(id=index, scenario_group_id=index // 5, validation_scores=dict(overall=success))

    left = [entry(i, i < 5) for i in range(10)]
    right = [entry(i, i >= 5) for i in range(10)]
    assert r.paired(left, right, 42) == dict(groups=2, delta=0, ci95=[-1, 1])
    with pytest.raises(ValueError):
        r.paired(left, right[::-1], 42)
