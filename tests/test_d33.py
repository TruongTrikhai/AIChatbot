import hashlib
import json

import pytest

from src.training import dry_run_d33 as dry
from src.training import d33_colab_job as job
from src.training import teacher_slots_d33 as slots


class Tokenizer:
    eos_token_id = 0

    def apply_chat_template(self, turns, *, tokenize, add_generation_prompt):
        assert not tokenize
        return "".join(f"<|im_start|>{t['role']}\n{t['content']}<|im_end|>\n" for t in turns) + (
            "<|im_start|>assistant\n" if add_generation_prompt else ""
        )

    def encode(self, text, *, add_special_tokens):
        assert not add_special_tokens
        return list(map(ord, text.replace("<|im_end|>", "\x00")))

    def decode(self, ids):
        return "".join(map(chr, ids))

    def convert_tokens_to_ids(self, name):
        assert name == "<|im_end|>"
        return 0


def test_completion_only(monkeypatch):
    tok = Tokenizer()
    monkeypatch.setattr(dry, "LIMIT", 4096)
    for i in range(dry.STEPS):
        rows = dry.messages(i)
        assert [r["role"] for r in rows] == ["system", "user", "assistant"]
        ids, labels = dry.encode(tok, i)
        answer = rows[-1]["content"]
        assert answer in rows[1]["content"]
        assert tok.decode([v for v in labels if v != -100]) == answer + "\x00"
        assert labels[: -len(answer) - 2] == [-100] * (len(ids) - len(answer) - 2)
        assert labels[-1] == -100


def test_bad_template_and_length_fail_closed(monkeypatch):
    tok = Tokenizer()
    with pytest.raises(ValueError):
        dry.messages(dry.STEPS)
    monkeypatch.setattr(dry, "LIMIT", 4)
    with pytest.raises(ValueError, match="truncation"):
        dry.encode(tok, 2)
    monkeypatch.setattr(tok, "apply_chat_template", lambda *a, **kw: "text")
    with pytest.raises(ValueError, match="ChatML"):
        dry.encode(tok, 2)


def test_checkpoint_roundtrip(tmp_path):
    src = tmp_path / "a"
    src.mkdir()
    mount = tmp_path / "drive"
    mount.mkdir()
    data = b"synthetic-checkpoint"
    (src / "step25.pt").write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    (src / "start.json").write_text(
        json.dumps(dict(mode="start", last_step=25, checkpoint_sha256=sha))
    )
    restore = tmp_path / "reloaded"
    assert job.drive_copy(src, mount, restore) == sha
    assert (restore / "step25.pt").read_bytes() == data
    with pytest.raises(FileExistsError):
        job.drive_copy(src, mount, restore)
    (src / "step25.pt").write_bytes(b"damaged")
    with pytest.raises(ValueError, match="Damaged"):
        job.drive_copy(src, mount, tmp_path / "bad")
    with pytest.raises(FileNotFoundError):
        job.drive_copy(src, tmp_path / "missing", tmp_path / "more")


def question(q, rule, when="2026-12-22"):
    return (
        f"Ngày hỏi 22/12/2026\nA (hiệu lực từ {when}, đến trước chưa xác định). {rule}\n"
        f"B (hiệu lực từ {when}, đến trước chưa xác định). Đoạn phụ.\nCâu hỏi: {q}"
    )


def test_missing_headcount_and_supplied_fact():
    rule = "Đơn vị sử dụng từ 15 người lao động phải lập hồ sơ."
    q = "Đơn vị tôi có phải lập hồ sơ theo quy mô không?"
    a = dict(action="answer", sources="A", text=rule)
    fallback = dict(raw='{"fact":""}', truncated=False)
    assert slots.refine(question(q, rule), a, fallback)["action"] == "clarify"
    assert slots.refine(question(q + " Hiện có 16 người.", rule), a, fallback) == a
    stop = dict(action="abstain", sources="", text="Chưa có hiệu lực.")
    assert slots.refine(question(q, rule, "2027-01-01"), stop, fallback) == stop


def test_clarification_asks_for_relationship():
    rule = "Anh chị em ruột kết hôn thì được nghỉ."
    q = "Người thân tôi chuẩn bị kết hôn, tôi thuộc diện được nghỉ chưa?"
    a = dict(action="clarify", text="Ngày nào?", sources="")
    out = slots.refine(question(q, rule), a, dict(raw="{}", truncated=False))
    assert "quan hệ" in out["text"] and out["sources"] == ""
    assert (
        slots.refine(
            question(q.replace("Người thân", "Chị ruột"), rule), a, dict(raw="{}", truncated=False)
        )
        == a
    )


def test_missing_unit_does_not_invent_amount():
    q = question("Cần bao nhiêu tháng?", "Chỉ quy định việc gửi hồ sơ.")
    answer = dict(action="answer", sources="A", text="Ba tháng.")
    assert slots.evidence(q, answer, answer)["action"] == "abstain"


@pytest.fixture
def segments():
    from pathlib import Path
    from src.training.teacher_pilot import read

    first, last = read(Path("docs/dry_run_d33.json"))["segments"]
    proof = dict(
        folder="AIChatbot-D33-synthetic-abcdef123456",
        checkpoint_sha256=first["checkpoint_sha256"],
        checkpoint_bytes=first["checkpoint_bytes"],
    )
    return first, last, proof


