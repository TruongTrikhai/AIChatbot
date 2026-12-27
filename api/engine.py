"""The models behind the service. One question at a time, because they share one small GPU."""

from contextlib import ExitStack, closing, contextmanager
import json
import os
from pathlib import Path
import subprocess
from threading import Lock

from qdrant_client import QdrantClient

from configs.settings import settings
from src.rag.answer_writer import HttpWriter
from src.rag.baseline import Baseline
from src.rag.expansion import Expander
from src.rag.vector_store import VectorStore

PYTHON = Path("outputs/day12/cuda/Scripts/python.exe")
MODEL = Path("outputs/day11")
LOGS = Path("outputs/service")
GPU_LAYERS = 8  # With BGE-M3 and the reranker loaded, 4 GB holds this many of the 28 layers.


class SearchModels:
    """Client of `src.rag.gpu_worker`."""

    def __init__(self, log):
        self.lock = Lock()
        self.process = subprocess.Popen(
            [str(PYTHON), "-m", "src.rag.gpu_worker"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
            env={k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "NoDefaultCurrentDirectoryInExePath")},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if self.process.stdout.readline().strip() != b"ready":
            raise RuntimeError("The search models did not start. See the service log")

    def _ask(self, **request):
        with self.lock:
            self.process.stdin.write(json.dumps(request).encode() + b"\n")
            self.process.stdin.flush()
            reply = json.loads(self.process.stdout.readline() or b'{"error": "stopped"}')
        if "error" in reply:
            raise RuntimeError("Search model: " + reply["error"])
        return reply["result"]

    def encode(self, text):
        return self._ask(text=text)

    def rerank(self, pairs):
        return self._ask(pairs=pairs)

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.process.kill()


@contextmanager
def pipeline(writer=None):
    """The final pipeline. `writer` is "colab:<GPU>", an https address (key in WRITER_KEY) or None.

    Without a writer the service quotes the law, and nothing leaves this computer.
    """
    from src.utils.check_baseline import qwen

    LOGS.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        log = stack.enter_context((LOGS / "models.log").open("ab"))
        search = SearchModels(log)
        stack.callback(search.close)
        # Opened here because a second program that holds the index should stop the start, not a question.
        index = stack.enter_context(closing(QdrantClient(path=str(settings.paths.qdrant_local_path))))
        store = stack.enter_context(VectorStore(client=index, encoder=search.encode, reranker=search.rerank))
        local = stack.enter_context(qwen(MODEL, {}, log, gpu_layers=GPU_LAYERS))
        write = None
        if writer and writer.startswith("colab:"):
            from src.utils.colab_writer import ColabWriter

            write = stack.enter_context(ColabWriter(LOGS / "colab", gpu=writer.split(":")[1], idle=3600))
        elif writer:
            write = HttpWriter(writer, os.environ["WRITER_KEY"])
        yield Baseline(store, Expander.local(store), local, read=local.read, write=write)
