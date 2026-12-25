"""Collect independent review notes for revisions. These are never Gold receipts."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from src.training import silver_repairs as repairs, sft_judge as judge
from src.training.sft_pilot_d31 import check
from src.training.teacher_pilot import digest, freeze, read

ROOT = repairs.ROOT
MODEL = "gemini-4-neon-medium"


def critique(send=None):
    rows = read(ROOT / "children.json")
    check(digest(rows) == read(Path("docs/silver_repairs.json"))["digest"], "Changed repairs")
    return review_rows(ROOT, rows, send)


def review_rows(folder, rows, send):
    refs = [r["sample_id"] for r in rows]
    public = [
        [
            i,
            *judge.visible(
                r | dict(applicable_date=json.loads(r["messages"][1]["content"])["ngay_hoi"])
            ),
        ]
        for i, r in enumerate(rows)
    ]
    prompt = judge.PREFIX + judge.INSTRUCTION + json.dumps(public, ensure_ascii=False)
    token = digest([MODEL, prompt, refs])
    print(token, flush=True)
    dest = folder / "critique.json"
    if send:
        check(send == token, "Wrong revisions")
        if not dest.exists():
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                proc = subprocess.run(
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
                )
            check(proc.returncode == 0, "Unavailable")
            freeze(dest, dict(token=token, raw=proc.stdout))
    if dest.exists():
        result = read(dest)
        check(result["token"] == token, "Request mismatch")
        marks = judge.decode(dict(ids=refs), result["raw"], "review")
        freeze(folder / "marks.json", marks)
        return marks


NOTES = {
    "T05": "Đã sửa đúng số 2 nhưng liên kết tình huống và nội dung khoản chưa qua NLI.",
    "T10": "Bản sửa giữ đúng khoản 1, 2, 3 nhưng chưa đạt ngưỡng hỗ trợ tự động.",
    "T12": "Cách viết mới phân biệt hợp đồng và việc làm thực tế. Câu thứ hai bị bộ kiểm tra đánh dấu mâu thuẫn.",
    "V12": "Kế hoạch chưa rõ hành động và bên phối hợp. Câu hỏi mở cho phép cả hai hoạt động.",
    "V25": "Nêu đủ năm nhóm dữ liệu, không còn liệt kê người lao động như một cơ sở dữ liệu riêng.",
    "V28": "Tên cụ thể cần thiết để kiểm tra danh mục nêu đích danh. Không xét điều kiện cấp quyền.",
    "V32": "Hai điều được dẫn chưa có nội dung trong ngữ cảnh. Không thể liệt kê sự kiện từ riêng công thức.",
    "V34": "Phục hồi phạm vi quyền hạn nhưng chưa đạt ngưỡng hỗ trợ NLI.",
    "V36": "Khoản 1 Điều 61 chưa có trong ngữ cảnh. Đúng khi từ chối xác định trần phạt.",
    "D01": "Công việc nêu trong thông báo là dữ kiện thực tế giúp xác định mối liên quan của doanh nghiệp.",
    "D02": "Vẫn yêu cầu người dùng tự chọn mốc pháp lý. Cần hỏi tình trạng hưởng của thân nhân.",
    "D03": "Tên chế độ giúp xác định có phải bảo hiểm thất nghiệp theo khoản 2.",
    "D05": "Hỏi về kết luận đã có của cơ quan xử lý, không yêu cầu người hỏi tự định tội.",
    "D06": "Bao gồm cả bỏ hẳn nghĩa vụ và phân biệt cố ý sau thông báo.",
    "D09": "Câu hỏi giới hạn ở khoản 1. Cần biết báo cáo đã gửi hay chưa.",
    "B27": "Đã nêu văn bản và đúng nơi nhận nhưng phản hồi chưa qua NLI.",
    "L041": "Chỉ điểm b khoản 1 chứa đúng số 7.500.000. Trích nguyên điểm đó, bỏ phương án 37.500.000.",
}


def decide(marks):
    from src.training import silver_review as review

    rows = read(ROOT / "children.json")
    tokens = read(Path("docs/silver_repairs.json"))
    check(
        digest(rows)
        == tokens["digest"]
        == "735d1fd999b84c73090f944ee38c57dcb56724cab8f4d939323a893ef5d8fa67",
        "Changed children",
    )
    decisions = []
    for r in rows:
        key = r["alias"]
        opinion = marks[r["sample_id"]]
        action = r["messages"][-1]["content"].split("\n", 1)[0]
        check(judge.agreement(r | dict(expected_action=action), opinion), "Unexpected disagreement")
        accepted = not r["failures"] and key != "D02"
        decisions.append(
            dict(
                sample_id=r["sample_id"],
                parent_sample_id=r["parent_sample_id"],
                content_sha256=digest(r["messages"]),
                context_sha256=digest(r),
                role=r["role"],
                split=r["split"],
                sources=r["sources"],
                author="Codex",
                reviewer="Codex",
                self_review=True,
                reviewed_at="2026-12-24T12:10:28+07:00",
                critiques={MODEL: opinion},
                decision="accept" if accepted else "hold",
                reason=NOTES[key],
                checks=r["validation_scores"],
                review_status="ai_reviewed" if accepted else "hold",
                human_approved=False,
                training_allowed=False,
            )
        )
    ledger = dict(schema="silver-v2.2-repairs-1", records=decisions)
    review.validate(ledger, {r["sample_id"]: r for r in rows}, digest(ledger))
    freeze(ROOT / "ledger.json", ledger)
    freeze(
        Path("docs/silver_recheck.json"),
        dict(
            ledger_sha256=digest(ledger),
            reviews=len(rows),
            model=MODEL,
            critique_sha256=digest(marks),
            accepted=sum(m["decision"] == "accept" for m in decisions),
            held=[
                r["alias"] for r, m in zip(rows, decisions, strict=True) if m["decision"] == "hold"
            ],
            training_allowed=False,
            human_approved=0,
        ),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--send")
    results = critique(cli.parse_args().send)
    if results:
        decide(results)
