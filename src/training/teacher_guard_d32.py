"""Development heuristics for two-excerpt D32 diagnostics only."""

from datetime import date, datetime
import json
import re

from src.training import teacher_review as review
from src.training.sft_pilot_d31 import check


def individual(question):
    """Screen case-specific requests for a follow-up, not every first-person question."""
    q = question.lower()
    return bool(
        re.search(
            r"\b(tôi|mình|chúng em|bên em|của em|chỗ em|em|gia đình|đơn vị đang|công ty đang|hai bên đã)\b",
            q,
        )
        and re.search(
            r"\b(chưa|thuộc|còn|đã|vi phạm|đúng|đủ|áp dụng|vượt|chính xác|được hưởng|hay|trường hợp|có thể|bị cấm)\b",
            q,
        )
        and not re.search(
            r"\b(bao lâu|lúc nào|khi nào|bao nhiêu|thế nào|bằng cách nào|với ai|quy định chung)\b",
            q,
        )
    )


SOURCE = re.compile(
    r"([AB]) \(hiệu lực từ (\d{4}-\d\d-\d\d), đến trước (\d{4}-\d\d-\d\d|chưa xác định)\)\. (.+)"
)


def context(prompt):
    header, a, b, last = prompt.splitlines()
    check(
        header.startswith("Ngày hỏi ") and last.startswith("Câu hỏi: "), "Invalid diagnostic prompt"
    )
    q = last.removeprefix("Câu hỏi: ")
    dates = re.findall(r"\b\d{1,2}/\d{1,2}/\d{4}\b", q)
    check(len(dates) <= 1, "Ambiguous event date")
    when = datetime.strptime(
        dates[0] if dates else header.removeprefix("Ngày hỏi "), "%d/%m/%Y"
    ).date()
    sources = {}
    for key, line in zip("AB", [a, b], strict=True):
        match = SOURCE.fullmatch(line)
        check(match and match[1] == key, "Invalid diagnostic excerpt")
        start = date.fromisoformat(match[2])
        end = date.max if match[3] == "chưa xác định" else date.fromisoformat(match[3])
        check(start < end, "Invalid interval")
        if start <= when < end:
            sources[key] = re.sub(r"^\d+\.\s*", "", match[4])
    return q, when, sources


def phrases(text):
    words = re.findall(r"\w+", text.casefold().replace("bhxh", "bảo hiểm xã hội"))
    return {tuple(words[i : i + n]) for n in [2, 3, 4] for i in range(len(words) - n + 1)}


def support(q, text, sources):
    """Count distinctive contiguous phrases shared by a candidate and each source."""
    a, b = [phrases(sources[k]) for k in "AB"]
    query, answer = phrases(q), phrases(text)
    return [
        sum(len(x) - 1 for x in unique & answer) + sum(len(x) - 1 for x in unique & query)
        for unique in (a - b, b - a)
    ]


def select_refs(q, answer, sources):
    refs = answer["sources"]
    a, b = support(q, answer["text"], sources)
    if refs == "AB" and re.search(r"cả hai|từng bước|mỗi bước", q.lower()):
        return refs
    if refs in ("A", "B") and max(a, b) >= 4 * (min(a, b) + 1):
        return "A" if a > b else "B"
    if refs == "AB" and min(a, b) == 0 and max(a, b) >= 10:
        return "A" if a > b else "B"
    if refs in ("A", "B") and min(a, b) >= 20:
        return "AB"
    return refs


def excerpt(q, text, refs, sources):
    """Prefer intact short statements. Never crop an exception to fit the word budget."""
    parts = []
    for key in refs:
        src = sources[key]
        if src.startswith("Điều "):
            return text
        sentences = re.split(r"(?<=\.)\s+", src)
        if len(sentences) > 1:
            if any(
                re.search(r"\b(trừ|ngoại lệ|tuy nhiên|nhưng)\b", s.lower()) for s in sentences[1:]
            ):
                return text
            hits = phrases(q) | phrases(text)
            if any((phrases(s) - phrases(sentences[0])) & hits for s in sentences[1:]):
                return text
            src = sentences[0]
        if not src.endswith(".") or not phrases(src) & (phrases(text) | phrases(q)):
            return text
        parts.append(src)
    candidate = " ".join(parts)
    return candidate if len(candidate.split()) <= 65 else text


