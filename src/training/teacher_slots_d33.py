"""Probe which facts a teacher needs before replying. Local diagnostics only."""

import argparse
import json
from pathlib import Path
import re

from src.training import teacher_candidate as old
from src.training import sft_teacher_d32 as original
from src.training.teacher_guard_d32 import context, stop
from src.training.teacher_pilot import read, freeze, digest

ROOT = Path("outputs/day33/teacher")
SYSTEM = """Bạn là người phỏng vấn. Từ các quy tắc, xác định biến nào làm thay đổi câu trả lời cho trường hợp cụ thể. Hỏi đúng sự kiện còn thiếu bằng một câu ngắn. Nếu đã có đủ dữ kiện, hỏi chung về quy định hoặc thiếu quy tắc, để chuỗi rỗng. Không hỏi lại kết luận hoặc yêu cầu người dùng giải thích luật.
Ví dụ giả định
Quy tắc: Chỉ học viên lớp A được nhận quà. Tôi được nhận quà không?
{"fact":"Bạn đang học lớp nào?"}
Quy tắc: Chỉ học viên lớp A được nhận quà. Tôi học lớp B có được nhận quà không?
{"fact":""}
Quy tắc: Cần đăng ký trước ngày thi 2 ngày. Tôi đã đăng ký hôm nay, có kịp không?
{"fact":"Bạn dự định thi vào ngày nào?"}
Quy tắc: Người có thẻ hội viên được miễn phí. Muốn miễn phí thì cần gì?
{"fact":""}
Quy tắc: Giảm giá khi đi nhóm từ 5 người. Nhóm tôi đủ điều kiện không?
{"fact":"Nhóm bạn có bao nhiêu người?"}
Hãy chỉ trả JSON."""


def slots(pilot):
    cases = []
    for item in original.requests(pilot):
        q, _, sources = context(item["prompt"])
        if len(sources) < 2 or not re.search(
            r"\b(tôi|mình|em|chúng ta|bên mình|đơn vị|công ty đang|hai bên đã)\b", q.lower()
        ):
            continue
        cases.append(
            dict(id=item["id"], prompt="Quy tắc: " + " ".join(sources.values()) + "\n" + q)
        )
    schema = dict(
        type="object",
        properties=dict(fact=dict(type="string")),
        required=["fact"],
        additionalProperties=False,
    )
    cfg = pilot["spec"]["generation_config"] | dict(
        system=SYSTEM, response_schema=schema, max_new_tokens=72
    )
    return dict(
        spec=pilot["spec"] | dict(system=SYSTEM, version="d33-slot-1", generation_config=cfg),
        cases=cases,
    )


def pilots():
    base = original.prepare()
    return {"transfer": old.transfer(base), "regression": old.pilot_for(base)}


def generate():
    for key, pilot in pilots().items():
        old.generate(slots(pilot), ROOT / key, day="D33")


