"""Day 41. Chat page for the service in `api/main.py`. It holds no models and no law text.

Start the service first, then `python -m app.gradio_app`. The session token stays in the
browser session's server-side state and is never shown.
"""

import argparse
import html
import os
from urllib.parse import urlsplit

import gradio as gr
import httpx

API = os.environ.get("CHATBOT_API", "http://127.0.0.1:8000")
EXAMPLES = [
    "Tiền lương thử việc ít nhất bằng bao nhiêu phần trăm lương chính thức?",
    "Lương giờ 50.000 đồng, tăng ca 2 tiếng ban ngày ngày thường thì được bao nhiêu?",
    "cong ty cham luong 20 ngay thi toi duoc nghi viec ngay khong",
]
INTRO = (
    "# Hỏi đáp luật lao động\n"
    "Bản nghiên cứu, **không phải tư vấn pháp lý**. Câu trả lời có thể sai và chưa có người am hiểu luật rà lại. "
    "Đừng nhập tên, số giấy tờ hay thông tin riêng của bạn."
)
EMPTY = "Điều luật liên quan sẽ hiện ở đây."


def connect(client):
    """A new conversation, or None when the service does not answer."""
    try:
        reply = client.post("/sessions", headers={"X-Access-Key": os.environ.get("ACCESS_KEY", "")})
        reply.raise_for_status()
        return reply.json()
    except httpx.HTTPError:
        return None


def law_text(answer):
    """The passages as Markdown. Law text is data, so its markup is escaped."""
    parts = []
    for p in answer["passages"]:
        link = p["source_url"] if urlsplit(p["source_url"]).scheme == "https" else ""
        quote = html.escape(p["verbatim_text"]).replace("\n", "<br>")
        until = f" đến {p['valid_to']}" if p["valid_to"] else ""
        parts.append(
            f"**{html.escape(p['title'])}**\n\n<blockquote>{quote}</blockquote>\n\n"
            f"Hiệu lực từ {p['valid_from']}{until}. Kiểm tra nguồn ngày {p['last_verified_at']}. "
            + (f"[Văn bản gốc]({link})" if link else "")
        )
    return "\n\n---\n\n".join(parts) or "Câu trả lời này không dẫn điều luật nào."


def reply_text(answer):
    text = html.escape(answer["reply"], quote=False)
    if answer["applicable_date"] and answer["applicable_date"] != answer["query_date"]:
        text += f"\n\nÁp dụng luật ngày {answer['applicable_date']}."
    if answer["stale_warning"]:
        text += "\n\n⚠️ " + answer["stale_warning"]
    return text


def ask(client, text, history, session):
    """(input box, chat, session, passages)"""
    text = (text or "").strip()
    if not text:
        return "", history, session, gr.skip()
    history = [*history, dict(role="user", content=html.escape(text, quote=False))]

    def say(message, passages=EMPTY):
        return "", [*history, dict(role="assistant", content=message)], session, passages

    for _ in range(2):  # An expired session is replaced once.
        session = session or connect(client)
        if session is None:
            return say("Chưa kết nối được với hệ thống. Hãy thử lại sau.")
        try:
            reply = client.post(
                f"/sessions/{session['session']}/messages", json=dict(text=text),
                headers={"Authorization": "Bearer " + session["token"]},
            )
        except httpx.HTTPError:
            return say("Hệ thống không trả lời. Hãy thử lại sau.")
        if reply.status_code != 404:
            break
        session = None
    if reply.status_code == 422:
        return say("Câu hỏi quá dài hoặc không hợp lệ. Hãy viết ngắn hơn 2.000 ký tự.")
    if reply.status_code != 200:
        detail = reply.json().get("detail") if "json" in reply.headers.get("content-type", "") else None
        return say(detail if isinstance(detail, str) else "Hệ thống gặp lỗi. Hãy thử lại sau.")
    answer = reply.json()
    return say(reply_text(answer), law_text(answer))


def forget(client, session):
    """Delete the conversation on the service and clear the page."""
    if session:
        try:
            client.delete(f"/sessions/{session['session']}", headers={"Authorization": "Bearer " + session["token"]})
        except httpx.HTTPError:
            pass  # It expires by itself.
    return "", [], None, EMPTY


def build(client):
    with gr.Blocks(title="Hỏi đáp luật lao động (bản nghiên cứu)", analytics_enabled=False) as page:
        session = gr.State(None)
        gr.Markdown(INTRO)
        with gr.Row():
            with gr.Column(scale=3):
                chat = gr.Chatbot(type="messages", label="Trò chuyện", height=480, sanitize_html=True)
                box = gr.Textbox(label="Câu hỏi", placeholder="Ví dụ: Nghỉ thai sản được mấy tháng?", max_length=2000)
                with gr.Row():
                    send = gr.Button("Gửi", variant="primary")
                    clear = gr.Button("Xóa cuộc trò chuyện")
                gr.Examples(EXAMPLES, box, label="Câu mẫu")
            with gr.Column(scale=2):
                gr.Markdown("## Căn cứ")
                law = gr.Markdown(EMPTY, sanitize_html=True)
        given, shown = [box, chat, session], [box, chat, session, law]
        for start in (send.click, box.submit):
            start(lambda *x: ask(client, *x), given, shown, api_name=False)
        clear.click(lambda s: forget(client, s), [session], shown, api_name=False)
    return page


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=7860)
    args = cli.parse_args()
    # One answer from the rented 14B model takes up to a few minutes.
    with httpx.Client(base_url=API, timeout=600) as http:
        build(http).queue(max_size=10).launch(server_name="127.0.0.1", server_port=args.port, share=False, show_api=False)