def stop(message):
    return dict(action="abstain", sources="", text=message)


def fact_question(question, body):
    """Ask for factual prerequisites, never infer entitlement from a source condition.

    Development heuristics for the D32 vocabulary. Tokens must be grounded in the
    supplied rule as well as the topic. This is not a general eligibility solver.
    """
    q = question.lower()
    if (
        re.search(r"\b(giá trị|bình đẳng)\b", q)
        and "giá trị như nhau" in body
        and "giá trị như nhau" not in q
    ):
        return "Các công việc được so sánh có giá trị như nhau không?"
    if "tuổi" in body and not re.search(r"\d+\s*(?:tháng )?tuổi", q):
        if "con" in q or "bé" in q:
            return "Vào thời điểm cần xét, con bạn được bao nhiêu tháng tuổi?"
        if "tuổi" in q or "chưa thành niên" in q:
            return "Vào thời điểm cần xét, bạn bao nhiêu tuổi?"
    if "hợp đồng" in q and "hiệu lực" in q and "giao kết" in body:
        return "Hai bên giao kết ngày nào và có thỏa thuận hay quy định riêng về ngày có hiệu lực không?"
    if "nghỉ" in q and "nghỉ hằng năm" in body and "tôi nghỉ hằng năm" not in q:
        return "Bạn nghỉ theo chế độ nghỉ hằng năm hay theo chế độ khác?"
    if (
        "ca" in q.split()
        and re.search(r"nghỉ ít nhất \d+ giờ", body)
        and not re.search(r"\d+ giờ", q)
    ):
        return "Từ lúc kết thúc ca trước đến khi bắt đầu ca sau, bạn được nghỉ bao nhiêu giờ?"
    if (
        "ngưỡng" in q
        and re.search(r"từ \d+ người lao động", body)
        and not re.search(r"\d+ người", q)
    ):
        return "Tổng số người lao động mà đơn vị đang sử dụng là bao nhiêu?"
    if "thời hạn" in q and re.search(r"tối đa (?:là )?\d+ tháng", body) and "tháng" not in q:
        return "Thời hạn dự kiến là bao nhiêu tháng?"
    if "trở lại làm việc" in body and "nộp" in q:
        return (
            "Bạn trở lại làm việc ngày nào sau đợt nghỉ?"
            if "hôm nay" in q
            else "Bạn trở lại làm việc và nộp hồ sơ vào những ngày nào?"
        )
    if "bắt đầu" in q and "ngày nhận" in body:
        if "danh sách" in q:
            return "Cơ quan giải quyết đã nhận danh sách theo quy định chưa và nhận vào ngày nào?"
        return "Bên tiếp nhận đã nhận đủ giấy tờ theo quy định chưa, nếu rồi thì vào ngày nào?"
    if "đào tạo" in q and "chuyển" in q and "nghề khác" in body:
        return "Sau điều chuyển, bạn tiếp tục làm nghề cũ hay chuyển sang nghề khác?"
    if "kiểm toán" in q and "định kỳ" in body and "đột xuất" in body:
        return "Đây là đợt kiểm toán định kỳ hay đột xuất theo yêu cầu?"
    if "thẩm quyền" in q and "quyết định" in body:
        return "Người ra quyết định giữ chức danh gì, ở cấp nào?"
    if (
        "trách nhiệm" in q
        and "người sử dụng lao động" in body
        and "người lao động có trách nhiệm" in body
    ):
        return "Bạn hỏi với tư cách người lao động hay người sử dụng lao động?"
    if "hỏi ý kiến" in q and "quyền và lợi ích" in body:
        return (
            "Việc này có liên quan đến quyền và lợi ích của nhóm người lao động bạn đề cập không?"
        )
    # Reuse the actual conditional clause rather than guessing the missing fact.
    for clause in re.findall(r"\bnếu ([^.;]{8,100}?) thì\b", body):
        if "tham gia lao động" in clause and "nghề" in clause and "nghề" in q:
            return "Trong thời gian học hoặc tập nghề, bạn có trực tiếp làm việc hoặc tham gia lao động không?"
        if clause.startswith("không ") and "kỷ luật" in q and "vi phạm" in clause:
            return f"Sau lần xử lý đó, bạn có {clause.removeprefix('không ')} không?"
    return None


