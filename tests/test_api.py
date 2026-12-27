from contextlib import contextmanager
from datetime import date
import json
import logging
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from api.main import DISCLAIMER, MAX_BODY, Limits, create_app
from src.ingestion.manifest import load_legal_manifest
from src.rag.answer_writer import Reply
from src.rag.baseline import Baseline
from src.rag.expansion import Expansion
from src.rag.privacy import redact
from src.rag.vector_store import Hit, VectorStore
from src.utils.verifier_cases import source

DAY = date(2026, 12, 21)
LAW = "Tiền lương thử việc ít nhất bằng 85% mức lương của công việc đó."
ASK = "Tiền lương thử việc ít nhất bao nhiêu phần trăm?"


@pytest.fixture()
def pipeline():
    doc = next(d for d in load_legal_manifest().documents if d.doc_number == "45/2019/QH14")
    row = source(99, LAW, doc=doc.doc_number, start="2026-01-01")
    row.update(
        source_url=doc.official_source_url, last_verified_at=doc.last_verified_at.isoformat(),
        temporal_scope="document", start=0, doc_title="Bộ luật Lao động 2019", hierarchy_path=["Điều 99"],
        embedding_text=LAW,
    )
    store = VectorStore(rows=[row])
    store.search = Mock(return_value=[Hit(row, 1, {}, {})])
    expand = Mock()
    expand.count.return_value = 20
    expand.expand.return_value = Expansion((), (), "", 0, ())
    return Baseline(store, expand, Mock(return_value=json.dumps({"chunk_id": row["chunk_id"]})))


@pytest.fixture()
def client(pipeline):
    @contextmanager
    def opened():
        yield pipeline

    with TestClient(create_app(opened, today=lambda: DAY), raise_server_exceptions=False) as http:
        yield http


def session(client):
    row = client.post("/sessions").json()
    return f"/sessions/{row['session']}", {"Authorization": "Bearer " + row["token"]}


def test_reply_carries_the_law_its_source_and_the_disclaimer(client):
    url, head = session(client)
    body = client.post(url + "/messages", json=dict(text=ASK), headers=head).json()
    assert body["action"] == "answer" and body["disclaimer"] == DISCLAIMER and not body["written_by_ai"]
    law, = body["passages"]
    assert law["verbatim_text"] == LAW and law["source_url"].startswith("https://")
    assert law["version_id"] == "45-2019-QH14_D99_v1" and law["last_verified_at"] == "2026-12-19"
    assert body["applicable_date"] == body["query_date"] == "2026-12-21" and not body["stale_warning"]


def test_written_reply_is_marked(client, pipeline):
    from src.rag.answer_writer import AnswerWriter

    pipeline.writer = AnswerWriter(pipeline.store, pipeline.expander, pipeline.router.manifest, lambda *_, **__: Reply("Ít nhất 85%."), check=False)
    url, head = session(client)
    body = client.post(url + "/messages", json=dict(text=ASK), headers=head).json()
    assert body["written_by_ai"] and "chưa được người kiểm tra" in body["reply"]
    assert body["passages"][0]["verbatim_text"] == LAW


def test_a_session_belongs_to_the_token_that_opened_it(client):
    url, head = session(client)
    other, stranger = session(client)
    for method, path in (("post", "/messages"), ("post", "/stream"), ("delete", "")):
        options = dict(json=dict(text=ASK)) if method == "post" else {}
        reply = getattr(client, method)(url + path, headers=stranger, **options)
        assert reply.status_code == 404 or '"status": 404' in reply.text
        assert getattr(client, method)(url + path, **options).status_code == 401
    assert client.post(url + "/messages", json=dict(text=ASK), headers=head).status_code == 200
    assert client.delete(url, headers=head).status_code == 204
    assert client.post(url + "/messages", json=dict(text=ASK), headers=head).status_code == 404


def test_stream_sends_nothing_of_the_answer_before_it_is_checked(client):
    url, head = session(client)
    events = client.post(url + "/stream", json=dict(text=ASK), headers=head).text.strip().split("\n\n")
    assert events[-1].startswith("event: answer\n") and LAW in events[-1]
    assert all(e.startswith("event: working\n") and LAW not in e for e in events[:-1]) and len(events) > 1


