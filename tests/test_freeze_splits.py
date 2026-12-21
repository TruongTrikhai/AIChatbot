"""D18 controls. CI uses artificial records and only the public metadata of the real suite."""

import json
import stat

import pytest

from src.training import eval_data as data
from src.utils import freeze_splits as lock


def example():
    return dict(
        query_text="Fictional prompt",
        reference_answer="Fixture",
        annotator="codex_ai",
        reviewer="codex_ai",
        review_status="ai_reviewed",
        human_approved=False,
        pilot_only=False,
        disagreement_notes="Reviewed the source",
        review_log=dict(
            original_sha256="a" * 64,
            initial={
                "codex_ai": dict(status="OK", reason="Source checked"),
                "qwen2.5-7b-q4": dict(status="CHECK", reason="Check ambiguity"),
            },
            rechecks=[],
        ),
    )


def mock_files():
    files = {}
    entries = {}
    for name, size in data.SIZES.items():
        files[name] = b"".join(
            (json.dumps(dict(split=name, test=i)) + "\n").encode() for i in range(size)
        )
        entries[name] = dict(
            file=data.relative(name).as_posix(),
            rows=size,
            bytes=len(files[name]),
            purpose="final_only" if name in data.RELEASE else "development",
            sha256=data.digest(files[name]),
        )
    return files, dict(schema_version=1, dataset_version="v1", seed=12, splits=entries)


@pytest.fixture()
def snapshot(tmp_path, monkeypatch):
    root, public = tmp_path / "snapshot", tmp_path / "public"
    public.mkdir()
    lock.publish(*mock_files(), root, public)
    monkeypatch.setattr(data, "ROOT", root)
    monkeypatch.setattr(data, "PUBLIC", public)
    monkeypatch.setattr(lock, "ROOT", root)
    monkeypatch.setattr(lock, "PUBLIC", public)
    return root, public


def replace_copy(path, content):
    path.chmod(stat.S_IWRITE | stat.S_IREAD)
    path.write_bytes(content)
    path.chmod(stat.S_IREAD)


def test_dev_only_reads_its_own_file(snapshot, monkeypatch):
    root, public = snapshot
    observed = []
    read = data._read_locked

    def trace(path):
        observed.append(path)
        return read(path)

    monkeypatch.setattr(data, "_read_locked", trace)
    for name in data.DEVELOPMENT:
        rows = data.load_dev(name)
        assert len(rows) == data.SIZES[name] and all(r["split"] == name for r in rows)
    assert not any(root / "release" in p.parents for p in observed)
    assert data.verify_snapshot(root, public)["seed"] == 12


@pytest.mark.parametrize("name", [*data.RELEASE, "../release/blind_test", "DEV", "", None])
def test_reject_non_dev_names_before_any_disk_read(name, monkeypatch):
    monkeypatch.setattr(data, "_manifest", lambda *_: pytest.fail("Unexpected read"))
    with pytest.raises(ValueError, match="Development"):
        data.load_dev(name)


@pytest.mark.parametrize("name", data.SIZES)
def test_detect_same_length_rewrite_even_when_readonly(snapshot, name):
    root, public = snapshot
    target = root / data.relative(name)
    content = target.read_bytes()
    replace_copy(target, content.replace(b'"test": 0', b'"test": 9', 1))
    assert len(content) == target.stat().st_size
    with pytest.raises(ValueError, match="Snapshot mismatch"):
        data.verify_snapshot(root, public)
    if name in data.DEVELOPMENT:
        with pytest.raises(ValueError, match="Snapshot mismatch"):
            data.load_dev(name)


def test_no_overwrite_or_replay(snapshot, monkeypatch):
    root, public = snapshot
    before = (root / data.MANIFEST).read_bytes()
    monkeypatch.setattr(lock, "preflight", lambda: pytest.fail("No replay after freeze"))
    with pytest.raises(FileExistsError):
        lock.freeze()
    with pytest.raises(FileExistsError):
        lock.publish(*mock_files(), root, public)
    from src.utils import split_audit

    with pytest.raises(RuntimeError, match="replay closed"):
        split_audit.inputs()
    assert (root / data.MANIFEST).read_bytes() == before


def test_missing_and_unlocked_files_rejected(snapshot):
    root, public = snapshot
    target = root / data.relative("release_adversarial")
    target.chmod(stat.S_IREAD | stat.S_IWRITE)
    with pytest.raises(ValueError, match="writable"):
        data.verify_snapshot(root, public)
    target.rename(root / "moved.jsonl")
    with pytest.raises(ValueError, match="missing"):
        data.verify_snapshot(root, public)


def test_local_rehash_cannot_replace_published_manifest(snapshot):
    root, public = snapshot
    target = root / data.relative("blind_test")
    new_content = target.read_bytes()[::-1]
    replace_copy(target, new_content)
    m = data.checked_manifest(public)
    m["splits"]["blind_test"]["sha256"] = data.digest(new_content)
    replace_copy(root / data.MANIFEST, data.canonical(m))
    with pytest.raises(ValueError, match="manifests differ"):
        data.verify_snapshot(root, public)


