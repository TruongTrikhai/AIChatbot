"""A second reading of a written answer against the law that was shown.

The model names the deciding clause in the law's own words and says whether the answer agrees
with it. A pass is not a proof: the same kind of model wrote the answer.
"""

import json

TOKENS = 2500
GRAMMAR = r"""root ::= "{\"khoan\":" text ",\"ly_do\":" text ",\"ket_luan\":" verdict "}"
text ::= "\"" [^"\\\n]{2,300} "\""
verdict ::= "\"dung\"" | "\"sai\"" | "\"khong_co_can_cu\""
"""
SYSTEM = """Bạn soát lại câu trả lời của người khác về pháp luật lao động. Câu trả lời có thể sai. Chỉ dựa vào trích đoạn luật được cung cấp.

Làm theo thứ tự:
1. Tự đọc câu hỏi và trích đoạn trước, tìm khoản, điểm quyết định cho đúng người và đúng việc được hỏi. Nếu có khoản riêng cho đối tượng hoặc hoàn cảnh này thì khoản riêng thắng quy tắc chung.
2. So câu trả lời với khoản đó: có hay không, con số, thời hạn, tỷ lệ, ai phải làm, và mọi điều kiện hoặc ngoại lệ được nêu thêm.

Kết luận:
- dung: mọi ý của câu trả lời khớp với trích đoạn. Diễn đạt khác, viết ngắn, thiếu số điều hoặc phép tính đúng vẫn là dung.
- sai: có ý trái với khoản quyết định, lấy số hoặc quy tắc của việc khác, hoặc nói luật không quy định trong khi trích đoạn có quy định.
- khong_co_can_cu: có ý mà trích đoạn không nói, làm người hỏi hiểu khác đi.

Trả về một JSON: khoan (chép nguyên văn phần của trích đoạn quyết định câu trả lời, tối đa 40 từ), ly_do (một câu ngắn), ket_luan."""
# Invented rules, so that no example repeats a law or a test question.
_LAW = """[Quy chế mẫu, Điều 4]
1. Người thuê kho trả phí 500.000 đồng một tháng.
2. Người thuê kho từ 65 tuổi trở lên trả 300.000 đồng một tháng.

[Quy chế mẫu, Điều 7]
1. Hợp đồng thuê kho có thời hạn tối đa 12 tháng.
2. Hợp đồng thuê bãi xe có thời hạn tối đa 36 tháng."""
SHOTS = (
    ("Ông tôi 70 tuổi thuê kho ở đây, mỗi tháng trả bao nhiêu?", "500.000 đồng một tháng.",
     "Người thuê kho từ 65 tuổi trở lên trả 300.000 đồng một tháng.",
     "Người 70 tuổi theo khoản riêng cho người từ 65 tuổi, không theo mức chung.", "sai"),
    ("Hợp đồng thuê kho dài nhất bao lâu?", "Tối đa 12 tháng, tức một năm.",
     "Hợp đồng thuê kho có thời hạn tối đa 12 tháng.", "Con số và đối tượng khớp.", "dung"),
    ("Hợp đồng thuê kho dài nhất bao lâu?", "Tối đa 36 tháng.",
     "Hợp đồng thuê kho có thời hạn tối đa 12 tháng.", "36 tháng là của bãi xe, không phải kho.", "sai"),
    ("Tôi 30 tuổi, thuê kho thì trả bao nhiêu?", "500.000 đồng một tháng, nhưng được miễn tháng đầu.",
     "Người thuê kho trả phí 500.000 đồng một tháng.", "Trích đoạn không nói miễn tháng đầu.", "khong_co_can_cu"),
)


def _ask(law, question, answer):
    return f"Trích đoạn luật:\n{law}\n\nCâu hỏi: {question}\n\nCâu trả lời cần soát: {answer}"


def render(record):
    """`record` has the shown law, the question and the answer."""
    messages = [dict(role="system", content=SYSTEM)]
    for question, answer, clause, why, verdict in SHOTS:
        reply = json.dumps(dict(khoan=clause, ly_do=why, ket_luan=verdict), ensure_ascii=False, separators=(",", ":"))
        messages += [dict(role="user", content=_ask(_LAW, question, answer)), dict(role="assistant", content=reply)]
    return messages + [dict(role="user", content=_ask(record["can_cu"], record["cau_hoi"], record["tra_loi"]))]


UNREADABLE = "Lần soát không đọc được."


def parsed(reply):
    """(clause, reason, verdict). Raises ValueError if unreadable."""
    text = reply.split("</think>")[-1]
    try:
        found = json.loads(text[text.index("{"): text.rindex("}") + 1])
        return found["khoan"].strip(), found["ly_do"].strip(), found["ket_luan"]
    except (LookupError, TypeError, AttributeError) as problem:
        raise ValueError("Unexpected check") from problem


def read(reply):
    """Why the answer should not be used, or an empty string when the check found no fault.

    Whether the named clause is really in the shown law is not a reason to stop: on 141 new
    questions that rule stopped three correct answers and no wrong one.
    """
    try:
        _, why, verdict = parsed(reply)
    except ValueError:
        return UNREADABLE
    return "" if verdict == "dung" else why or verdict
