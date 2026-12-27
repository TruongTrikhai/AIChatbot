"""List what a figure in an answer depends on when the user did not say it.

The answer step picks one case without saying so. Here the model lists the cases of the deciding
clause, the result of each and the user's own words for the case. The model often claims that
unrelated words settle the case, so code compares the wording as well.
"""

import json
import re

from src.rag.query_rewriter import normalize

LIMIT, TOKENS = 3, 900
GRAMMAR = r"""root ::= "[" (item ("," item){0,2})? "]"
item ::= "{\"dieu\":" text ",\"truong_hop\":[" case ("," case){1,5} "],\"loi_nguoi_hoi\":" words ",\"so\":" [0-6] "}"
case ::= "{\"khi\":" text ",\"thi\":" text "}"
text ::= "\"" [^"\\\n]{2,220} "\""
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


# Words that do not tell two cases apart.
COMMON = set(
    "và hoặc của có là thì mà khi trong từ đến đủ dưới trên trở lên ít nhất tối đa quá không chưa được bị do vì vào ra cho "
    "với theo ở tại một các những này đó người lao động sử dụng tôi em mình công ty làm việc thời gian ngày tháng năm trước sau".split()
)
REFERENCE = re.compile(r"\b(?:khoản|điều|điểm) \d+\w*")
UNIT = re.compile(r"\d+\s*(%|\w+)")


def _items(reply):
    """(fact, user's words, chosen case, cases). Raises ValueError if unreadable."""
    items = json.loads(reply)
    if not isinstance(items, list):
        raise ValueError("Not a list")
    try:
        return [
            (item["dieu"].strip(), item["loi_nguoi_hoi"].strip(), int(item["so"]),
             tuple(dict.fromkeys((c["khi"].strip(), c["thi"].strip()) for c in item["truong_hop"])))
            for item in items[:LIMIT]
        ]
    except (KeyError, TypeError, AttributeError) as problem:
        raise ValueError("Unexpected item") from problem


def gaps(reply, question):
    """Facts with different results that the question does not state, by the model's own account."""
    asked = f" {' '.join(_words(question))} "
    return [
        (name, cases) for name, said, number, cases in _items(reply)
        if not (number and _words(said) and f" {' '.join(_words(said))} " in asked)
        and len({" ".join(_words(then)) for _, then in cases}) > 1
    ]


def _stated(question, said, number, cases):
    """The user's words single out the chosen case: a telling word, or a quantity in its unit."""
    if not 0 < number <= len(cases):
        return False
    words = [set(_words(when)) - COMMON for when, _ in cases]
    telling = words[number - 1] - set().union(*(w for i, w in enumerate(words, 1) if i != number))
    units = set(UNIT.findall(normalize(cases[number - 1][0])))
    return bool(telling & set(_words(question)) or units & set(UNIT.findall(normalize(said))))


NOTE = "Luật chia mức theo từng trường hợp. Bạn xem mình thuộc trường hợp nào:"


def note(reply, question, shown):
    """What the figure in an answer depends on, or an empty string.

    Shown under the answer instead of a question back, so a needless note does no harm. Only cases
    with different figures count: the others were mostly restatements of the rule. Every figure
    must be in the shown law.
    """
    lines, known = [], set(re.findall(r"\d+", shown))
    for _, said, number, cases in _items(reply):
        figures = [tuple(re.findall(r"\d+(?:[.,]\d+)*", REFERENCE.sub("", normalize(then)))) for _, then in cases]
        if (
            len({f for f in figures if f}) > 1
            and len({when for when, _ in cases}) == len(cases)
            and not any(REFERENCE.search(normalize(when)) for when, _ in cases)
            and all(set(re.findall(r"\d+", when + " " + then)) <= known for when, then in cases)
            and not _stated(question, said, number, cases)
        ):
            lines += [f"- {when[0].upper() + when[1:]}: {then}" for when, then in cases]
    return "\n".join([NOTE, *lines]) if lines else ""