def test_replay_is_synthetic_only_and_charge_is_idempotent(segments, tmp_path):
    from src.training import report_d33 as report
    from src.utils.compute_logger import COMPUTE_CSV_COLUMNS

    ledger = tmp_path / "ledger.csv"
    ledger.write_text(",".join(COMPUTE_CSV_COLUMNS) + "\n")
    result = report.summarize(*segments, 199.62, 199.58, 1.32)
    assert result["synthetic_only"] and result["restore_verified"] and result["steps"] == 50
    assert not result["legal_training_allowed"] and not result["l4_verified"]
    assert result["output_tokens"] == 350 and result["cu_used"] == 0.04
    report.account(result, ledger)
    report.account(result, ledger)
    assert len(report.load_runs(ledger)) == 1
    with pytest.raises(ValueError, match="Inconsistent"):
        report.account(report.summarize(*segments, 199.62, 199.57, 1.32), ledger)


@pytest.mark.parametrize(
    "key,value",
    [
        ("first_step", 25),
        ("last_step", 49),
        ("data_sha256", "a" * 64),
        ("mask_checks", 49),
        ("checkpoint_sha256", "b" * 64),
        ("losses", [float("nan")] * 25),
        ("revision", "broken"),
        ("output_tokens", 174),
    ],
)
def test_bad_resume_rejected(segments, key, value):
    from src.training import report_d33 as report

    first, last, proof = segments
    with pytest.raises(ValueError):
        report.validate(first, last | {key: value}, proof)


def test_check_receipt_and_balances(segments):
    from src.training import report_d33 as report

    first, last, proof = segments
    with pytest.raises(ValueError, match="Drive"):
        report.validate(first, last, proof | {"checkpoint_bytes": 42})
    with pytest.raises(ValueError, match="CU"):
        report.summarize(*segments, 199, 200, 1)


def test_frozen_protocol_and_unlabeled_prompts():
    item = dict(
        id="a",
        prompt=question("Tôi đã đủ điều kiện chưa?", "Điều kiện thứ nhất."),
        expected="answer",
        kind="both",
        required="AB",
    )
    pilot = dict(spec=dict(generation_config={}), cases=[item])
    variant = pilot | dict(cases=[item | dict(expected="abstain", kind="missing", required="")])
    assert slots.slots(pilot) == slots.slots(variant)
    assert set(slots.slots(pilot)["cases"][0]) == {"id", "prompt"}
    row = dict(id="a", raw="{}", truncated=False)
    before = dict(outputs=[row])
    with pytest.raises(ValueError, match="Misaligned"):
        slots.apply_slots(pilot, before, dict(outputs=[row | {"id": "x"}]), dict(outputs=[]))


def test_teacher_diagnostic_stays_closed():
    from pathlib import Path
    from src.training.teacher_pilot import SPEC, read

    report = read(Path("docs/teacher_slots_d33.json"))
    assert report["minimum"] == read(SPEC)["minimum"]
    assert report["development_sets_only"] and not report["teacher_selected"]
    assert not report["training_allowed"]
    assert report["results"]["transfer"]["failed_metrics"] == ["factual", "evidence"]
    for branch in report["results"].values():
        assert branch["human_approved"] == 0
        assert (
            sum(branch["group_errors"].values())
            == branch["n"] - branch["metrics"]["overall"]["correct"]
        )


def test_new_sources_are_disjoint_and_code_is_locked():
    import csv
    from pathlib import Path
    from src.training import teacher_check_d33 as check
    from src.training.teacher_pilot import digest, read, SPEC

    def groups(file):
        with Path("configs", file).open(encoding="utf8") as f:
            return list(csv.DictReader(f, delimiter="\t"))

    def articles(rows):
        return {row[key].split("_")[0] for row in rows for key in ("first", "second")}

    fresh = groups("teacher_check_d33.tsv")
    prior = groups("sft_pilot_d31.tsv") + groups("teacher_pilot.tsv")
    assert len(fresh) == len(articles(fresh)) == 10
    assert not articles(fresh) & articles(prior)
    assert len({r[k] for r in fresh for k in ("one", "two", "both", "partial", "missing")}) == 50
    data = read(Path("docs/teacher_check_d33.json"))
    assert data["minimum"] == read(SPEC)["minimum"]
    assert not data["teacher_selected"] and not data["training_allowed"]
    for name, sha in data["lock"]["code"].items():
        assert digest(Path(check.__file__).with_name(name).read_text(encoding="utf8")) == sha
    for branch in ("previous", "candidate"):
        metrics = data[branch]["metrics"]
        assert metrics["overall"]["n"] == 50
        assert metrics["evidence"]["n"] == 30
        assert metrics["clarify"]["n"] == metrics["abstain"]["n"] == 10


def test_audit_blocks_negated_exception_and_keeps_positive():
    from src.training.teacher_filter_d33 import issues

    body = "Có yêu cầu phải nộp lệ phí theo quy định hiện hành, trừ trường hợp có lỗi."
    p = question("Nộp lệ phí thế nào?", body)
    a = dict(action="answer", sources="A", text="Không phải nộp lệ phí, trừ trường hợp có lỗi.")
    assert issues(p, a, a) == ["possible_negation_flip"]
    assert not issues(p, a, a | dict(text=body))
    assert not issues(question("Có ngoại lệ nào?", a["text"]), a, a)


def test_weak_expansion_requires_a_second_justification():
    from src.training.teacher_filter_d33 import issues

    p = question(
        "Nhận đơn khi nào và nếu từ chối cần làm gì?",
        "Nhận đơn vào sáng thứ hai và giải thích nếu từ chối.",
    )
    a = dict(
        action="answer", sources="A", text="Nhận đơn vào sáng thứ hai và giải thích nếu từ chối."
    )
    assert issues(p, a, a | dict(sources="AB")) == ["unsupported_expansion"]
