"""Find a fact that the law branches on and the user did not give.

The answer step picks one case without saying so. Here the model lists what the deciding clause
branches on, the result of each case, and the user's own words for the case. Code does not trust
the last part: words that are not in the question count as "not said".

An experiment that did not work, see docs/router_d35.md. `Baseline` does not use it.
"""

import json
import re

from src.rag.query_rewriter import normalize

LIMIT = 3
GRAMMAR = r"""root ::= "[" (item ("," item){0,2})? "]"
item ::= "{\"dieu\":" text ",\"truong_hop\":[" case ("," case){1,5} "],\"loi_nguoi_hoi\":" words ",\"so\":" [0-6] "}"
case ::= "{\"khi\":" text ",\"thi\":" text "}"
text ::= "\"" [^"\\\n]{2,120} "\""
words ::= "\"" [^"\\\n]{0,120} "\""
"""
SYSTEM = """Bạn soát một câu trả lời pháp luật lao động. Đầu vào gồm trích đoạn luật, câu hỏi và câu trả lời nháp. Câu trả lời nháp có thể đã tự đoán một điều mà người hỏi chưa nói. Tìm những điều đó.

Xét khoản, điểm quyết định câu trả lời. Chỉ liệt kê một điều khi đủ cả ba:
1. Trích đoạn ghi rõ từ hai trường hợp trở lên theo điều đó.
2. Các trường hợp cho người hỏi này kết quả khác nhau về đúng điều được hỏi.
3. Người hỏi có thể rơi vào hơn một trường hợp, dựa trên những gì họ kể.
Không liệt kê điều người hỏi đang hỏi, điều chỉ là thủ tục, hoặc điều kiện chung mà người hỏi hiển nhiên đã đáp ứng.

Với mỗi điều ghi: dieu (tên ngắn của dữ kiện), truong_hop (mỗi trường hợp gồm khi và thi, thi là kết quả với người hỏi, giữ đúng con số trong luật), loi_nguoi_hoi (chép nguyên văn vài chữ trong câu hỏi cho biết trường hợp của họ, để trống "" nếu câu hỏi không có chữ nào nói điều đó), so (lời đó chứng tỏ trường hợp thứ mấy, ghi 0 nếu lời đó không cho biết trường hợp nào).
Trả về một danh sách JSON, tối đa 3 mục. Trả về [] nếu không có điều nào."""
# Invented rules and questions, so that no example repeats a law or a test question.
_LAW = """[Quy chế mẫu, Điều 4]
1. Người thuê kho trả phí theo diện tích:
a) 200.000 đồng một tháng với kho dưới 10 m2;
b) 500.000 đồng một tháng với kho từ 10 m2 trở lên.
2. Người thuê trả phí chậm nhất ngày 05 hằng tháng."""
SHOTS = (
    (_LAW, "Tôi thuê kho ở đây thì mỗi tháng trả bao nhiêu?", "200.000 đồng một tháng.",
     '[{"dieu":"diện tích kho","truong_hop":[{"khi":"kho dưới 10 m2","thi":"200.000 đồng một tháng"},'
     '{"khi":"kho từ 10 m2 trở lên","thi":"500.000 đồng một tháng"}],"loi_nguoi_hoi":"","so":0}]'),
    (_LAW, "Kho của tôi 25 mét vuông, mỗi tháng trả bao nhiêu?", "500.000 đồng một tháng.",
     '[{"dieu":"diện tích kho","truong_hop":[{"khi":"kho dưới 10 m2","thi":"200.000 đồng một tháng"},'
     '{"khi":"kho từ 10 m2 trở lên","thi":"500.000 đồng một tháng"}],"loi_nguoi_hoi":"25 mét vuông","so":2}]'),
    (_LAW, "Tôi thuê kho, hạn trả phí hằng tháng là ngày nào?", "Chậm nhất ngày 05 hằng tháng.", "[]"),
)


def _ask(law, question, draft):
    return f"Trích đoạn luật:\n{law}\n\nCâu hỏi: {question}\n\nCâu trả lời nháp: {draft}"


def render(record):
    """`record` has the shown law, the question and the draft answer."""
    messages = [dict(role="system", content=SYSTEM)]
    for law, question, draft, reply in SHOTS:
        messages += [dict(role="user", content=_ask(law, question, draft)), dict(role="assistant", content=reply)]
    return messages + [dict(role="user", content=_ask(record["can_cu"], record["cau_hoi"], record["nhap"]))]


def _words(text):
    return re.findall(r"\w+", normalize(text))


def gaps(reply, question):
    """Facts with different results that the question does not state. Raises ValueError if unreadable."""
    items, asked = json.loads(reply), " ".join(_words(question))
    if not isinstance(items, list):
        raise ValueError("Not a list")
    result = []
    for item in items[:LIMIT]:
        try:
            cases = [(c["khi"].strip(), c["thi"].strip()) for c in item["truong_hop"]]
            name, said, number = item["dieu"].strip(), item["loi_nguoi_hoi"], item["so"]
            quote = " ".join(_words(said))
        except (KeyError, TypeError, AttributeError) as problem:
            raise ValueError("Unexpected item") from problem
        real = quote and f" {quote} " in f" {asked} "
        if real and number:
            continue
        if len({" ".join(_words(then)) for _, then in cases}) > 1:
            result.append((name, tuple(cases)))
    return result