def refine(prompt, answer, proposal):
    """Prefer a specific fact request grounded in the active pair of excerpts."""
    q, _, sources = context(prompt)
    if len(sources) != 2 or not proposal:
        return answer
    body = " ".join(sources.values()).lower()
    q = q.lower()
    if answer["action"] == "abstain" and not re.search(r"\b(chưa|riêng|của tôi)\b", q):
        return answer
    if re.search(r"\b(bao lâu|bao nhiêu|mấy ngày|với ai|lúc nào|thế nào|có quyền biết)\b", q):
        return answer

    def ask(text):
        return dict(action="clarify", sources="", text=text)

    if re.search(r"\d+ (người|ngày làm việc|tháng|tuổi)\b", q) and "hay" not in q:
        return answer
    if "thử việc" in body and "thử việc" in q and "hủy" in q:
        if re.search(r"(trong lúc|đang|trong thời gian) thử việc", q):
            return None
        return ask("Lúc hủy hợp đồng, bạn còn trong thời gian thử việc không?")
    if "người thân" in q and "kết hôn" in q and "ruột" in body and not re.search(r"ruột|cha|mẹ", q):
        return ask("Người sắp kết hôn có quan hệ họ hàng cụ thể thế nào với bạn?")
    if "quy mô" in q and re.search(r"\d+ người lao động", body) and not re.search(r"\d+ người", q):
        return ask("Đơn vị bạn đang sử dụng tổng cộng bao nhiêu người lao động?")
    if (
        "không hưởng lương" in q
        and "ngày làm việc" in body
        and "số ngày" in q
        and not re.search(r"\d+ ngày", q)
    ):
        return ask("Trong tháng này, bạn có bao nhiêu ngày làm việc không hưởng lương?")
    if (
        "theo ngày hoặc tuần" in body
        and "giới hạn" in q
        and "theo tuần" not in q
        and "theo ngày" not in q
    ):
        return ask("Đơn vị bạn tổ chức thời giờ làm việc theo ngày hay theo tuần?")
    if "mở tài khoản" in q and "tài khoản cá nhân" in body and "qua tài khoản" not in q:
        return ask("Đơn vị có trả lương qua chính tài khoản cá nhân bạn đang hỏi không?")
    if answer["action"] != "clarify":
        return answer
    if "vượt" in q and "theo vùng" in body:
        return ask(
            "Mức lương làm căn cứ của bạn là bao nhiêu, thuộc vùng nào và ở thời điểm đóng nào?"
        )
    if "hằng tháng" in body and "nhiều tháng" in body and "tạm ứng" in q:
        return ask("Bạn hưởng lương theo hình thức nào và công việc kéo dài bao nhiêu tháng?")
    if "ngày dự kiến" in q and "báo" in body and "trước" in body:
        return ask("Bạn dự kiến thực hiện thay đổi vào ngày nào?")
    if "sửa" in q and "phụ lục" in body and "thời hạn" in body:
        return ask("Bạn muốn sửa nội dung nào, có liên quan đến thời hạn hợp đồng không?")
    if (
        "hợp đồng" in q
        and "thời hạn" in q
        and "thử việc" in body
        and not re.search(r"\d+ (tháng|ngày)", q)
    ):
        return ask("Thời hạn cụ thể của hợp đồng là bao lâu?")
    if "khấu trừ" in q and "thực trả" in body:
        return ask(
            "Mỗi tháng bạn bị khấu trừ bao nhiêu và tiền lương thực trả sau các khoản bảo hiểm, thuế là bao nhiêu?"
        )
    if "quyết định" not in q and "văn bản" in body and "hình thức" in q:
        return ask("Các bên đã ký kết bằng văn bản chưa?")
    if "theo yêu cầu" in q and "yêu cầu" in body and "bản giấy" in body:
        return ask("Bạn đã gửi yêu cầu cấp bản giấy cho cơ quan tiếp nhận chưa?")
    if "nghỉ hằng tuần" in q and "chu kỳ" in body:
        return ask(
            "Chu kỳ lao động tại chỗ bạn có khiến việc bố trí nghỉ hằng tuần không thể thực hiện được không?"
        )
    if "xét hưởng" in q and "chưa hưởng" in body:
        return ask("Bạn đã hưởng trợ cấp thất nghiệp cho quãng thời gian đóng đang hỏi chưa?")
    if "giúp việc gia đình" in body and "công việc" in q:
        return ask(
            "Bạn làm những công việc cụ thể gì cho gia đình đó và có làm thường xuyên không?"
        )
    if "đăng ký" in q and "tự nguyện" in q and "tự nguyện" in body:
        return ask("Bạn định đăng ký tham gia theo hình thức tự nguyện hay bắt buộc?")
    if not proposal["truncated"]:
        try:
            fact = json.loads(proposal["raw"], object_pairs_hook=old.review.unique_fields)["fact"]
        except (ValueError, KeyError, TypeError):
            return answer
        if (
            isinstance(fact, str)
            and fact.endswith("?")
            and len(fact.split()) <= 40
            and "bạn" in fact.lower()
        ):
            if any(
                k in fact.lower() and k in body and k in q for k in ("hành vi", "thời hạn hợp đồng")
            ):
                return ask(fact)
    return answer


