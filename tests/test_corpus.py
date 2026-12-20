"""Synthetic v1 fixtures. CI needs neither private files nor a Hub account."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import json

import pytest

from src.ingestion import corpus as c
from src.ingestion import publish_corpus as release


def chunk(text):
    return dict(
        chunk_id="a",
        embedding_text="[Doc]\n" + text,
        verbatim_text=text,
        content_hash=c.sha256(text.encode()),
    )


def test_deterministic_nfc_preserves_source_and_offsets(tmp_path):
    raw = chunk("Viê\u0323t Nam")
    row = c.prepare(raw)
    assert row["embedding_text"] == "[Doc]\nViệt Nam"
    assert row["embedding_hash"] == c.sha256("[Doc]\nViệt Nam".encode())
    assert row["verbatim_text"] == raw["verbatim_text"] != "Việt Nam"
    assert row["content_hash"] == raw["content_hash"]
    out = tmp_path / "corpus.jsonl"
    c.freeze(out, c.serialize([row]))
    c.freeze(out, c.serialize([dict(reversed(list(row.items())))]))
    with pytest.raises(ValueError):
        c.freeze(out, b"changed")
    assert out.read_bytes().endswith(b"}\n")
    assert json.loads(out.read_bytes()) == row


@pytest.mark.parametrize("text", ["�", "á»", "\ue002", "\x00", "\u200b", "  "])
def test_quarantine_invalid_text(text):
    with pytest.raises(ValueError):
        c.prepare(chunk(text))


@pytest.mark.parametrize("field", ["content_hash", "embedding_text", "verbatim_text"])
def test_corruption(field):
    row = chunk("abc")
    row[field] += "x"
    with pytest.raises(ValueError):
        c.prepare(row)


def test_manifest_line_endings_only(tmp_path):
    path = tmp_path / "manifest.yaml"
    digest = c.sha256(b"key: value\r\n")
    for value in [b"key: value\r\n", b"key: value\n"]:
        path.write_bytes(value)
        c.verify_manifest(path, digest)
    path.write_bytes(b"key: other\n")
    with pytest.raises(ValueError):
        c.verify_manifest(path, digest)


def test_nearest_rank_counts_without_truncation():
    stats = c.stats([513, *range(1, 100)])
    assert (stats["p50"], stats["p95"], stats["p99"], stats["max"], stats["over_512"]) == (
        50,
        95,
        99,
        513,
        1,
    )


def evidence():
    return dict(
        expected_action="answer",
        evidence_cardinality="single",
        required_evidence_sets=[["a"], ["b", "c"]],
        supporting_version_ids=["d"],
        applicable_date="2026-01-01",
    )


def test_all_alternatives_support_and_end_exclusive():
    nodes = {k: dict(valid_from="2026-01-01", valid_to="2026-02-01") for k in "abcd"}
    c.check_evidence([evidence()], nodes)
    for vid in nodes:
        with pytest.raises(ValueError):
            c.check_evidence([evidence()], {k: v for k, v in nodes.items() if k != vid})
        with pytest.raises(ValueError):
            c.check_evidence(
                [evidence()], {**nodes, vid: dict(valid_from="2025-01-01", valid_to="2026-01-01")}
            )
    with pytest.raises(ValueError):
        c.check_evidence(
            [dict(evidence(), event_start="2026-01-15", event_end="2026-02-01")], nodes
        )


@pytest.mark.parametrize(
    "change",
    [
        dict(required_evidence_sets=[[]]),
        dict(required_evidence_sets=[["a"], ["a", "b"]]),
        dict(required_evidence_sets=[["a"], ["a"]]),
        dict(supporting_version_ids=["a"]),
        dict(expected_action="clarify"),
        dict(evidence_cardinality="multi"),
    ],
)
def test_reject_invalid_evidence(change):
    with pytest.raises(ValueError):
        c.check_evidence(
            [dict(evidence(), **change)],
            {k: dict(valid_from="2025-01-01", valid_to=None) for k in "abcd"},
        )


def repo(private=True, name="user/vn-labor-corpus-v1", files=(), sha="base"):
    return SimpleNamespace(
        id=name, private=private, sha=sha, siblings=[SimpleNamespace(rfilename=f) for f in files]
    )


@pytest.mark.parametrize(
    "info",
    [
        repo(False),
        repo(None),
        repo(name="other/dataset"),
        repo(files=["labels.jsonl"]),
        repo(sha=""),
    ],
)
def test_refuse_unsafe_destination(info):
    with pytest.raises(ValueError):
        release.verify_repo(
            info, "user/vn-labor-corpus-v1", {"corpus_v1.jsonl", "corpus_v1.sha256"}
        )


def test_upload_only_pinned_bytes_and_detect_bad_download(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = b"example\n"
    digest = c.sha256(data)
    monkeypatch.setattr(release, "DIGEST", digest)
    c.freeze(c.CORPUS, data)
    c.freeze(c.CHECKSUM, f"{digest}  {c.CORPUS.name}\n".encode())
    c.freeze(c.ROOT / "labels.jsonl", b"private")
    api = Mock()
    api.whoami.return_value = {"name": "user"}
    uploaded = repo(files=[c.CORPUS.name, c.CHECKSUM.name], sha="new")
    api.dataset_info.side_effect = [repo(), uploaded, uploaded, uploaded]
    api.create_commit.return_value.oid = "new"
    monkeypatch.setattr(release, "download", lambda *args: b"wrong")
    with pytest.raises(ValueError, match="verification"):
        release.publish(api, dict)
    assert not Path("outputs/day10/receipt.json").exists()
    args = api.create_commit.call_args.kwargs
    assert args["parent_commit"] == "base"
    assert [op["path_in_repo"] for op in args["operations"]] == [c.CORPUS.name, c.CHECKSUM.name]
    monkeypatch.setattr(release, "download", lambda _, rev, name: (c.ROOT / name).read_bytes())
    assert release.publish(api, dict)["revision"] == "new"
    api.create_commit.assert_called_once()


def test_guideline_example():
    text = Path("docs/annotation_guideline.md").read_text("utf8")
    row = json.loads(text.split("\x60\x60\x60json")[1].split("\x60\x60\x60")[0])
    ids = ["45-2019-QH14_D35_K1_v1", "45-2019-QH14_D35_K1_db_v1"]
    assert row["required_evidence_sets"] == [ids]
    assert not row["human_approved"] and row["sample_id"].startswith("EXAMPLE-")
    c.check_evidence(
        [row],
        {
            v: dict(valid_from="2021-01-01", valid_to=None)
            for v in ids + row["supporting_version_ids"]
        },
    )
