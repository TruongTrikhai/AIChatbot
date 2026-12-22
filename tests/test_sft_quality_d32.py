import json
from pathlib import Path

import pytest

from src.training import sft_quality_d32 as quality
from src.training import sft_teacher_d32 as teacher
from src.training import dev_generate as gen


def example(i, blocked=False):
    return dict(
        sample_id=str(i),
        scenario_group_id=f"s{i}",
        paraphrase_family_id=f"p{i}",
        template_group=f"t{i}",
        messages=[{}, dict(content=json.dumps(dict(cau_hoi=f"Q{i}")))],
        source_version_ids=[f"doc_D{i}_K1_v1"],
        expected_action="answer",
        failures=["duplicate_screen"] if blocked else [],
        training_allowed=False,
        validation_scores=dict(duplicate_screen=not blocked),
        disposition="quarantine" if blocked else "await_review",
        review_status="pending_human",
        duplicate_flags=["d17_cosine"] if blocked else [],
    )


def test_rehearsal_protects_transitive_groups_and_excludes_holds():
    rows = [example(i, blocked=i == 2) for i in range(8)]
    rows[2]["scenario_group_id"] = rows[1]["scenario_group_id"]
    rows[3]["template_group"] = rows[2]["template_group"]
    rows[4]["source_version_ids"] = ["doc_D3_K2_v3"]
    rows[5]["paraphrase_family_id"] = rows[4]["paraphrase_family_id"]
    plan = quality.preview(rows)
    assert plan == quality.preview(rows)
    assert plan["preview_only"] and not plan["training_allowed"]
    parts = [set(v["ids"]) for v in plan["parts"].values()]
    assert parts[0].isdisjoint(parts[1])
    assert set.union(*parts) == set("0134567")
    assert any(set("1345") <= p for p in parts)


@pytest.mark.parametrize(
    "change",
    [
        dict(training_allowed=True),
        dict(review_status="approved"),
        dict(duplicate_flags=["d17_cosine"]),
        dict(validation_scores={"nli": False}),
    ],
)
def test_cannot_silently_promote_review_items(change):
    with pytest.raises(ValueError, match="status"):
        quality.preview([example(0) | change, example(1)])


def test_no_valid_split_for_one_family():
    with pytest.raises(ValueError, match="disjoint"):
        quality.preview([example(0), example(1) | {"template_group": "t0"}])


def test_ai_pair_review_is_bound_to_content_and_order():
    pairs = [dict(i=0, j=1)]
    rating = dict(marks="P", pairs_sha256=quality.digest([[0, 1, "a", "b"]]))
    assert quality.pair_review(pairs, ["a", "b"], rating)[0]["review"] == "P"
    with pytest.raises(ValueError, match="Pairs"):
        quality.pair_review(pairs, ["b", "a"], rating)
    with pytest.raises(ValueError, match="Incomplete"):
        quality.pair_review(pairs, ["a", "b"], rating | {"marks": ""})


def test_teacher_receives_prompt_without_reference_or_action():
    case = dict(id="1", prompt="content", expected="answer", reference="secret")
    request = teacher.requests(dict(cases=[case]))[0]
    assert request == dict(id="1", prompt="content")
    assert teacher.render(request)[1] == dict(role="user", content="content")


def test_teacher_rejects_changed_or_missing_completion(tmp_path, monkeypatch):
    monkeypatch.setattr(teacher, "LOCAL", tmp_path)
    monkeypatch.setattr(teacher, "ROOT", tmp_path)
    cfg = dict(context=500, max_new_tokens=150)
    pilot = dict(spec=dict(generation_config=cfg), cases=[dict(id="1", prompt="q")])
    teacher.freeze(tmp_path / "protocol.json", pilot)
    items = teacher.requests(pilot)
    teacher.freeze(tmp_path / "run.json", dict(protocol=cfg, payload_sha256=gen.fingerprint(items)))
    with pytest.raises(ValueError, match="Missing"):
        teacher.predictions(pilot)
    teacher.freeze(
        tmp_path / "000.json",
        dict(
            index=0,
            input_sha256="changed",
            truncated=False,
            prompt_tokens=20,
            output_tokens=10,
            text="result",
        ),
    )
    with pytest.raises(ValueError, match="Invalid"):
        teacher.predictions(pilot)


def test_d19_protocol_unchanged(monkeypatch, tmp_path):
    def capture(records, folder, model_dir, files, hashes, config, render):
        assert hashes == gen.HASHES and len(files) == 2
        assert config == gen.protocol(retrieval="E6")
        assert render(records[0]) == gen.messages(records[0])

    monkeypatch.setattr(gen, "run_local", capture)
    gen.generate([dict(test=1)], tmp_path, retrieval="E6")


def test_review_html_escapes_packet(tmp_path, monkeypatch):
    monkeypatch.setattr(quality, "ROOT", tmp_path)
    quality.render_review(dict(rows=["</script><script>bad()"]))
    assert "</script><script>bad()" not in (tmp_path / "review.html").read_text("utf8")


def test_published_data_quality_report():
    q = quality.read(Path("docs/data_quality_d32.json"))
    assert q["audit"]["review_sha256"] == quality.digest(quality.read(quality.RATING))
    assert q["source_sha256"] == quality.read(Path("docs/sft_pilot_d31.json"))["pilot_sha256"]
    assert q["teacher"]["threshold"] == quality.read(Path("configs/teacher_pilot.json"))["minimum"]
    assert q["teacher"]["config"]["weights"] == teacher.WEIGHTS
    assert q["teacher"]["n"] == sum(v["n"] for v in q["teacher"]["by_kind"].values())
    assert not any(
        q[k]
        for k in ("full_generation", "training_allowed", "hf_upload", "human_approved", "cu_used")
    )
    assert not q["teacher"]["all_metrics_passed"]
    assert sum(q["audit"]["failure_sets"].values()) == q["pilot"]["n"]
    assert (
        sum(p["n"] for p in q["split_preview"]["parts"].values())
        == q["pilot"]["disposition"]["await_review"]
    )
    assert q["split_preview"]["shared_keys"] == 0
    assert not any(
        k in json.dumps(q) for k in ('"messages"', '"query_text"', '"sample_id"', '"ids"')
    )


@pytest.mark.skipif(not (quality.ROOT / "quality.json").exists(), reason="Private pilot omitted")
def test_frozen_local_report():
    report = quality.read(quality.ROOT / "quality.json")
    assert report == quality.read(Path("docs/data_quality_d32.json"))
    raw = quality.checked(quality.ROOT / "revised_drafts.jsonl", report["revised_sha256"])
    rows = list(map(json.loads, raw.splitlines()))
    assert quality.preview(rows) == quality.read(quality.ROOT / "split_preview.json")
    assert set(r["sample_id"] for r in quality.review_packet(rows)) == {
        r["sample_id"] for r in rows
    }
    assert all(set(r["supporting_version_ids"]) <= set(r["source_version_ids"]) for r in rows)
    assert sum(bool(r["supporting_version_ids"]) for r in rows) == 2
    assert all(r["validation_scores"]["graph"] for r in rows if r["supporting_version_ids"])
