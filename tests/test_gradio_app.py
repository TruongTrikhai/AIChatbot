import httpx
import pytest

from app import gradio_app as ui

ANSWER = dict(
    reply="Ít nhất 85%.\n<script>x</script>", applicable_date="2026-12-21", query_date="2026-12-21", stale_warning="",
    passages=[dict(title="Bộ luật Lao động 2019 · Điều 26", verbatim_text="Ít nhất 85%\n<img src=x onerror=y>",
                   source_url="https://example.gov.vn/a", valid_from="2021-01-01", valid_to=None, last_verified_at="2026-12-19")],
)


def service(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://service")


def normal(request):
    if request.url.path == "/sessions":
        return httpx.Response(201, json=dict(session="s1", token="t1", expires_in=1800))
    assert request.headers["authorization"] == "Bearer t1"
    return httpx.Response(200, json=ANSWER)


def test_answer_and_law_are_shown_as_text_not_markup():
    box, chat, session, law = ui.ask(service(normal), " Lương thử việc <b>? ", [], None)
    assert box == "" and session["session"] == "s1"
    assert [m["role"] for m in chat] == ["user", "assistant"]
    assert "<script>" not in chat[1]["content"] and "<b>" not in chat[0]["content"] and "<img" not in law
    assert "[Văn bản gốc](https://example.gov.vn/a)" in law and "2026-12-19" in law


def test_an_expired_session_is_replaced_once():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(404, json={}) if request.url.path == "/sessions/old/messages" else normal(request)

    _, chat, session, _ = ui.ask(service(handler), "Hỏi", [], dict(session="old", token="t0"))
    assert calls == ["/sessions/old/messages", "/sessions", "/sessions/s1/messages"]
    assert session["session"] == "s1" and "85%" in chat[-1]["content"]


@pytest.mark.parametrize("status,body,shown", [
    (429, dict(detail="Bạn gửi quá nhanh."), "quá nhanh"), (422, dict(detail=[dict(msg="x")]), "2.000 ký tự"),
    (500, dict(detail=["x"]), "gặp lỗi"),
])
def test_failures_are_explained(status, body, shown):
    def handler(request):
        return normal(request) if request.url.path == "/sessions" else httpx.Response(status, json=body)

    assert shown in ui.ask(service(handler), "Hỏi", [], None)[1][-1]["content"]


def test_no_connection_is_explained():
    def handler(request):
        raise httpx.ConnectError("down")

    assert "Chưa kết nối" in ui.ask(service(handler), "Hỏi", [], None)[1][-1]["content"]


def test_clearing_deletes_the_conversation_on_the_service():
    seen = []
    client = service(lambda r: seen.append((r.method, r.url.path)) or httpx.Response(204))
    assert ui.forget(client, dict(session="s1", token="t1")) == ("", [], None, ui.EMPTY)
    assert seen == [("DELETE", "/sessions/s1")]


def test_page_builds():
    assert ui.build(service(normal)).fns
