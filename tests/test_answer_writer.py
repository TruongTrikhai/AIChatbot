from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from threading import Thread
from unittest.mock import Mock

import pytest

from src.ingestion.manifest import load_legal_manifest
from src.rag.answer_writer import MAX_NEW, HttpWriter, Reply, problem
from src.rag.baseline import WRITTEN_NOTE, Baseline, Response
from src.rag.expansion import Expansion
from src.rag.vector_store import Hit, VectorStore
from src.utils.verifier_cases import source

DAY = date(2026, 12, 21)
QUERY = "Tôi hỏi về tiền lương thử việc."
QUOTE = "Đây là câu thử nghiệm về tiền lương thử việc."
GOOD = Reply(json.dumps(dict(khoan=QUOTE, ly_do="Khớp.", ket_luan="dung"), ensure_ascii=False))
BAD = Reply(json.dumps(dict(khoan=QUOTE, ly_do="Sai mức.", ket_luan="sai"), ensure_ascii=False))
NONE = Reply("[]")
MESSAGES = [dict(role="user", content="Hỏi")]


@pytest.fixture()
def build():
    doc = next(d for d in load_legal_manifest().documents if d.doc_number == "45/2019/QH14")
    row = source(99, QUOTE, doc=doc.doc_number, start="2026-01-01")
    row.update(
        source_url=doc.official_source_url,
        last_verified_at=doc.last_verified_at.isoformat(),
        temporal_scope="document",
        start=0,
        doc_title="Bộ luật Lao động 2019",
        hierarchy_path=["Điều 99"],
        embedding_text=QUOTE,
    )

    def make(write, *, check=False, ask=False, read=None, **changes):
        chunk = row | changes
        store = VectorStore(rows=[chunk])
        store.search = Mock(return_value=[Hit(chunk, 1, {}, {})])
        expand = Mock()
        expand.count.return_value = 20
        expand.expand.return_value = Expansion((), (), "", 0, ())
        generate = Mock(return_value=json.dumps({"chunk_id": chunk["chunk_id"]}))
        return Baseline(store, expand, generate, write=write, check=check, ask=ask, read=read)

    return make


def test_written_answer_names_its_articles_and_is_marked_as_unchecked(build):
    write = Mock(side_effect=[Reply("Ít nhất 85%."), GOOD, NONE])
    pipeline = build(write, check=True)
    result = pipeline.run(QUERY, DAY)
    assert (result.action, result.reason_code) == ("answer", "written_answer")
    assert result.user_reply == (
        "Ít nhất 85%.\nĐiều luật liên quan nhất: Bộ luật Lao động 2019, Điều 99.\n" + WRITTEN_NOTE
    )
    assert result.written.sources[0].version_ids == ("45-2019-QH14_D99_v1",)
    assert not result.claims
    assert Response.model_validate_json(result.model_dump_json()) == result
    assert pipeline.store.search.call_args.kwargs["limit"] == 25
    pipeline.generate.assert_not_called()
    system, user = write.call_args_list[0].args[0]
    assert QUOTE in user["content"] and QUERY in user["content"]


def test_an_answer_lost_in_thinking_is_written_again_without_it(build):
    write = Mock(side_effect=[Reply("", True), Reply("Ít nhất 85%."), NONE])
    result = build(write).run(QUERY, DAY)
    assert result.written.text == "Ít nhất 85%."
    assert write.call_args_list[1].kwargs["thinking"] is False


@pytest.mark.parametrize(
    "reply,reason",
    [
        (OSError("down"), "writer_unavailable"),
        (Reply(""), "writer_empty"),
        (Reply("Ít nhất", True), "writer_truncated"),
        (Reply("Ít nhất 85% 工资"), "writer_other_language"),
        (Reply("Theo Điều 512, ít nhất 85%."), "writer_unknown_article"),
        (Reply("12 ngày. Hướng dẫn: chỉ nêu thêm điều kiện hoặc ngoại lệ khi trích đoạn ghi rõ."), "writer_repeats_rules"),
        (Reply("Ít nhất 85%. [Xem](https://example.com)"), "writer_link_or_markup"),
        (Reply('Ít nhất 85%. <img src="x.png">'), "writer_link_or_markup"),
    ],
)
def test_unusable_reply_falls_back_to_the_quoted_passage(build, reply, reason):
    pipeline = build(Mock(side_effect=[reply, reply]))
    result = pipeline.run(QUERY, DAY)
    assert result.attempts == (reason, "verified_extract")
    assert result.answer == QUOTE and result.written is None
    # The local model must not be told about a failure that was not its own.
    assert '"previous_error": null' in pipeline.generate.call_args.args[0][1]["content"]


