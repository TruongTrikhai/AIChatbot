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