@pytest.mark.parametrize("body", [{}, dict(text=""), dict(text="  "), dict(text="a" * 2001), dict(text="a", owner="x"), dict(text=5)])
def test_bad_requests_are_refused(client, body):
    url, head = session(client)
    assert client.post(url + "/messages", json=body, headers=head).status_code == 422


def test_large_bodies_are_refused_before_they_are_read(client):
    url, head = session(client)
    assert client.post(url + "/messages", content=b"x" * (MAX_BODY + 1), headers=head).status_code == 413


def test_too_many_questions_in_a_minute(client):
    url, head = session(client)
    codes = [client.post(url + "/messages", json=dict(text="Xin chào bạn nhé"), headers=head).status_code for _ in range(11)]
    assert codes == [200] * 10 + [429]
    now = [0.0]
    limits = Limits(1, clock=lambda: now[0])
    limits.take("a")
    now[0] = 61
    limits.take("a")
    assert list(limits.seen) == ["a"]


def test_questions_and_identifiers_stay_out_of_the_log_and_the_models(client, pipeline, caplog):
    url, head = session(client)
    text = "Em tên là Nguyễn Văn An, sđt 0912345678. " + ASK
    with caplog.at_level(logging.DEBUG):
        client.post(url + "/messages", json=dict(text=text), headers=head)
        pipeline.run_turn = Mock(side_effect=RuntimeError(text))
        reply = client.post(url + "/messages", json=dict(text=text), headers=head)
    assert reply.status_code == 500 and "Nguyễn" not in reply.text
    logged = " ".join(r.getMessage() for r in caplog.records if r.name == "service")
    assert "answer" in logged and "RuntimeError" in logged
    assert "thử việc" not in logged and "0912345678" not in caplog.text
    sent = pipeline.generate.call_args.args[0][1]["content"]
    assert "Nguyễn" not in sent and "0912345678" not in sent and "thử việc" in sent


def test_an_access_key_can_be_required(pipeline):
    @contextmanager
    def opened():
        yield pipeline

    with TestClient(create_app(opened, today=lambda: DAY, access_key="demo-key")) as http:
        assert http.post("/sessions").status_code == 401
        assert http.post("/sessions", headers={"X-Access-Key": "demo-key"}).status_code == 201


def test_old_sources_are_reported(pipeline):
    @contextmanager
    def opened():
        yield pipeline

    with TestClient(create_app(opened, today=lambda: date(2027, 3, 1))) as http:
        assert "30 ngày" in http.get("/health").json()["stale_warning"]
        url, head = session(http)
        body = http.post(url + "/messages", json=dict(text=ASK), headers=head).json()
        assert body["stale_warning"] and not body["passages"]


@pytest.mark.parametrize("text,hidden", [
    ("gọi 0912 345 678 nhé", "0912 345 678"), ("số +84912345678", "+84912345678"),
    ("CCCD 012345678901", "012345678901"), ("CMND số 123456789", "123456789"),
    ("mail an.nv@gmail.com", "an.nv@gmail.com"), ("sổ BHXH 7912345678", "7912345678"),
    ("stk 0123 4567 8901 234", "0123 4567 8901 234"), ("Họ tên: Trần Thị Bích Ngọc", "Trần Thị Bích Ngọc"),
])
def test_identifiers_are_hidden(text, hidden):
    assert hidden not in redact(text) and "[đã ẩn]" in redact(text)


@pytest.mark.parametrize("text", [
    "Lương 12000000 đồng, tăng ca từ 01/07/2024", "Điều 98 Bộ luật 45/2019/QH14", "lương 100.000.000 đồng, 0,5 ngày",
    "Tôi tên gì không quan trọng", "đóng bảo hiểm 120 tháng, làm từ 01.07.2024 đến 01.08.2025",
])
def test_figures_that_matter_are_kept(text):
    assert redact(text) == text