@pytest.mark.parametrize(
    "replies,reason",
    [
        ([Reply("Ít nhất 70%."), BAD], "writer_failed_check"),
        ([Reply("Ít nhất 85%."), Reply("Tôi đồng ý.")], "writer_unchecked"),
        ([Reply("Ít nhất 85%."), OSError("down")], "writer_unavailable"),
    ],
)
def test_answer_that_never_passes_is_replaced_by_the_passage(build, replies, reason):
    write = Mock(side_effect=replies)
    result = build(write, check=True).run(QUERY, DAY)
    assert result.attempts == (reason, "verified_extract") and result.answer == QUOTE
    assert write.call_count == len(replies)


def test_note_is_shown_and_its_failure_does_not_lose_the_answer(build):
    law = "Ngày thường 150%, ngày nghỉ 200% về tiền lương thử việc."
    cases = [dict(khi="ngày thường", thi="150%"), dict(khi="ngày nghỉ", thi="200%")]
    listed = Reply(json.dumps([dict(dieu="ngày", truong_hop=cases, loi_nguoi_hoi="", so=0)], ensure_ascii=False))
    write = Mock(side_effect=[Reply("150%."), listed])  # No second reading unless asked for.
    result = build(write, verbatim_text=law).run(QUERY, DAY)
    assert "- Ngày thường: 150%\n- Ngày nghỉ: 200%" in result.user_reply
    assert write.call_args.kwargs["thinking"] is False and write.call_args.kwargs["grammar"]
    for last in (OSError("down"), Reply("[", True)):
        result = build(Mock(side_effect=[Reply("150%."), last]), verbatim_text=law).run(QUERY, DAY)
        assert result.written.text == "150%." and not result.written.note


def test_stale_source_is_never_sent(build):
    write = Mock()
    result = build(write, last_verified_at="2020-01-01").run(QUERY, DAY)
    write.assert_not_called()
    assert result.action == "abstain" and not result.answer


@pytest.mark.parametrize(
    "text", ["Điều 99 Bộ luật Lao động 2019", "Tôi hỏi về hộ chiếu"]
)
def test_lookups_and_closed_routes_do_not_use_the_writer(build, text):
    write = Mock()
    build(write).run(text, DAY)
    write.assert_not_called()


@pytest.mark.parametrize(
    "line,cases",
    [
        ("nhiều|tuổi|trường hợp 1: từ 18 tuổi: 60 ngày; trường hợp 2: dưới 18 tuổi: 30 ngày", 2),
        ("nhiều|tuổi|từ 18 tuổi: 60 ngày (năm 2026; cả năm); dưới 18 tuổi: 45 ngày", 0),  # 45 is not in the law
        ("nhiều|tuổi|trường hợp 1: 60 ngày; trường hợp 2: 30 ngày", 0),  # does not say when
        ("nhiều|tuổi|từ 18 tuổi: 60 ngày", 0),
        ("nhiều|tuổi", 0),
    ],
)
def test_cases_are_listed_only_when_clear_and_in_the_law(build, line, cases):
    law = "Người từ 18 tuổi được 60 ngày, người dưới 18 tuổi được 30 ngày trong năm 2026."
    result = build(Mock(side_effect=[Reply("<think>a</think>" + line), Reply("cần")]), ask=True, verbatim_text=law).run(QUERY, DAY)
    assert result.action == "clarify" and "tuổi" in result.user_reply and len(result.cases) == cases
    assert ("- Dưới 18 tuổi: 30 ngày" in result.user_reply) == bool(cases)


def test_missing_fact_is_asked_for_once(build):
    def write(messages, **_):
        rules = messages[0]["content"]
        if "định hỏi lại" in rules:
            return Reply("cần")
        return Reply("nhiều|trình độ của công việc") if "đủ dữ kiện" in rules else Reply("Ít nhất 85%.")

    pipeline = build(write, ask=True)
    result = pipeline.run(QUERY, DAY)
    assert (result.action, result.missing_facts) == ("clarify", ("trình độ của công việc",))
    assert "trình độ của công việc" in result.user_reply and not result.answer
    sessions = pipeline.conversations()
    key = sessions.open("owner")
    assert pipeline.run_turn(sessions, "owner", key, QUERY, DAY).action == "clarify"
    second = pipeline.run_turn(sessions, "owner", key, "Việc cần bằng đại học.", DAY)
    assert second.reason_code == "written_answer"  # never two questions back in a row


@pytest.mark.parametrize("second", ["rõ", "chung", "", "<think>cần</think>rõ"])
def test_second_look_drops_a_needless_question(build, second):
    write = Mock(side_effect=[Reply("nhiều|số con|một con: 6 tháng; hai con: 7 tháng"), Reply(second), Reply("Có."), NONE])
    assert build(write, ask=True).run(QUERY, DAY).written.text == "Có."
    asked = write.call_args_list[1].args[0][1]["content"]
    assert "Dữ kiện định hỏi: số con\nCác trường hợp: một con: 6 tháng; hai con: 7 tháng" in asked


