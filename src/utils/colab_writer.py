"""Qwen3-14B on a Colab GPU as the `write` step of `Baseline`, for demos and live checks.

Requests travel as files through the Colab API of the signed-in account, so no port is opened
to the internet. Only the question and public law passages leave this computer. The session
stops on exit, and by itself after `IDLE` seconds without a question.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4

from src.rag.answer_writer import MAX_NEW, Reply
from src.training import colab_run

IDLE = 900


class ColabWriter:
    """`with ColabWriter() as write: Baseline(..., write=write)`"""

    def __init__(self, work=Path("outputs/day35/colab"), gpu=None, timeout=240, parallel=1, idle=IDLE):
        self.gpu, self.timeout, self.parallel, self.idle = gpu, timeout, parallel, idle
        self.work = Path(work) / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        self.name, self.cell, self.calls = "writer-" + uuid4().hex[:6], None, []

    def __enter__(self):
        item = colab_run.request(
            [], self.work, render=None, system="", max_new=MAX_NEW, retrieval="live",
            larger="qwen3-14b", context=8192, parallel=self.parallel, thinking=True, gpu=self.gpu,
        )
        self.config = item["config"]
        self.work.mkdir(parents=True)
        self.before, self.start = colab_run.balance(), datetime.now(timezone.utc)
        self.gpu = colab_run.allocate(self.name, self.gpu or colab_run.pick_gpu(colab_run.SIZE_GB["qwen3-14b"]))
        try:
            self._boot()
        except BaseException:
            self.__exit__()
            raise
        return self

    def _boot(self):
        spec = dict(config=self.config, weights=self.config["weights"], jobs=[], serve=self.idle)
        (self.work / "jobs.json").write_text(json.dumps(spec), "utf8")
        (self.work / "start.py").write_text(colab_run.START, "utf8")
        colab_run.cli("upload", "-s", self.name, str(self.work / "jobs.json"), "/content/jobs.json")
        colab_run.cli("upload", "-s", self.name, colab_run.WORKER.as_posix(), "/content/colab_worker.py")
        with (self.work / "cell.log").open("wb") as log:
            self.cell = subprocess.Popen(
                [colab_run.CLI, "exec", "-s", self.name, "-f", str(self.work / "start.py"), "--timeout", "0"],
                stdout=log, stderr=log,
            )
        limit = time.monotonic() + 900
        while time.monotonic() < limit:
            time.sleep(10)
            if colab_run.fetch(self.name, "worker.log", self.work):
                state = (self.work / "worker.log").read_text("utf8", "replace")
                if "EXIT" in state:
                    raise RuntimeError(state[-2000:])
                if "ready" in state:
                    return
        raise TimeoutError("The model did not start on Colab")

    def __call__(self, messages, *, thinking=True, max_tokens=MAX_NEW, grammar=None):
        """Any failure is an OSError, which `Baseline` answers with a law passage instead."""
        key, start = uuid4().hex[:12], time.monotonic()
        ask = self.work / f"ask-{key}.json"
        ask.write_text(
            json.dumps(dict(job=0, index=len(self.calls), messages=messages, max_tokens=max_tokens,
                            thinking=thinking, grammar=grammar),
                       ensure_ascii=False),
            "utf8",
        )
        try:
            colab_run.cli("upload", "-s", self.name, str(ask), f"/content/{ask.name}", timeout=60)
            while not colab_run.fetch(self.name, f"reply-{key}.json", self.work):
                if time.monotonic() - start > self.timeout:
                    raise TimeoutError("No reply from Colab")
                time.sleep(1)
            row = json.loads((self.work / f"reply-{key}.json").read_bytes())
            reply = Reply(row["text"], row["truncated"])
        except (RuntimeError, subprocess.SubprocessError, ValueError, LookupError) as problem:
            raise OSError("Unreadable generator reply") from problem
        self.calls.append(dict(
            wait_s=round(time.monotonic() - start, 1), model_s=round(row["end"] - row["start"], 1),
            prompt_tokens=row["prompt_tokens"], output_tokens=row["output_tokens"],
        ))
        return reply

    def __exit__(self, *_):
        if self.cell is not None:
            self.cell.kill()
        colab_run.cli("stop", "-s", self.name, check=False)
        after = colab_run.balance()
        (self.work / "session.json").write_text(
            json.dumps(dict(
                start=self.start.isoformat(), end=datetime.now(timezone.utc).isoformat(),
                cu_before=self.before, cu_after=after, gpu=self.gpu, calls=self.calls,
            ), indent=1),
            "utf8",
        )
