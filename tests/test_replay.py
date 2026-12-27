from contextlib import nullcontext

import pytest

from src.rag.answer_writer import Reply
from src.utils import replay


class Local:
    def __init__(self):
        self.calls = []

    def __call__(self, messages, schema):
        self.calls.append(messages)
        return "chosen " + messages

    def read(self, messages, grammar, max_tokens):
        self.calls.append(messages)
        return "routed " + messages


def test_each_model_answers_all_questions_together_and_results_are_kept(tmp_path, monkeypatch):
    batches, sent = [], []

    def worker(name, payload, field):
        batches.append((name, len(payload)))
        return [[1.0, float(len(p))] for p in payload] if field == "vectors" else [0.5] * len(payload)

    def remote(messages, **options):
        sent.append((messages, options["thinking"]))
        if len(sent) == 1:
            raise OSError("lost")
        return Reply("written " + messages[0]["content"])

    monkeypatch.setattr(replay, "worker", worker)

    def job(models, text):
        def ask():
            route = models.read(text, "g", 5)
            vector = models.encode(route)
            scores = models.rerank([(text, "a"), (text, "b")])
            reply = models.write([dict(role="user", content=text)])
            return route, vector[0], scores, reply.text, models.generate(text, {})

        return ask

    local = Local()
    for _ in range(2):  # The second run reads the stored results only.
        models = replay.Models(replay.Store(tmp_path / "replies.jsonl"))
        jobs = {t: job(models, t) for t in ("one", "three")}
        done = replay.run(jobs, models, server=lambda: nullcontext(local), remote=lambda: nullcontext(remote))
        assert done["one"] == ("routed one", 1.0, [0.5, 0.5], "written one", "chosen one")
    assert batches == [("encode_queries", 2), ("reranker", 4)]
    assert len(sent) == 3 and len(local.calls) == 4


def test_without_a_rented_gpu_the_run_stops_at_the_first_answer(tmp_path):
    models = replay.Models(replay.Store(tmp_path / "replies.jsonl"))
    assert replay.run({"q": lambda: models.write([])}, models, server=None) is None


def test_pending_is_not_an_ordinary_failure():
    assert not issubclass(replay.Pending, Exception)
    with pytest.raises(replay.Pending):
        try:
            raise replay.Pending("write")
        except Exception:
            pytest.fail("swallowed")


def test_equal_searches_run_once_and_an_open_request_is_not_remembered():
    from types import SimpleNamespace

    from src.training.pipeline_eval import remember_searches

    calls = []

    def search(text, *, limit):
        calls.append(text)
        if len(calls) == 1:
            raise replay.Pending("encode")
        return [text, limit]

    store = SimpleNamespace(search=search)
    remember_searches(store)
    with pytest.raises(replay.Pending):
        store.search("a", limit=1)
    store.search("a", limit=1).clear()
    assert store.search("a", limit=1) == ["a", 1] and store.search("a", limit=2) == ["a", 2]
    assert len(calls) == 3