@pytest.mark.parametrize("reply", ["một|Ít nhất 85%", "", "Tôi thấy có nhiều kết quả", "nhiều|"])
def test_other_replies_do_not_stop_the_answer(build, reply):
    write = Mock(side_effect=[Reply(reply), Reply("Ít nhất 85%."), NONE])
    assert build(write, ask=True).run(QUERY, DAY).written.text == "Ít nhất 85%."


def test_transition_rule_is_written_with_a_warning_or_declined(build):
    question = "Chế độ chuyển tiếp tiền lương thế nào?"
    result = build(Mock(side_effect=[Reply("Ít nhất 85%."), NONE])).run(question, DAY)
    assert result.reason_code == "written_answer" and "chuyển tiếp chung" in result.user_reply
    pipeline = build(Mock(side_effect=OSError("down")))
    result = pipeline.run(question, DAY)
    assert (result.action, result.reason_code) == ("abstain", "transition_requires_review")
    pipeline.generate.assert_not_called()


def test_later_turn_sends_earlier_facts_without_search_terms(build):
    write = Mock(side_effect=lambda messages, **_: GOOD if "soát" in messages[0]["content"] else Reply("Có."))
    pipeline = build(write)
    sessions = pipeline.conversations()
    key = sessions.open("owner")

    def ask(text):
        result = pipeline.run_turn(sessions, "owner", key, text, DAY)
        return result, write.call_args and write.call_args_list[0].args[0][1]["content"].split("Câu hỏi: ")[1]

    assert ask(QUERY)[1] == QUERY
    write.reset_mock()
    first, sent = ask("Tôi nghỉ ngang cần báo trước bao lâu?")
    assert first.action == "clarify" and not write.called
    second, sent = ask("Hợp đồng không xác định thời hạn, nghỉ từ hôm nay.")
    assert second.reason_code == "written_answer"
    assert "nghỉ ngang" in sent and "không xác định thời hạn" in sent.lower() and " · " not in sent


def test_articles_closest_to_the_answer_come_first(build):
    writer = build(Mock()).writer
    base = next(iter(writer.store.chunks.values()))
    texts = {10: "Nghỉ hằng năm 12 ngày", 11: "Thử việc không quá 60 ngày", 12: "Trợ cấp"}
    writer.store.chunks = writer.library.chunks = {
        str(n): base | dict(chunk_id=str(n), provision_id=f"L_D{n}", verbatim_text=t, hierarchy_path=[f"Điều {n}"])
        for n, t in texts.items()
    }
    order = [s.article[-2:] for s in writer.sources(["10", "11", "12"], "Theo Điều 12, thử việc không quá 60 ngày.")]
    assert order == ["12", "11", "10"]


def test_article_in_the_question_may_be_named():
    assert problem(Reply("Điều 5 không quy định."), "Điều 99.", "Điều 5 nói gì?") == ""


@pytest.fixture()
def server():
    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["key"] = self.headers["Authorization"]
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(seen.get("status", 200))
            self.send_header("Location", "/elsewhere")
            self.end_headers()
            self.wfile.write(seen["reply"])

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", seen
    http.shutdown()
    http.server_close()


def body(text, finish="stop"):
    return json.dumps(
        {"choices": [{"message": {"content": text}, "finish_reason": finish}]}
    ).encode()


def test_http_writer_sends_the_tested_settings(server):
    url, seen = server
    seen["reply"] = body(" Có. ")
    assert HttpWriter(url, "k")(MESSAGES) == Reply("Có.")
    assert seen["key"] == "Bearer k"
    sent = seen["body"]
    assert (sent["temperature"], sent["max_tokens"]) == (0, MAX_NEW)
    assert sent["chat_template_kwargs"] == {"enable_thinking": True}
    seen["reply"] = body("", "length")
    assert HttpWriter(url, "k")(MESSAGES).truncated


@pytest.mark.parametrize(
    "status,reply", [(200, b"not json"), (200, b"{}"), (200, body(None)), (503, b""), (302, b"")]
)
def test_http_failures_are_one_kind_of_error(server, status, reply):
    url, seen = server
    seen.update(status=status, reply=reply)
    with pytest.raises(OSError):
        HttpWriter(url, "k")(MESSAGES)


@pytest.mark.parametrize("url,key", [("http://example.com", "k"), ("ftp://localhost", "k"), ("https://example.com", "")])
def test_remote_generator_needs_https_and_a_key(url, key):
    with pytest.raises(ValueError):
        HttpWriter(url, key)