def numbers(text):
    return {int(n) for n in re.findall(r"\d+", text)}


def selection(row):
    if not row or row["truncated"]:
        return ""
    try:
        obj = json.loads(row["raw"], object_pairs_hook=review.unique_fields)
    except ValueError:
        return ""
    if isinstance(obj, dict) and set(obj) == {"sources"} and obj["sources"] in ("A", "B", "AB"):
        return obj["sources"]
    return ""


def retry(q, selected, sources):
    """Only reconsider a generic, non-numeric question with explicit textual support."""
    if selected not in ("A", "B") or individual(q) or numbers(q):
        return None
    if not re.search(r"^(điều kiện|khi nào|khi |thời điểm)", q.lower()):
        return None
    scores = dict(zip("AB", support(q, "", sources), strict=True))
    src = sources[selected]
    other = "A" if selected == "B" else "B"
    if scores[other] or not scores[selected]:
        return None
    if scores[selected] < 10 and not (q.lower().startswith("khi nào") and "nếu " in src.lower()):
        return None
    text = excerpt(q, "", selected, sources)
    if text:
        return dict(action="answer", sources=selected, text=text)
    return None


def guard(prompt, answer, ask=None, selected=""):
    q, when, sources = context(prompt)
    if not sources:
        return stop(
            f"Cả hai đoạn đều không có hiệu lực vào ngày {when:%d/%m/%Y}. Cần bổ sung căn cứ áp dụng vào ngày đó."
        )
    if len(sources) < 2:
        return stop(
            f"Cần kiểm tra lại căn cứ cho ngày {when:%d/%m/%Y} vì một đoạn nằm ngoài thời gian hiệu lực."
        )
    body = " ".join(sources.values()).lower()
    purpose = re.search(
        r"\bđể (?:thực hiện |tham gia )?([^,?.]+?)(?: thì | có |[,.?]|$)", q.lower()
    )
    if purpose and len(purpose[1].split()) >= 3 and not phrases(purpose[1]) & phrases(body):
        return stop(
            f"Hai đoạn chưa quy định cụ thể về trường hợp {purpose[1]}. Cần thêm căn cứ cho trường hợp này."
        )
    if (
        answer["action"] == "answer"
        and re.search(r"\bbao nhiêu\b", q.lower())
        and numbers(answer["text"]) - numbers(body + " " + q)
    ):
        return stop("Hai đoạn chưa cung cấp số liệu để xác định mức được hỏi.")
    if (
        ask
        and individual(q.lower().replace("tham gia đình công", "đình công"))
        and not re.search(r"vừa .+ vừa ", q.lower())
    ):
        fact = fact_question(q, body)
        if fact:
            return dict(action="clarify", sources="", text=fact)
        if ask["truncated"] or not ask["raw"].endswith("?") or len(ask["raw"].split()) > 65:
            return stop("Chưa xác định được dữ kiện cần đối chiếu cho trường hợp này.")
        return dict(
            action="clarify",
            sources="",
            text=re.sub(r"\b[Tt]ôi\b", lambda m: "Bạn" if m[0] == "Tôi" else "bạn", ask["raw"]),
        )
    if answer["action"] == "clarify" and "?" not in answer["text"]:
        return stop("Chưa có đủ căn cứ để trả lời. " + answer["text"])
    if answer["action"] == "abstain":
        return retry(q, selected, sources) or answer
    if answer["action"] != "answer":
        return answer
    if answer["sources"] not in ("A", "B", "AB"):
        return stop("Chưa xác định được đoạn làm căn cứ.")
    refs = select_refs(q, answer, sources)
    if (
        refs == "AB"
        and selected in ("A", "B")
        and not re.search(
            r"\b(và|cả hai|mỗi bước|từng|so sánh|khác gì|vừa|nếu|phân biệt)\b", q.lower()
        )
    ):
        refs = selected
    text = excerpt(q, answer["text"], refs, sources)
    if numbers(text) - numbers(body + " " + q):
        return stop("Hai đoạn chưa cung cấp đủ số liệu để xác định mức được hỏi.")
    return dict(action="answer", sources=refs, text=text.strip())