def test_corrupt_public_manifest_or_policy_rejected(snapshot):
    root, public = snapshot
    m = data.checked_manifest(public)
    m["splits"]["dev"]["file"] = "release/blind_test.jsonl"
    content = data.canonical(m)
    (public / data.MANIFEST).write_bytes(content)
    with pytest.raises(ValueError, match="checksum"):
        data.verify_snapshot(root, public)
    (public / data.PIN).write_bytes(data.pin(content))
    with pytest.raises(ValueError, match="metadata"):
        data.verify_snapshot(root, public)


def test_invalid_staging_data_never_published(tmp_path):
    files, m = mock_files()
    files["dev"] += b"\n"
    with pytest.raises(ValueError, match="Snapshot mismatch"):
        lock.publish(files, m, tmp_path / "suite", tmp_path)
    assert not (tmp_path / "suite").exists()
    assert not (tmp_path / data.PIN).exists()


def test_training_artifacts_block_initial_freeze(tmp_path):
    (tmp_path / ".gitkeep").touch()
    lock.require_empty_training(tmp_path)
    (tmp_path / "early").mkdir()
    (tmp_path / "early" / "all.jsonl").touch()
    with pytest.raises(ValueError, match="Training artifacts"):
        lock.require_empty_training(tmp_path)


@pytest.mark.parametrize(
    "update",
    [
        dict(human_approved=True),
        dict(review_status="draft"),
        dict(pilot_only=True),
        dict(reviewer=""),
        dict(annotator=""),
        dict(disagreement_notes=" "),
    ],
)
def test_incomplete_provenance_fails_closed(update):
    with pytest.raises(ValueError):
        lock.provenance([{**example(), **update}])


def test_no_unresolved_rechecks_or_unanimous_flags():
    row = example()
    assert lock.provenance([row])["flagged_with_disposition_without_inline_recheck"] == 1
    log = row["review_log"]
    log["initial"]["codex_ai"]["status"] = "CHECK"
    with pytest.raises(ValueError, match="disagreement"):
        lock.provenance([row])
    log["rechecks"].append(dict(status="CHECK", model="codex_ai", reason="Still open"))
    with pytest.raises(ValueError, match="recheck"):
        lock.provenance([row])
    log["rechecks"][-1]["status"] = "OK"
    report = lock.provenance([row])
    assert report["with_recheck"] == 1 and report["human_approved"] == 0


def test_published_v1_pin_and_aggregate_provenance():
    from src.utils.check_holdout import CONFIG
    from src.ingestion.publish_corpus import DIGEST

    manifest = data.checked_manifest()
    assert data.digest(data.canonical(manifest)) == (
        "97e4213714740b36466efdd2ae52b7ab32f30cd4889dc0f876d3b2749b045222"
    )
    assert manifest["source"]["corpus_sha256"] == DIGEST
    config = json.loads(CONFIG.read_bytes())
    assert manifest["source"]["holdout_config_sha256"] == data.digest(data.canonical(config))
    assert manifest["seed"] == 20261217 and data.SIZES == config["split_sizes"]
    assert manifest["review"]["total"] == sum(data.SIZES.values())
    for field in (
        "human_approved",
        "initially_flagged",
        "with_recheck",
        "flagged_with_disposition_without_inline_recheck",
    ):
        assert manifest["review"][field] == sum(
            x["review"][field] for x in manifest["splits"].values()
        )
    assert manifest["review"]["human_approved"] == 0
    assert manifest["groups"]["scenarios"] == sum(
        x["scenario_groups"] for x in manifest["splits"].values()
    )


def test_before_training_detects_input_drift(tmp_path, monkeypatch):
    from src.ingestion import corpus
    from src.utils import check_holdout

    policy = tmp_path / "policy.json"
    source = tmp_path / "corpus.jsonl"
    policy.write_bytes(b'{"v":1}')
    source.write_bytes(b"fixture\n")
    meta = dict(
        source=dict(
            holdout_config_sha256=data.digest(data.canonical({"v": 1})),
            corpus_sha256=data.digest(source.read_bytes()),
        )
    )
    monkeypatch.setattr(lock, "verify_snapshot", lambda: meta)
    monkeypatch.setattr(corpus, "CORPUS", source)
    monkeypatch.setattr(check_holdout, "CONFIG", policy)
    assert lock.verify_inputs() == meta
    source.write_bytes(b"changed\n")
    with pytest.raises(ValueError, match="Training inputs"):
        lock.verify_inputs()
    source.write_bytes(b"fixture\n")
    policy.write_bytes(b'{"v":2}')
    with pytest.raises(ValueError, match="Training inputs"):
        lock.verify_inputs()
