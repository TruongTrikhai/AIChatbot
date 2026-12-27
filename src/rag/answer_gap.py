"""Before an answer is written: does the law split by a fact the user has not given?

The router sees only the question, so it cannot know which facts a clause depends on. Here the
larger model has the passages. An unreadable reply counts as no gap, and the answer is written.
"""

import re

TOKENS, SECOND_TOKENS = 2500, 1500
SYSTEM = """Bạn kiểm tra xem câu hỏi về luật lao động, bảo hiểm đã đủ dữ kiện để trả lời chưa. Chỉ dựa vào trích đoạn luật.
Cách làm: tìm khoản, điểm trả lời đúng điều được hỏi. Xem khoản đó có chia thành các trường hợp cho kết quả khác nhau (khác con số, thời hạn, hoặc có/không) hay không. Nếu có, xem người hỏi đã nêu, hoặc đã ngầm cho biết, mình thuộc trường hợp nào chưa.
Trả lời đúng một dòng gồm các kết quả có thể xảy ra với chính người hỏi:
một|<kết quả>  khi chỉ có một kết quả.
nhiều|<dữ kiện quyết định>|<trường hợp 1: kết quả; trường hợp 2: kết quả>  khi những người khác nhau cùng gửi đúng câu hỏi này sẽ nhận kết quả khác nhau theo quy định chính của luật."""
# The first reading also splits by facts that the user stated, or that the question is about.
SECOND = """Hệ thống định hỏi lại người dùng vì luật chia trường hợp. Kiểm tra xem có cần hỏi không. Trả lời đúng một từ:
rõ: câu hỏi đã nêu hoặc đã ngầm cho biết người hỏi thuộc trường hợp nào.
chung: người hỏi muốn biết chính quy định, điều kiện hoặc mức ngưỡng đó, nên nêu quy định là trả lời xong.
cần: người hỏi muốn kết quả cho mình mà chưa cho biết thuộc trường hợp nào."""
LINE = re.compile(r"\s*nhiều\s*\|\s*([^|\n]{2,160})(?:\|\s*([^\n]*))?", re.I)


def render(record):
    """`record` has the shown law and the question."""
    text = f"Trích đoạn luật:\n{record['can_cu']}\n\nCâu hỏi: {record['cau_hoi']}"
    return [dict(role="system", content=SYSTEM), dict(role="user", content=text)]


def render_second(question, reply):
    """Ask again whether the fact named in `reply` has to come from the user."""
    fact, _, cases = reply.split("</think>")[-1].strip().partition("|")[2].partition("|")
    text = f"Câu hỏi: {question}\n\nDữ kiện định hỏi: {fact.strip()}\nCác trường hợp: {cases.strip()}"
    return [dict(role="system", content=SECOND), dict(role="user", content=text)]


def needed(reply):
    return "cần" in reply.split("</think>")[-1]


def _numbers(text):
    return {int(n) for n in re.findall(r"\d+", text)}  # the law writes "06 tháng"


def _parts(text):
    """Split at semicolons outside brackets."""
    return [p.strip(" .<>") for p in re.split(r";(?![^()]*\))", text)]


def read(reply, shown=""):
    """The missing fact as the model names it, and the result of each case.

    The cases are left out unless there are two or more, each says when it applies, and every
    figure is in the shown law. Both are empty when nothing is missing.
    """
    found = LINE.match(reply.split("</think>")[-1])
    if not found:
        return "", ()
    cases = [re.sub(r"^trường hợp \d+\s*:\s*", "", p, flags=re.I) for p in _parts(found[2] or "") if p]
    known = _numbers(shown)
    clear = all(re.search(r":|\b(?:nếu|khi)\b", c) and _numbers(c) <= known for c in cases)
    if len(cases) < 2 or not clear or "|" in found[2]:
        cases = []
    return found[1].strip(" .<>"), tuple(c[0].upper() + c[1:] for c in cases)
