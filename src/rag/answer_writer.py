"""Free-text answers written by a larger model from whole clauses.

The passages, prompt and model settings are those of the locked comparison in
docs/pre_d34.md. The model needs about 10 GB of GPU memory, so `HttpWriter` sends the
request to a rented GPU. `Baseline` quotes one passage as before when no usable answer comes
back, or when a second reading by the same model finds a fault. That stops some wrong answers and
may stop a correct one (docs/answer_check_d36.md).
"""

from dataclasses import dataclass, replace
import http.client
import json
import re
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from src.rag import answer_cases, answer_check, answer_gap
from src.rag.answer_context import Library, place
from src.rag.query_rewriter import rewrite
from src.rag.verifier import Identifier, StrictModel

BUDGET, WHOLE = 3600, 900
POOL, SEEDS, SEED_BUDGET, EXPANSION_BUDGET = 25, 5, 1200, 1200
CONTEXT, MAX_NEW, SHORT = 8192, 3000, 600
RULES = """Bạn trả lời câu hỏi về pháp luật lao động, bảo hiểm xã hội và việc làm Việt Nam. Chỉ dùng các trích đoạn luật được cung cấp, chúng đang có hiệu lực vào thời điểm được hỏi.
- Chọn khoản, điểm đúng với người và hoàn cảnh trong câu hỏi. Bỏ qua trích đoạn nói về đối tượng hoặc việc khác.
- Trả lời thẳng câu hỏi trước: có hay không, bao nhiêu, ai, bao lâu.
- Chỉ nêu thêm điều kiện hoặc ngoại lệ khi trích đoạn ghi rõ, thuộc đúng khoản, điểm đang áp dụng và có thể làm đổi câu trả lời cho chính người hỏi. Nếu không có thì dừng, không viết mục "Ngoại lệ".
- Trước khi viết, đối chiếu từng ý với trích đoạn: ý đó nằm ở khoản, điểm nào và khoản đó có nói về người hỏi không. Bỏ mọi ý không chỉ ra được.
- Câu hỏi có nhiều ý thì trả lời đủ từng ý.
- Giữ đúng con số, tỷ lệ, thời hạn và chữ "ít nhất", "tối đa", "không quá" như trong trích đoạn.
- Không thêm điều trích đoạn không nói. Không nêu ngày hiệu lực nếu không được hỏi. Ý nào không có căn cứ trong trích đoạn thì nói rõ là chưa có căn cứ.
"""
DIRECT = RULES + "Viết tiếng Việt, tối đa 90 từ, chỉ viết câu trả lời."


def renderer(system):
    def render(record):
        text = (
            f"Trích đoạn luật:\n{record['can_cu']}\n\n"
            f"Ngày hỏi: {record['ngay_hoi']}\nCâu hỏi: {record['cau_hoi']}"
        )
        return [dict(role="system", content=system), dict(role="user", content=text)]

    return render


class Source(StrictModel):
    """One article shown to the model."""

    article: str
    doc_number: Identifier
    version_ids: tuple[Identifier, ...]
    source_url: str


class Written(StrictModel):
    text: str
    note: str = ""
    sources: tuple[Source, ...]


@dataclass(frozen=True)
class Reply:
    text: str
    truncated: bool = False


@dataclass(frozen=True)
class Gap:
    """The fact to ask for before an answer can be written, and what each case leads to."""

    fact: str
    cases: tuple[str, ...] = ()


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # The key must not follow a redirect to another host.


