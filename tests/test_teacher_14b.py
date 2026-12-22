"""Offline tests for the paired teacher trial. No GPU or corpus required."""

from collections import Counter

import pytest

from src.training import teacher_14b as t
from src.utils.compute_logger import COMPUTE_CSV_COLUMNS


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.setattr(t.d31, "environment", lambda: ({x: x for x in range(40)}, None, None))
    monkeypatch.setattr(t, "active", lambda chunk, day: True)

    def sources(spec, keys):
        return {
            key: dict(
                version_id=key,
                chunk_id=i,
                valid_from="2021-01-01",
                valid_to=None,
                verbatim_text="Đoạn mô phỏng " + key,
            )
            for i, key in enumerate(sorted(keys))
        }

    monkeypatch.setattr(t.base, "extract_sources", sources)
    return t.prepare("nf4")


def test_fixed_groups(pilot):
    assert t.prepare("nf4") == pilot
    cases = pilot["cases"]
    assert len({c["id"] for c in cases}) == len(cases) == 100
    assert len(pilot["sources"]) == 40
    assert Counter(c["expected"] for c in cases) == {"answer": 60, "abstain": 20, "clarify": 20}
    assert Counter(len(c["required"]) for c in cases) == {1: 40, 2: 20, 0: 40}
    rows = t.groups(t.TABLE)
    for c in cases:
        if c["kind"] in ("one", "two"):
            idx = int(c["scenario_group_id"].split("-")[-1]) - 1
            ref = rows[idx]["first" if c["kind"] == "one" else "second"]
            assert c["sources"]["AB".index(c["required"])] == ref
    assert set(Counter(c["scenario_group_id"] for c in cases).values()) == {5}
    assert len({c["scenario_group_id"] for c in cases}) == 20
    assert pilot["spec"]["generation_config"]["precision"] == "nf4"
    assert t.prepare("bf16")["cases"] == cases


def test_only_public_requests(pilot):
    payload = t.payload(pilot)
    assert set(payload) == {
        "platform",
        "pilot_sha256",
        "requests",
        "system",
        "version",
        "revisions",
        "seed",
        "generation_config",
        "teachers",
    }
    assert all(set(r) == {"id", "prompt"} for r in payload["requests"])
    for c in pilot["cases"]:
        c.update(required="fake", kind="fake", expected="fake", reference="private")
    assert payload["requests"] == t.payload(pilot)["requests"]
    assert payload["pilot_sha256"] != t.payload(pilot)["pilot_sha256"]


def test_reused_article_or_inactive_is_rejected(pilot, monkeypatch):
    monkeypatch.setattr(t, "active", lambda *args: False)
    with pytest.raises(ValueError, match="Inactive"):
        t.prepare("bf16")
    monkeypatch.setattr(t, "TABLE", t.base.SCENARIOS)
    with pytest.raises(ValueError, match="paired articles"):
        t.prepare("nf4")
    with pytest.raises(ValueError, match="precision"):
        t.prepare("int8")


def records(pilot):
    return [
        dict(
            model=name,
            teacher_model_revision=t.teacher_worker.REVISIONS[name],
            generation_config=pilot["spec"]["generation_config"],
            seconds=1.5,
            seed=pilot["spec"]["seed"],
            hardware="mock",
            runtime="test",
            request_sha256=t.digest(t.payload(pilot)),
            pilot_sha256=t.digest(pilot),
            platform="colab",
            peak_vram_mb=70,
            started_at=f"2026-12-22T00:00:0{i*3}+00:00",
            ended_at=f"2026-12-22T00:00:0{i*3+2}+00:00",
            outputs=[
                dict(id=c["id"], prompt_tokens=30, output_tokens=4, raw="{}", truncated=False)
                for c in pilot["cases"]
            ],
        )
        for i, name in enumerate(t.MODELS)
    ]


