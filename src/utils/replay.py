"""Run `Baseline` over many questions with slow models that cannot share one small GPU.

Each question goes through the real pipeline code. A model result that is not stored yet stops
the question; the open requests of all questions are then answered together, one model at a
time, and the questions start again from the stored results. An interrupted run continues.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from src.rag.answer_writer import MAX_NEW, Reply

PYTHON = Path("outputs/day12/cuda/Scripts/python.exe")


class Pending(BaseException):
    """Not an Exception, so that no step of the pipeline treats it as a failure."""


class Store:
    """Results by request in one append-only file."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lines = self.path.read_text("utf8").splitlines() if self.path.exists() else []
        self.rows = {r["key"]: r["value"] for r in map(json.loads, lines)}
        self.todo = {}

    def ask(self, kind, payload):
        key = sha256(json.dumps([kind, payload], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if key not in self.rows:
            self.todo.setdefault(kind, {})[key] = payload
            raise Pending(kind)
        return self.rows[key]

    def put(self, key, value):
        with self.path.open("a", encoding="utf8", newline="\n") as f:
            f.write(json.dumps(dict(key=key, value=value), ensure_ascii=False) + "\n")
        self.rows[key] = value


def worker(name, payload, field):
    """One batch in the CUDA environment. The model leaves the GPU afterwards."""
    done = subprocess.run(
        [str(PYTHON), "-m", "src.rag." + name], input=json.dumps(payload).encode(), stdout=subprocess.PIPE,
        env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | {"HF_HUB_OFFLINE": "1"},
        check=True, timeout=1800,
    )
    return json.loads(done.stdout)[field]


class Models:
    """The callables that `VectorStore` and `Baseline` take, answered from the store."""

    def __init__(self, store, root=Path("outputs/day11"), write=None):
        self.store, self.root, self.remote, self.local = store, root, write, None

    def encode(self, text):
        return self.store.ask("encode", text)

    def rerank(self, pairs):
        return self.store.ask("rerank", [list(p) for p in pairs])

    def _live(self, kind, payload):
        """Local steps depend on each other, so they run at once while the server is up."""
        if self.local is None:
            return self.store.ask(kind, payload)
        try:
            return self.store.ask(kind, payload)
        except Pending:
            (key, _), = self.store.todo.pop(kind).items()
        call = self.local.read if kind == "read" else self.local
        self.store.put(key, call(*payload))
        return self.store.rows[key]

    def read(self, messages, grammar, max_tokens):
        return self._live("read", [messages, grammar, max_tokens])

    def generate(self, messages, schema):
        return self._live("generate", [messages, schema])

    def write(self, messages, *, thinking=True, max_tokens=MAX_NEW, grammar=None):
        return Reply(*self.store.ask("write", dict(
            messages=messages, thinking=thinking, max_tokens=max_tokens, grammar=grammar,
        )))

    def answer(self, kind):
        """Answer every open request of one remote or batch model."""
        items = list(self.store.todo[kind].items())
        if kind == "encode":
            for (key, _), v in zip(items, worker("encode_queries", [p for _, p in items], "vectors"), strict=True):
                self.store.put(key, v)
        elif kind == "rerank":
            scores = iter(worker("reranker", [pair for _, pairs in items for pair in pairs], "logits"))
            for key, pairs in items:
                self.store.put(key, [next(scores) for _ in pairs])
        else:
            def one(item):
                key, payload = item
                for attempt in range(3):
                    try:
                        reply = self.remote(payload["messages"], **{k: v for k, v in payload.items() if k != "messages"})
                        return key, [reply.text, reply.truncated]
                    except OSError:
                        if attempt == 2:
                            raise

            with ThreadPoolExecutor(8) as pool:
                for key, value in pool.map(one, items):
                    self.store.put(key, value)


def run(jobs, models, *, server, remote=None, log=print):
    """`jobs` maps a name to a function without arguments. Returns every result by name.

    `server` and `remote` are context managers factories for the local 7B and the 14B. Without
    `remote` the run stops at the first answer that needs it and returns None.
    """
    results = {}
    with ExitStack() as rented:
        live = False
        while True:
            models.store.todo = {}
            with ExitStack() as stack:
                if live:
                    models.local = stack.enter_context(server())
                for name, job in jobs.items():
                    if name not in results:
                        try:
                            results[name] = job()
                        except Pending:
                            pass
                models.local = None
            left = {k: len(v) for k, v in models.store.todo.items()}
            log(f"{len(results)} of {len(jobs)} done, open requests: {left}", flush=True)
            if len(results) == len(jobs):
                return results
            live = bool(left.keys() & {"read", "generate"})
            for kind in ("encode", "rerank"):
                if kind in left:
                    models.answer(kind)
            if "write" in left and not live and not left.keys() & {"encode", "rerank"}:
                if remote is None:
                    return None
                if models.remote is None:
                    models.remote = rented.enter_context(remote())
                models.answer("write")