class HttpWriter:
    """Qwen3-14B behind llama-server. The question and passages leave this computer."""

    def __init__(self, url, key, *, timeout=180, seed=20261217):
        parts = urlsplit(url)
        local = parts.hostname in {"127.0.0.1", "localhost", "::1"}
        if parts.scheme != "https" and not (parts.scheme == "http" and local):
            raise ValueError("A remote generator needs https")
        if not key:
            raise ValueError("A generator key is required")
        self.url, self.key = url.rstrip("/") + "/v1/chat/completions", key
        self.timeout, self.seed = timeout, seed
        self.open = build_opener(_NoRedirect).open

    def __call__(self, messages, *, thinking=True, max_tokens=MAX_NEW, grammar=None):
        body = dict(
            messages=messages, temperature=0, seed=self.seed, max_tokens=max_tokens,
            chat_template_kwargs=dict(enable_thinking=thinking),
        ) | (dict(grammar=grammar) if grammar else {})
        request = Request(
            self.url, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.key},
        )
        try:
            with self.open(request, timeout=self.timeout) as stream:
                choice = json.load(stream)["choices"][0]
            return Reply(choice["message"]["content"].strip(), choice["finish_reason"] != "stop")
        except (http.client.HTTPException, ValueError, LookupError, TypeError, AttributeError) as e:
            raise OSError("Unreadable generator reply") from e


def _question(plan, dialogue):
    """The user's words, with facts from earlier turns but without added search terms."""
    text = plan.query.original_query
    if not dialogue:
        return text
    return text + plan.query.rewritten_query.removeprefix(rewrite(text).rewritten_query)


def _ranked(plan, hits, expander):
    """Best passages, then their parents and references, then the other candidates."""
    seeds, used = hits[:SEEDS], 0
    while used < len(seeds) and expander.count(
        "\n\n".join(h.chunk["embedding_text"] for h in seeds[: used + 1])
    ) <= SEED_BUDGET:
        used += 1
    extra = expander.expand(
        seeds[:used], plan.applicable_date, parents=True, references=True,
        budget=EXPANSION_BUDGET, max_hops=1, **plan.filters,
    )
    first = [h.chunk["chunk_id"] for h in seeds[:used]] + [c["chunk_id"] for c in extra.chunks]
    return list(dict.fromkeys(first + [h.chunk["chunk_id"] for h in hits]))


def _usable(row, docs, plan, manifest):
    doc = docs.get(row["doc_number"])
    return (
        doc is not None
        and doc.official_source_url == row["source_url"]
        and doc.last_verified_at.isoformat() == row["last_verified_at"]
        and not doc.is_stale(plan.timing.query_date, manifest.stale_after_days)
    )


