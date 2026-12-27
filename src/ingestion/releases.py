"""Day 41. Switch the five stores together, or not at all.

A release is one folder with the corpus, the BM25 index, the dense index, the reference graph
and the calculator rules, plus the hash of every file. `current.json` names the active release
and is replaced in one step, so a reader sees the old release or the new one, never a mix.
Nothing here decides whether a legal change is right: `stage` only accepts reviewed files.
"""

from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3

from filelock import FileLock

from src.ingestion.crawler import sha256

STORES = ("corpus.jsonl", "bm25.sqlite", "dense", "graph.json", "rules.json")


def _write(path, obj):
    part = path.with_suffix(".part")
    with part.open("w", encoding="utf8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(part, path)


def _hashes(folder):
    files = [p for p in sorted(folder.rglob("*")) if p.is_file() and p.name not in ("release.json", ".lock")]
    return {p.relative_to(folder).as_posix(): sha256(p.read_bytes()) for p in files}


def rules():
    """The calculator rules as data, to notice when they change with a release."""
    from src.rag.calculator import RULE_SPECS

    return {k: v.model_dump(mode="json") for k, v in RULE_SPECS.items()}


def consistent(folder):
    """All five stores must describe the same provisions. Returns the problems found."""
    from qdrant_client import QdrantClient

    rows = [json.loads(line) for line in (folder / "corpus.jsonl").read_text("utf8").splitlines()]
    chunks = {r["chunk_id"]: r["version_id"] for r in rows}
    hashes = {r["chunk_id"]: r["content_hash"] for r in rows}
    versions, problems = set(chunks.values()), []
    if any(sha256(r["verbatim_text"].encode()) != r["content_hash"] for r in rows) or len(chunks) != len(rows):
        problems.append("corpus")
    with closing(sqlite3.connect(folder / "bm25.sqlite")) as db:
        config = json.loads(db.execute("SELECT config FROM meta").fetchone()[0])
        if dict(db.execute("SELECT chunk,version FROM docs")) != chunks:
            problems.append("bm25")
    if config["corpus_sha256"] != sha256((folder / "corpus.jsonl").read_bytes()):
        problems.append("bm25_built_from_other_corpus")
    with closing(QdrantClient(path=str(folder / "dense"))) as client:
        name = client.get_collections().collections[0].name
        points, _ = client.scroll(name, limit=len(rows) + 1, with_payload=["chunk_id", "content_hash"])
    if {p.payload["chunk_id"]: p.payload["content_hash"] for p in points} != hashes:
        problems.append("dense")
    if set(json.loads((folder / "graph.json").read_text("utf8"))["nodes"]) != versions:
        problems.append("graph")
    basis = {v for r in json.loads((folder / "rules.json").read_text("utf8")).values() for v in r["legal_basis_ids"]}
    if not basis <= versions:
        problems.append("rules")
    return problems


class Releases:
    def __init__(self, root=Path("data/releases")):
        self.root, self.pointer = Path(root), Path(root) / "current.json"
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = FileLock(str(self.root / "releases.lock"), timeout=60)

    def _folder(self, name):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}", name):
            raise ValueError("Unsafe release name")
        return self.root / name

    def stage(self, name, sources, *, reviewed_by):
        """Copy the five stores next to the active release. `reviewed_by` names who approved the change."""
        if set(sources) != set(STORES) or not reviewed_by.strip():
            raise ValueError("A release needs all five stores and a reviewer")
        folder = self._folder(name)
        with self.lock:
            if folder.exists():
                raise FileExistsError(name)
            part = self.root / (name + ".part")
            shutil.rmtree(part, ignore_errors=True)
            part.mkdir()
            for store, source in sources.items():
                source = Path(source)
                if source.is_dir():
                    shutil.copytree(source, part / store, ignore=shutil.ignore_patterns(".lock"))
                else:
                    shutil.copyfile(source, part / store)
            _write(part / "release.json", dict(
                name=name, reviewed_by=reviewed_by, created_at=datetime.now(timezone.utc).isoformat(), files=_hashes(part),
            ))
            part.rename(folder)
        return folder

    def verify(self, name):
        folder = self._folder(name)
        info = json.loads((folder / "release.json").read_text("utf8"))
        if info["name"] != name or _hashes(folder) != info["files"]:
            raise ValueError("Changed or incomplete release: " + name)
        return folder

    def state(self):
        if not self.pointer.exists():
            return dict(current=None, history=[])
        return json.loads(self.pointer.read_text("utf8"))

    def current(self):
        """The verified folder of the active release."""
        return self.verify(self.state()["current"])

    def promote(self, name, regression):
        """Activate a release after the store check and `regression(folder)`, which must return True."""
        with self.lock:
            folder = self.verify(name)
            problems = consistent(folder)
            if problems:
                raise ValueError("Stores do not match: " + ", ".join(problems))
            if regression(folder) is not True:
                raise ValueError("Regression failed, the active release is unchanged")
            self.verify(name)  # The checks above must not have changed the files.
            before = self.state()
            if before["current"] == name:
                return
            history = before["history"] + [before["current"]] * bool(before["current"])
            _write(self.pointer, dict(current=name, history=history))

    def rollback(self):
        """Return to the release before the active one. All five stores move together."""
        with self.lock:
            state = self.state()
            if not state["history"]:
                raise ValueError("No earlier release")
            *history, name = state["history"]
            self.verify(name)
            _write(self.pointer, dict(current=name, history=history))
            return name


class Reader:
    """Loads the active release once and drops everything it kept when the release changes."""

    def __init__(self, releases, load):
        self.releases, self.load, self.name, self.value = releases, load, None, None

    def get(self):
        name = self.releases.state()["current"]
        if name != self.name:
            self.value, self.name = self.load(self.releases.verify(name)), name
        return self.value


def installed():
    """The pinned v1 stores of this checkout, in the form that `stage` takes."""
    from configs.settings import settings
    from src.ingestion.corpus import CORPUS
    from src.rag import bm25

    root = Path("data/releases")
    root.mkdir(parents=True, exist_ok=True)
    _write(root / "rules_v1.json", rules())
    return {
        "corpus.jsonl": CORPUS,
        "bm25.sqlite": bm25.index_path(settings.retrieval.bm25_tokenizer),
        "dense": settings.paths.qdrant_local_path,
        "graph.json": CORPUS.parent / "backlog/reference_graph.json",
        "rules.json": root / "rules_v1.json",
    }