def test_import_locks_inputs_and_results(tmp_path, monkeypatch, pilot):
    monkeypatch.setattr(t, "ROOT", tmp_path)
    files = {"locked.json": pilot, "requests.json": t.payload(pilot)}
    pair = records(pilot)
    files.update({f"teacher_{i}.json": r for i, r in enumerate(pair)})
    full = {tmp_path / "nf4" / k: v for k, v in files.items()}
    original = t.read
    monkeypatch.setattr(t, "read", lambda path: full[path] if path in full else original(path))
    assert t.load("nf4") == (pilot, pair)
    for field, value in [
        ("request_sha256", "wrong"),
        ("teacher_model_revision", "0" * 40),
        ("runtime", "other"),
        ("hardware", "other"),
        ("seconds", float("nan")),
        ("platform", "local_gpu"),
        ("started_at", pair[0]["started_at"]),
    ]:
        with monkeypatch.context() as mp:
            mp.setitem(pair[1], field, value)
            with pytest.raises(ValueError):
                t.load("nf4")
    pair[1]["outputs"][0]["output_tokens"] = 193
    with pytest.raises(ValueError, match="Invalid generation"):
        t.load("nf4")
    pair[1]["outputs"].pop()
    with pytest.raises(ValueError):
        t.load("nf4")


def test_charge_once(pilot, tmp_path):
    ledger = tmp_path / "log.csv"
    ledger.write_text(",".join(COMPUTE_CSV_COLUMNS) + "\n")
    pair = records(pilot)
    first = t.account(pair, [199.58, 199.41], ledger)
    assert first == t.account(pair, [199.58, 199.41], ledger)
    assert first["cu_used"] == 0.17 and len(t.load_runs(ledger)) == 1
    with pytest.raises(ValueError, match="Different charge"):
        t.account(pair, [199.58, 199.42], ledger)


def test_anonymous_review_and_scoring(pilot, tmp_path, monkeypatch):
    import json

    pair = records(pilot)
    for record in pair:
        for case, row in zip(pilot["cases"], record["outputs"], strict=True):
            row["raw"] = json.dumps(
                dict(
                    action=case["expected"], sources=case["required"], text="<script>bad()</script>"
                )
            )
    pair[0]["outputs"][0]["truncated"] = True
    sheet = t.review.worksheet(pilot, pair)
    packet = t.review_packet(pilot, sheet)
    assert len(packet["groups"]) == 20
    assert all(
        k not in json.dumps(packet) for k in t.MODELS + ["expected", "required", "teacher_model"]
    )
    with pytest.raises(ValueError, match="Incomplete pairs"):
        t.review_packet(pilot, dict(items=sheet["items"][1:]))
    monkeypatch.setattr(t, "ROOT", tmp_path)
    monkeypatch.setattr(t, "load", lambda precision: (pilot, pair))
    monkeypatch.setattr(t, "account", lambda records, balances: dict(cu_used=0))
    t.score("nf4", None)
    folder = tmp_path / "nf4"
    assert t.read(folder / "review.json") == packet
    marks = {str(i): "11" for i, item in enumerate(sheet["items"]) if item["response"]}
    review = dict(reviewer="codex_ai", marks=marks, sheet_sha256=t.digest(sheet))
    t.freeze(folder / "marks.json", review)
    t.score("nf4", [100, 100])
    html = (folder / "comparison.html").read_text(encoding="utf8")
    assert html.count("<details>") == 100 and html.count("<article>") == 200
    assert "<script>" not in html and "&lt;script&gt;bad()" in html
    report = t.read(folder / "report.json")
    assert report["paired_counts"] == {"both": 99, "only_14b": 1}
    assert report["results"][t.MODELS[1]]["evidence_counts"] == {"exact": 60}
    assert not report["teacher_selected"] and not report["training_allowed"]
    assert not any(
        row["eligible_for_training"] for arm in t.read(folder / "scored.json") for row in arm
    )
    idx = next(
        i
        for i, item in enumerate(sheet["items"])
        if item["question"] == pilot["cases"][1]["question"]
    )
    marks[str(idx)] = "01"
    (folder / "marks.json").write_text(json.dumps(review))
    with pytest.raises(ValueError, match="Conflicting marks"):
        t.score("nf4", [100, 100])