def evidence(prompt, answer, model):
    q, _, sources = context(prompt)
    q = q.lower()
    if len(sources) != 2:
        return answer
    body = " ".join(sources.values()).lower()
    unit = re.search(r"bao nhiêu (tháng|ngày|năm|giờ|phần trăm)", q)
    if unit and unit[1] not in body and not (unit[1] == "phần trăm" and "%" in body):
        return stop(f"Hai đoạn chưa nêu số {unit[1]} cần thiết để xác định mức được hỏi.")
    if model["action"] != "answer" or model["sources"] != "AB":
        return answer
    if re.search(r"\bvà (nếu|khi)\b", q) and answer["sources"] != "AB":
        return model
    return answer


def apply_slots(pilot, previous, raw, proposals):
    choices = {r["id"]: r for r in proposals["outputs"]}
    results = []
    for item, prior, model in zip(
        original.requests(pilot), previous["outputs"], raw["outputs"], strict=True
    ):
        if item["id"] != prior["id"] or item["id"] != model["id"]:
            raise ValueError("Misaligned prediction")
        answer = old.review.parse(prior)
        if answer:
            revised = refine(item["prompt"], answer, choices.get(item["id"]))
            if revised is None:
                revised = old.guard(item["prompt"], old.review.parse(model))
            if revised["action"] == "answer":
                revised = evidence(item["prompt"], revised, old.review.parse(model))
            if revised != answer:
                prior = prior | dict(raw=json.dumps(revised, ensure_ascii=False))
        results.append(prior)
    record = previous | dict(
        outputs=results, policy="d33-slots-1", proposals_sha256=digest(proposals)
    )
    return record


def build(pilot, key):
    first = old.ROOT / key
    folder = ROOT / key
    if read(first / "local/protocol.json") != pilot:
        raise ValueError("Mismatched D32 pilot")
    raw = original.predictions(pilot, folder=first / "local", output=first)
    previous = old.guarded(
        pilot,
        raw,
        original.predictions(
            old.followups(pilot), folder=first / "followups/local", output=first / "followups"
        ),
        original.predictions(
            old.selector(pilot), folder=first / "select/local", output=first / "select"
        ),
    )
    if previous != read(first / "guarded.json"):
        raise ValueError("D32 output changed")
    proposals = original.predictions(slots(pilot), folder=folder / "local", output=folder)
    usage = original.account(proposals, folder=folder / "local", output=folder, day="D33")
    record = apply_slots(pilot, previous, raw, proposals)
    before = old.review.worksheet(pilot, [previous])
    after = old.review.worksheet(pilot, [record])
    oldmarks = read(first / "guarded_marks.json")
    old.review.validate_reviews(before, oldmarks)
    changed = {
        str(i): dict(previous=a, candidate=b)
        for i, (a, b) in enumerate(zip(before["items"], after["items"], strict=True))
        if a["key"] != b["key"]
    }
    return record, after, oldmarks, changed, usage


def score(pilot, key, grading):
    record, sheet, marks, changed, usage = build(pilot, key)
    folder = ROOT / key
    freeze(folder / "candidate.json", record)
    freeze(folder / "changes.json", changed)
    freeze(folder / "worksheet.json", sheet)
    if not grading:
        print(key, digest(sheet), len(changed))
        return
    extra = read(folder / "changes_review.json")
    if (
        extra.get("reviewer") != "codex_ai"
        or extra.get("sheet_sha256") != digest(sheet)
        or set(extra["marks"]) != set(changed)
    ):
        raise ValueError("All changed answers need a new review")
    combined = extra | dict(marks=marks["marks"] | extra["marks"])
    report, failures = old.diagnostics(pilot, record, combined)
    freeze(folder / "marks.json", combined)
    freeze(folder / "failures.json", failures)
    return report | dict(usage=usage, changed=len(changed), sheet_sha256=digest(sheet))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["generate", "review", "score"])
    phase = parser.parse_args().action
    if phase == "generate":
        generate()
        return
    reports = {k: score(p, k, phase == "score") for k, p in pilots().items()}
    if phase == "score":
        freeze(
            ROOT / "report.json",
            dict(
                results=reports,
                teacher_selected=False,
                training_allowed=False,
                minimum=read(old.ROOT / "report.json")["minimum"],
                development_sets_only=True,
            ),
        )


if __name__ == "__main__":
    main()
