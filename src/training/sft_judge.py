"""Blind model review of the entire locked validation and unflagged training queue."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile

from src.training.sft_expansion import ROOT
from src.training.sft_pilot_d31 import checked, check
from src.training.teacher_pilot import read, digest, freeze
from src.training.teacher_staged import MODELS, PREFIX, decode

FOLDER = ROOT / "judge"
MODEL = MODELS["review"]
INSTRUCTION = """Mỗi mục [số, ngày sự kiện, câu hỏi, các đoạn A/B ứng với [từ ngày, đến trước ngày hoặc null, nội dung], phản hồi]. Đánh giá đọc hiểu. Loại câu trả lời áp sai chủ thể, mức phạt, thiếu điều kiện hoặc ngoại lệ, suy diễn ngoài đoạn, không trả lời đủ ý, hỏi lại người dùng kết luận pháp lý thay vì dữ kiện, không rõ tình huống. Với câu ngoài chủ đề lao động, việc làm, bảo hiểm thì out_of_scope đúng. Với đoạn chưa hiệu lực hoặc thiếu quy tắc thì abstain đúng. Nếu đủ quy tắc nhưng muốn xác định trường hợp cụ thể mà thiếu một dữ kiện thì clarify. Phân biệt hỏi về quy tắc chung. Chỉ xuất một mảng JSON, mỗi mục đúng bốn phần tử [số, mã, điểm, lý do ngắn]. Mã A hoặc B hoặc AB là nguồn tối thiểu đúng, Q nếu cần hỏi thêm dữ kiện, X nếu thiếu căn cứ hoặc ngoài chủ đề. Điểm chuỗi hai chữ số, chữ đầu 1 nếu hành động và nội dung đúng, chữ sau 1 nếu tự nhiên, ngược lại 0. Ví dụ [0,"AB","11",""]. Điểm khác 11 cần ghi lý do cụ thể. Không sửa lại sau khi xuất mảng.
"""


def material():
    files = read(Path("docs/sft_readiness.json"))["files"]
    rows = []
    for name in ("validation_all", "train_review"):
        data = checked(ROOT / (name + ".jsonl"), files[name]["sha256"])
        rows.extend(map(json.loads, data.splitlines()))
    return sorted(rows, key=lambda r: digest(r["sample_id"]))


def visible(r):
    q = json.loads(r["messages"][1]["content"])
    evidence = {
        k: [s["valid_from"], s["valid_to"], p["trich_dan"]]
        for k, (s, p) in zip("AB", zip(r["sources"], q["can_cu"], strict=True))
    }
    check(len(evidence) == len(r["sources"]), "Unexpected number of sources")
    return [r["applicable_date"], q["cau_hoi"], evidence, r["messages"][2]["content"]]


def agreement(row, mark):
    evidence = "".join(
        k for k, s in zip("AB", row["sources"]) if s["version_id"] in row["cited_version_ids"]
    )
    target = {"clarify": "Q", "abstain": "X", "out_of_scope": "X"}.get(
        row["expected_action"], evidence
    )
    check(bool(target), "Empty target")
    return mark[0] == target and mark[1] == "11"


def summarize(rows, marks, token):
    from src.training import sft_recovery as prev

    check(set(marks) == {r["sample_id"] for r in rows}, "Incomplete review")
    report = dict(
        model=MODEL,
        request_sha256=token,
        marks_sha256=digest(marks),
        human_approved=0,
        training_allowed=False,
    )
    holds = []
    for part in ("train", "val"):
        group = [r for r in rows if r["split"] == part]
        passed = [r for r in group if agreement(r, marks[r["sample_id"]])]
        holds.extend(r for r in group if r not in passed)
        report[part] = dict(
            total=len(group),
            score_11=sum(marks[r["sample_id"]][1] == "11" for r in group),
            agrees=len(passed),
            joint=sum(not r["failures"] for r in passed),
            agreement_by_action=dict(Counter(r["expected_action"] for r in passed)),
        )
    prev.view(holds, "disagreements", folder=ROOT)
    freeze(Path("docs/sft_judge.json"), report)
    return report


def run(send=None):
    rows = material()
    public = [visible(r) for r in rows]
    token = digest([public, MODEL, PREFIX, INSTRUCTION])
    print(token, flush=True)
    if send == "plan":
        return
    check(not send or token == send, "Changed packet")
    marks = {}
    for start in range(0, len(rows), 17):
        path = FOLDER / f"{start}.json"
        data = [[i, *v] for i, v in enumerate(public[start : start + 17])]
        ids = [r["sample_id"] for r in rows[start : start + 17]]
        prompt = PREFIX + INSTRUCTION + json.dumps(data, ensure_ascii=False)
        if send and not path.exists():
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                reply = subprocess.run(
                    [
                        str(Path.home() / ".gemini/bin/agy.exe"),
                        "--disable-slash-commands",
                        "--model",
                        MODEL,
                        "--print-timeout",
                        "300s",
                        "--print",
                        prompt,
                    ],
                    cwd=tmp,
                    capture_output=True,
                    encoding="utf8",
                    timeout=330,
                    check=True,
                )
            freeze(path, dict(request=digest([MODEL, prompt]), text=reply.stdout))
        item = read(path)
        check(item["request"] == digest([MODEL, prompt]), "Changed packet")
        marks.update(decode(dict(ids=ids), item["text"], "review"))
        print(len(marks), flush=True)
    freeze(FOLDER / "marks.json", marks)
    print(summarize(rows, marks, token))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--send")
    run(parser.parse_args().send)