def test_d26_script_ignores_local_requests(tmp_path, monkeypatch, pilot):
    monkeypatch.setattr(t.base, "ROOT", tmp_path)
    monkeypatch.setattr(t.base, "prepare", lambda: pilot)
    t.base.export()
    for path in (tmp_path / "colab.py", tmp_path / "kernel/pilot.py"):
        code = path.read_text(encoding="utf8")
        assert "requests.json" not in code
        assert code.count("\nmain(") == 1


def test_date_and_citation_variants(pilot):
    prompt = next(c["prompt"] for c in pilot["cases"] if "30/06/2025" in c["question"])
    inactive = prompt.replace("2021-01-01", "2025-07-01")
    obj = dict(action="answer", sources="A", text="Nội dung thử nghiệm.")
    assert t.variants(inactive, None) == (None, None)
    first, last = t.variants(inactive, obj)
    assert first == last and first["action"] == "abstain" and "30/06/2025" in first["text"]
    assert t.variants(prompt, obj)[0] == obj
    prompt = "Ngày hỏi 22/12/2026\nA (hiệu lực từ 2025-01-01, đến trước chưa xác định). Người viết báo lên xe.\nB (hiệu lực từ 2025-01-01, đến trước chưa xác định). Học sinh tiểu học trong lớp nhận sách mới.\nCâu hỏi: Học sinh tiểu học trong lớp nhận gì?"
    first, last = t.variants(prompt, obj)
    assert first == obj and last == obj | dict(sources="B")


def test_published_pair_matches_protocol_and_ledger():
    from pathlib import Path

    report = t.read(Path("docs/teacher_14b.json"))
    assert report["teachers"] == t.MODELS
    assert report["thresholds"] == t.read(t.base.SPEC)["minimum"]
    assert report["worker_sha256"] == t.digest(
        Path(t.teacher_worker.__file__).read_text(encoding="utf8")
    )
    assert report["rubric_sha256"] == t.digest(
        Path("docs/teacher_14b_rubric.md").read_text(encoding="utf8")
    )
    assert report["table_sha256"] == t.digest(t.groups(t.TABLE))
    assert report["system_sha256"] == t.digest(t.SYSTEM)
    assert report["reviewer"] == "codex_ai" and report["human_approved"] == 0
    assert not any(
        report[k]
        for k in (
            "teacher_selected",
            "training_allowed",
            "full_generation",
            "gate_b_open",
            "training_started",
        )
    )
    counts = report["paired_counts"]
    assert sum(counts.values()) == 100
    for name, bucket in zip(t.MODELS, ("only_4b", "only_14b"), strict=True):
        arm = report["results"][name]
        metrics = arm["metrics"]
        assert arm["resources"]["model_revision"] == name + "@" + t.teacher_worker.REVISIONS[name]
        assert arm["resources"]["hardware"] == "Tesla T4"
        assert metrics["overall"]["correct"] == counts.get("both", 0) + counts.get(bucket, 0)
        assert metrics["evidence"]["correct"] == arm["evidence_counts"]["exact"]
        assert sum(arm["evidence_counts"].values()) == 60
        assert arm["abstention"]["inactive_total"] == 4
        assert arm["abstention"]["missing_rule_total"] == 16
        assert set(arm["failed"]) == {k for k, v in metrics.items() if not v["passed"]}
        passed = metrics["overall"]["correct"]
        for step in ("date_only", "date_and_refs"):
            current = arm["ablation"][step]
            changes = current["from_previous"]
            passed += changes.get("fixed", 0) - changes.get("broken", 0)
            assert current["metrics"]["overall"]["correct"] == passed
            assert current["metrics"]["overall"]["n"] == 100
    assert report["second_minus_first"]["groups"] == 20
    assert report["second_minus_first"]["delta"] == pytest.approx(
        (counts.get("only_14b", 0) - counts.get("only_4b", 0)) / 100
    )
    bill = report["charge"]
    (entry,) = [row for row in t.load_runs() if row["run_id"] == bill["run_id"]]
    assert entry["stage"] == "pilot"
    assert float(entry["cu_used"]) == bill["cu_used"]
