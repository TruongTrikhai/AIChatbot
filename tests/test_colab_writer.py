import json
from pathlib import Path
from threading import Thread

import pytest

from src.rag.answer_writer import Reply
from src.training import colab_run, colab_worker
from src.utils.colab_writer import ColabWriter

ROW = dict(text="Có.", truncated=False, prompt_tokens=9, output_tokens=2, start=1.0, end=3.0)


def test_worker_answers_each_file_once_and_stops_when_idle(tmp_path):
    seen = []

    def answer(job):
        seen.append(job["index"])
        if job["index"] == 1:
            raise OSError
        return ROW

    for i in range(2):
        (tmp_path / f"ask-{i}.json").write_text(json.dumps(dict(index=i)))
    (tmp_path / "ask-2.json").write_text('{"index": 2')  # still uploading
    worker = Thread(target=colab_worker.serve, args=(answer, 1.2, tmp_path))
    worker.start()
    worker.join(10)
    assert not worker.is_alive() and seen == [0, 1]
    assert json.loads((tmp_path / "reply-0.json").read_text("utf8")) == ROW
    assert json.loads((tmp_path / "reply-1.json").read_text("utf8")) == dict(error="OSError")
    assert not (tmp_path / "reply-2.json").exists()


@pytest.fixture
def colab(monkeypatch, tmp_path):
    calls = []

    def cli(*args, **_):
        calls.append(args)
        return "balance: 10.0"

    monkeypatch.setattr(colab_run, "cli", cli)
    monkeypatch.setattr(ColabWriter, "_boot", lambda self: None)
    return calls


def replies(monkeypatch, row):
    def fetch(session, name, work):
        if row is None:
            return False
        (Path(work) / name).write_text(json.dumps(row), "utf8")
        return True

    monkeypatch.setattr(colab_run, "fetch", fetch)


def test_reply_comes_back_and_the_session_always_stops(colab, monkeypatch, tmp_path):
    replies(monkeypatch, ROW)
    with ColabWriter(tmp_path, gpu="T4") as write:
        assert write([dict(role="user", content="q")]) == Reply("Có.")
        write([], thinking=False, max_tokens=5, grammar="g")
    sent = [json.loads(p.read_text("utf8")) for p in tmp_path.rglob("ask-*.json")]
    assert {(j["thinking"], j["max_tokens"], j["grammar"]) for j in sent} == {(True, 3000, None), (False, 5, "g")}
    assert colab[-2][0] == "stop"
    saved = json.loads(next(tmp_path.rglob("session.json")).read_text("utf8"))
    assert saved["gpu"] == "T4" and saved["calls"][0]["model_s"] == 2


@pytest.mark.parametrize("row", [None, dict(error="OSError")])
def test_failure_is_an_oserror_for_the_fallback(colab, monkeypatch, tmp_path, row):
    replies(monkeypatch, row)
    with ColabWriter(tmp_path, gpu="T4", timeout=0) as write, pytest.raises(OSError):
        write([])


def test_failed_start_stops_the_session(colab, monkeypatch, tmp_path):
    monkeypatch.setattr(ColabWriter, "_boot", lambda self: (_ for _ in ()).throw(TimeoutError))
    with pytest.raises(TimeoutError), ColabWriter(tmp_path, gpu="T4"):
        pass
    assert "stop" in [c[0] for c in colab]