class AnswerWriter:
    def __init__(self, store, expander, manifest, write, *, check=True):
        self.check = check
        self.store, self.expander, self.manifest, self.write = store, expander, manifest, write
        self.library = Library(store.chunks)

    def evidence(self, plan, hits, question):
        """Chunk ids to show, or none when a shown source is stale or does not match."""
        when, chunks = plan.applicable_date, self.store.chunks
        if any(chunks.get(h.chunk["chunk_id"]) != h.chunk for h in hits):
            return []
        docs = {d.doc_number: d for d in self.manifest.get_effective_documents(when)}
        ranked = _ranked(plan, hits, self.expander)
        if plan.excluded_topics:
            ranked = [
                c for c in ranked
                if (doc := docs.get(chunks[c]["doc_number"])) and set(plan.topics) & set(doc.topics)
            ]
        ids = self.library.select(ranked, question, when, self.expander.count, BUDGET, WHOLE)
        return ids if all(_usable(chunks[c], docs, plan, self.manifest) for c in ids) else []

    def run(self, plan, hits, *, dialogue=False, ask=False):
        """A written answer, a `Gap` when `ask` is on, or None. And the reason."""
        question = _question(plan, dialogue)
        ids = self.evidence(plan, hits, question)
        if not ids:
            return None, "writer_no_evidence"
        shown = self.library.render(ids)
        messages = renderer(DIRECT)(
            dict(can_cu=shown, ngay_hoi=str(plan.timing.query_date), cau_hoi=question)
        )
        if self.expander.count("".join(m["content"] for m in messages)) > CONTEXT - MAX_NEW - 200:
            return None, "writer_context_budget"
        try:
            if ask and (gap := self.gap(shown, question)):
                return gap, "writer_missing_fact"
            reply = self.write(messages)
            reason = problem(reply, shown, question)
            if reason in ("writer_empty", "writer_truncated"):  # all tokens went into thinking
                reply = self.write(messages, thinking=False, max_tokens=SHORT)
                reason = problem(reply, shown, question)
            text = reply.text.strip()
            if reason:
                return None, reason
            fault = self.fault(shown, question, text) if self.check else ""
        except OSError:
            return None, "writer_unavailable"
        if fault:
            return None, "writer_unchecked" if fault == answer_check.UNREADABLE else "writer_failed_check"
        note = self.note(shown, question, text)
        return Written(text=text, note=note, sources=self.sources(ids, text)), "written_answer"

    def gap(self, shown, question):
        """The unstated fact on which the shown law splits, or None."""
        messages = answer_gap.render(dict(can_cu=shown, cau_hoi=question))
        reply = self.write(messages, max_tokens=answer_gap.TOKENS)
        fact, cases = answer_gap.read(reply.text, shown)
        if not fact or problem(replace(reply, text=fact), shown, question):
            return None
        second = self.write(answer_gap.render_second(question, reply.text), max_tokens=answer_gap.SECOND_TOKENS)
        if not answer_gap.needed(second.text):
            return None
        return Gap(fact, () if problem(replace(reply, text="\n".join(cases)), shown, question) else cases)

    def fault(self, shown, question, text):
        """What a second reading finds wrong."""
        messages = answer_check.render(dict(can_cu=shown, cau_hoi=question, tra_loi=text))
        return answer_check.read(self.write(messages, max_tokens=answer_check.TOKENS).text)

    def note(self, shown, question, text):
        """The cases a figure depends on. The answer stands without it."""
        if not re.search(r"\d", text):
            return ""
        messages = answer_cases.render(dict(can_cu=shown, cau_hoi=question, nhap=text))
        try:
            reply = self.write(messages, thinking=False, max_tokens=answer_cases.TOKENS, grammar=answer_cases.GRAMMAR)
            return answer_cases.note(reply.text, question, shown)
        except (OSError, ValueError):
            return ""

    def sources(self, ids, text):
        """Every article shown, closest to the answer first. This is not a proof of support."""
        groups = {}
        for cid in ids:
            row = self.store.chunks[cid]
            groups.setdefault(place(row)[0], []).append(row)
        named, words = _articles(text), _pairs(text)
        ranked = []
        for rows in groups.values():
            head, _, body = self.library.render([r["chunk_id"] for r in rows]).partition("]\n")
            source = Source(
                article=head[1:],
                doc_number=rows[0]["doc_number"],
                version_ids=tuple(dict.fromkeys(r["version_id"] for r in rows)),
                source_url=rows[0]["source_url"],
            )
            ranked.append((bool(named & _articles(head)), len(words & _pairs(body)), source))
        ranked.sort(key=lambda item: item[:2], reverse=True)
        return tuple(source for *_, source in ranked)


ARTICLE = re.compile(r"\bđiều (\d+[a-zđ]?)\b", re.I)


def _articles(text):
    return {a.lower() for a in ARTICLE.findall(text)}


def _pairs(text):
    words = re.findall(r"\w+", text.lower())
    return set(zip(words, words[1:]))


def _runs(text, size=8):
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


OWN_RULES = _runs(RULES)


def problem(reply, shown, question):
    """Faults that code can see. A wrong reading of the law is not one of them."""
    if not reply.text.strip():
        return "writer_empty"
    if reply.truncated:
        return "writer_truncated"
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff]", reply.text):
        return "writer_other_language"
    if _articles(reply.text) - _articles(shown + "\n" + question):
        return "writer_unknown_article"
    if OWN_RULES & _runs(reply.text):
        return "writer_repeats_rules"
    if re.search(r"https?://|<\s*/?[a-z]", reply.text, re.I):
        return "writer_link_or_markup"  # The answer has no use for either, so someone asked for it.
    return ""
