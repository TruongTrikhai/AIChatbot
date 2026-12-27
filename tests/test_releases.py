from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest
from qdrant_client import QdrantClient, models

from src.ingestion import releases as rel
from src.rag import bm25

RULE = "45-2019-QH14_D98_K1_v1"


def build(folder, text):
    """Five small stores for one clause with this text."""
    folder.mkdir(parents=True)
    row = dict(
        chunk_id=RULE + "_c01", version_id=RULE, verbatim_text=text, embedding_text=text,
        content_hash=sha256(text.encode()).hexdigest(), valid_from="2021-01-01", valid_to=None,
    )
    corpus = folder / "corpus.jsonl"
    corpus.write_text(json.dumps(row, ensure_ascii=False) + "\n", "utf8", newline="\n")
    digest = sha256(corpus.read_bytes()).hexdigest()
    index = bm25.build([row], "whitespace", digest, folder / "bm25")
    with closing(QdrantClient(path=str(folder / "dense"))) as client:
        client.create_collection("laws", vectors_config=models.VectorParams(size=2, distance=models.Distance.COSINE))
        payload = dict(chunk_id=row["chunk_id"], content_hash=row["content_hash"])
        client.upsert("laws", [models.PointStruct(id=1, vector=[1.0, 0.0], payload=payload)])
    (folder / "graph.json").write_text(json.dumps(dict(nodes={RULE: {}}, adjacency={})), "utf8")
    (folder / "rules.json").write_text(json.dumps(dict(overtime=dict(legal_basis_ids=[RULE]))), "utf8")
    return {"corpus.jsonl": corpus, "bm25.sqlite": index} | {
        n: folder / n for n in ("dense", "graph.json", "rules.json")
    }


@pytest.fixture()
def store(tmp_path):
    releases = rel.Releases(tmp_path / "releases")
    old, new = build(tmp_path / "a", "Ít nhất bằng 150%."), build(tmp_path / "b", "Ít nhất bằng 160%.")
    releases.stage("v1", old, reviewed_by="test")
    releases.promote("v1", lambda folder: True)
    return releases, old, new


def text(folder):
    return json.loads((folder / "corpus.jsonl").read_text("utf8"))["verbatim_text"]


def test_one_update_and_one_rollback(store):
    releases, _, new = store
    loads = []
    reader = rel.Reader(releases, lambda folder: loads.append(folder.name) or text(folder))
    assert "150%" in reader.get() and "150%" in reader.get()
    releases.stage("v2", new, reviewed_by="test")
    assert "150%" in reader.get()  # Staging changes nothing for users.
    releases.promote("v2", lambda folder: "160%" in text(folder))
    assert "160%" in reader.get() and releases.state() == dict(current="v2", history=["v1"])
    assert releases.rollback() == "v1"
    assert "150%" in reader.get() and loads == ["v1", "v2", "v1"]
    with pytest.raises(ValueError, match="No earlier"):
        releases.rollback()


def test_a_failed_regression_keeps_the_active_release(store):
    releases, _, new = store
    releases.stage("v2", new, reviewed_by="test")
    before = releases.pointer.read_bytes()
    for regression in (lambda folder: False, lambda folder: None):
        with pytest.raises(ValueError, match="Regression"):
            releases.promote("v2", regression)
    with pytest.raises(ZeroDivisionError):
        releases.promote("v2", lambda folder: 1 / 0)
    assert releases.pointer.read_bytes() == before


@pytest.mark.parametrize("name", rel.STORES)
def test_no_store_can_move_alone(store, tmp_path, name):
    releases, old, new = store
    releases.stage("mixed", old | {name: new[name]}, reviewed_by="test")
    if name in ("graph.json", "rules.json"):  # These two are the same in both, so break them.
        path = tmp_path / name
        path.write_text(json.dumps(dict(nodes={}) if name == "graph.json" else dict(x=dict(legal_basis_ids=["gone"]))))
        releases.stage("broken", old | {name: path}, reviewed_by="test")
    with pytest.raises(ValueError, match="do not match"):
        releases.promote("broken" if name in ("graph.json", "rules.json") else "mixed", lambda folder: True)
    assert releases.state()["current"] == "v1"


def test_changed_files_are_not_activated_or_read(store):
    releases, _, new = store
    folder = releases.stage("v2", new, reviewed_by="test")
    releases.promote("v2", lambda f: True)
    (folder / "graph.json").write_text("{}")
    with pytest.raises(ValueError, match="Changed"):
        releases.current()
    assert releases.rollback() == "v1" and releases.current().name == "v1"
    with pytest.raises(ValueError, match="Changed"):
        releases.promote("v2", lambda f: True)


def test_an_interrupted_switch_leaves_the_old_release(store, monkeypatch):
    releases, _, new = store
    releases.stage("v2", new, reviewed_by="test")

    def stop(*_):
        raise OSError("power")

    monkeypatch.setattr(rel.os, "replace", stop)
    with pytest.raises(OSError):
        releases.promote("v2", lambda f: True)
    assert releases.state()["current"] == "v1" and "150%" in text(releases.current())


def test_a_release_needs_every_store_a_reviewer_and_a_safe_name(store, tmp_path):
    releases, old, _ = store
    for name, sources, who in (("x", {k: old[k] for k in list(old)[:4]}, "a"), ("x", old, " "), ("../x", old, "a")):
        with pytest.raises(ValueError):
            releases.stage(name, sources, reviewed_by=who)
    with pytest.raises(FileExistsError):
        releases.stage("v1", old, reviewed_by="a")
    assert not Path(tmp_path / "x").exists()
    shutil.rmtree(tmp_path / "a")
    assert "150%" in text(releases.current())  # A release does not depend on its sources.
