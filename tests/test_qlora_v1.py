import json
from pathlib import Path

import pytest

from src.training import qlora_v1 as q
from tests.test_teacher_and_dry_run import Tokenizer

CONFIG = Path("configs/qlora_v1.json")


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf8")
    return path


def test_loss_covers_only_the_reply():
    tok = Tokenizer()
    for i in (0, 5, 399):
        rows = q.synthetic(i)
        ids, labels = q.encode(tok, rows, 10000)
        assert tok.decode([v for v in labels if v != -100]) == rows[-1]["content"] + "\x00"
        assert len(ids) == len(labels) and labels[-1] == -100
    with pytest.raises(ValueError, match="limit"):
        q.encode(tok, q.synthetic(0), 50)


def test_padding_never_adds_loss():
    ids, labels, mask = q.collate([([1, 2, 3], [-100, 2, 3]), ([4], [4])], 9)
    assert ids == [[1, 2, 3], [4, 9, 9]]
    assert labels[1] == [4, -100, -100] and mask[1] == [1, 0, 0]


def test_plan_is_repeatable_and_covers_each_epoch():
    cfg = q.load_config(CONFIG)
    steps = q.plan(21, cfg)
    assert steps == q.plan(21, cfg) and len(steps) == 3 * cfg["epochs"]
    for e in range(cfg["epochs"]):
        assert sorted(i for s in steps[e * 3 : e * 3 + 3] for i in s) == list(range(21))


def test_schedule_warms_up_then_decays():
    values = [q.schedule(i, 50, 5) for i in range(50)]
    assert values[0] == 0.2 and max(values) == 1 and values[-1] < 0.01
    assert values[5:] == sorted(values[5:], reverse=True)


def test_training_needs_a_matching_gate(tmp_path):
    train = write(tmp_path / "train.jsonl", dict(split="train"))
    val = write(tmp_path / "val.jsonl", dict(split="val"))
    good = dict(
        gate_c="train_v1",
        training_allowed=True,
        config_sha256=q.file_sha(CONFIG),
        dataset_sha256=dict(train=q.file_sha(train), val=q.file_sha(val)),
    )
    assert q.authorize(write(tmp_path / "ok.json", good), CONFIG, train, val) == good
    for change in (
        dict(gate_c="pilot_only"),
        dict(training_allowed=False),
        dict(training_allowed="true"),
        dict(config_sha256="0" * 64),
        dict(dataset_sha256=dict(train="0" * 64, val="0" * 64)),
    ):
        with pytest.raises(ValueError):
            q.authorize(write(tmp_path / "bad.json", good | change), CONFIG, train, val)
    for missing in (None, tmp_path / "absent.json"):
        with pytest.raises(ValueError, match="Gate C"):
            q.authorize(missing, CONFIG, train, val)


def test_unreviewed_rows_are_refused(tmp_path):
    ok = dict(split="train", review_status="ai_reviewed", failures=[])
    assert q.read_rows(write(tmp_path / "a.jsonl", ok), "train") == [ok]
    for bad in (dict(split="val"), dict(review_status="hold"), dict(failures=["nli"])):
        with pytest.raises(ValueError):
            q.read_rows(write(tmp_path / "b.jsonl", ok | bad), "train")


def test_early_stop_state_survives_a_resume():
    cfg = q.load_config(CONFIG)
    best = q.track(dict(loss=float("inf"), step=0, stale=0), 25, 1.0)
    assert best == dict(loss=1.0, step=25, stale=0)
    for i in range(cfg["patience"]):
        assert not q.finished(best, cfg, False)
        best = q.track(best, 50 + 25 * i, 1.5)
    assert best["step"] == 25 and q.finished(best, cfg, False)
    assert not q.finished(best, cfg, True)
