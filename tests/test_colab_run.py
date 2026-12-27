import json

import pytest

from src.training import colab_run, dev_generate as gen


def one_set(folder, n=2):
    return colab_run.request(
        [dict(q=i) for i in range(n)], folder, render=lambda r: [r], system="s", max_new=5,
        grammar="g", retrieval="test",
    )


def row(i, job=0):
    return dict(job=job, index=i, text=f"t{i}", truncated=False, prompt_tokens=1,
                output_tokens=1, start=1.0, end=3.0)


def test_complete_set_is_stored_like_a_local_run(tmp_path):
    item = one_set(tmp_path / "a")
    colab_run.store([item], [row(1), row(0)])
    saved = json.loads((tmp_path / "a" / "001.json").read_bytes())
    assert saved["text"] == "t1" and saved["latency_s"] == 2
    assert saved["input_sha256"] == gen.fingerprint(dict(q=1))
    assert json.loads((tmp_path / "a" / "run.json").read_bytes())["protocol"]["grammar"] == "g"


def test_incomplete_set_is_not_stored(tmp_path):
    with pytest.raises(ValueError, match="incomplete"):
        colab_run.store([one_set(tmp_path / "a")], [row(0)])
    assert not (tmp_path / "a").exists()


def test_finished_set_needs_no_session(tmp_path, monkeypatch):
    monkeypatch.setattr(colab_run, "cli", lambda *a, **k: pytest.fail("no session needed"))
    item = one_set(tmp_path / "a")
    colab_run.store([item], [row(0), row(1)])
    colab_run.run([item], tmp_path / "work")
    assert not (tmp_path / "work").exists()


@pytest.mark.parametrize("larger,gpu,name", [(None, None, "T4"), ("qwen3-14b", None, "A100"), ("qwen3-14b", "L4", "L4")])
def test_gpu_follows_the_model_size(tmp_path, larger, gpu, name):
    item = colab_run.request([], tmp_path, render=None, system="", max_new=1, retrieval="", larger=larger, gpu=gpu)
    assert item["config"]["runtime"].endswith("on Colab " + name)
    with pytest.raises(ValueError):
        colab_run.pick_gpu(100)


def test_full_gpu_falls_back_in_order(monkeypatch):
    asked = []

    def cli(*args, **_):
        asked.append(args[-1])
        if args[-1] != "G4":
            raise RuntimeError("Backend returned HTTP 503")

    monkeypatch.setattr(colab_run, "cli", cli)
    assert colab_run.allocate("x", "A100") == "G4" and asked == ["A100", "L4", "G4"]
    monkeypatch.setattr(colab_run, "cli", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("503")))
    with pytest.raises(RuntimeError):
        colab_run.allocate("x", "T4")


def test_a_gpu_that_never_answers_is_cancelled_and_the_next_one_is_tried(monkeypatch):
    calls = []

    def cli(*args, **options):
        calls.append((args[0], args[-1]))
        if args[-1] == "L4":
            raise colab_run.subprocess.TimeoutExpired("colab", 300)

    monkeypatch.setattr(colab_run, "cli", cli)
    assert colab_run.allocate("x", "L4") == "A100"
    assert calls == [("new", "L4"), ("stop", "x"), ("new", "A100")]


def test_waiting_files_are_answered_together(tmp_path):
    import json
    from threading import Barrier

    from src.training.colab_worker import serve

    both = Barrier(2, timeout=5)  # Passes only when two requests are open at the same time.

    def answer(job):
        both.wait()
        return dict(text=job["q"])

    for name in "ab":
        (tmp_path / f"ask-{name}.json").write_text(json.dumps(dict(q=name)), "utf8")
    serve(answer, 1, tmp_path, parallel=2)
    assert [json.loads((tmp_path / f"reply-{n}.json").read_text("utf8"))["text"] for n in "ab"] == ["a", "b"]
