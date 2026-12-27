"""Day 40. HTTP service in front of the pipeline.

Run locally with `python -m api.main`. Every reply is complete and checked before any of it is
sent: the stream only reports progress until then. Sessions live in memory, expire, and belong
to the token that opened them. Questions are never written to the log.
"""

import argparse
import asyncio
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
import json
import logging
import os
import secrets
from threading import Lock
import time
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from src.rag.conversation import ASK_LABELS, StaleTurn
from src.rag.privacy import redact

LOG = logging.getLogger("service")
VIETNAM = timezone(timedelta(hours=7))
DISCLAIMER = (
    "Đây là bản nghiên cứu, không phải tư vấn pháp lý. Câu trả lời có thể sai và chưa có người am hiểu luật rà lại. "
    "Hãy đối chiếu với văn bản gốc và hỏi luật sư hoặc cơ quan lao động trước khi quyết định."
)
STALE = "Nguồn luật chưa được kiểm tra lại trong {days} ngày. Quy định có thể đã thay đổi."
MAX_BODY = 16_384
WAITING = 5  # Questions that may wait for the GPU. More are told to come back later.


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Ask(Strict):
    text: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    follow_up: bool | None = None
    expected_revision: int | None = Field(default=None, ge=0)


class Opened(Strict):
    session: str
    token: str
    expires_in: int


class Passage(Strict):
    title: str
    doc_number: str
    version_id: str
    verbatim_text: str
    source_url: str
    valid_from: date
    valid_to: date | None
    last_verified_at: date


class Answer(Strict):
    request_id: str
    action: str
    reply: str
    written_by_ai: bool
    passages: tuple[Passage, ...]
    calculation: dict | None
    missing_facts: tuple[str, ...]
    query_date: date
    applicable_date: date | None
    revision: int
    stale_warning: str
    disclaimer: str = DISCLAIMER


class Limits:
    """Questions per client in a sliding minute, and the length of the shared queue."""

    def __init__(self, per_minute, clock=time.monotonic):
        self.per_minute, self.clock = per_minute, clock
        self.lock, self.seen, self.waiting = Lock(), {}, 0

    def take(self, client):
        with self.lock:
            now = self.clock()
            self.seen = {k: v for k, v in self.seen.items() if v[-1] > now - 60}
            recent = [t for t in self.seen.get(client, ()) if t > now - 60]
            if len(recent) >= self.per_minute:
                raise HTTPException(429, "Bạn gửi quá nhanh. Hãy thử lại sau một phút.", headers={"Retry-After": "60"})
            self.seen[client] = [*recent, now]


def passages(response, chunks):
    """The law behind the reply, word for word, each version once."""
    if not response.answer:
        return ()
    ids = [c.chunk_id for claim in response.claims for c in claim.citations]
    if response.calculation:
        ids += [b.chunk_id for b in response.calculation.basis]
    if response.written:
        wanted = [v for s in response.written.sources for v in s.version_ids]
        by_version = {}
        for cid, row in chunks.items():
            by_version.setdefault(row["version_id"], []).append(cid)
        ids += [cid for v in wanted for cid in by_version[v]]
    rows = [chunks[cid] for cid in dict.fromkeys(ids)]
    return tuple(
        Passage(
            title=" · ".join([r["doc_title"].split(" (")[0], *r["hierarchy_path"][-2:]]),
            doc_number=r["doc_number"], version_id=r["version_id"], verbatim_text=r["verbatim_text"],
            source_url=r["source_url"], valid_from=r["valid_from"], valid_to=r["valid_to"] or None,
            last_verified_at=r["last_verified_at"],
        )
        for r in rows
    )


def create_app(open_pipeline, *, per_minute=10, today=None, access_key=""):
    """`open_pipeline` is a context manager factory, so tests need no models.

    With `access_key` only clients that know it can open a session.
    """
    today = today or (lambda: datetime.now(VIETNAM).date())
    state = {}

    @asynccontextmanager
    async def lifespan(app):
        with open_pipeline() as pipeline:
            state.update(pipeline=pipeline, sessions=pipeline.conversations())
            yield
        state.clear()

    app = FastAPI(title="Hỏi đáp luật lao động (bản nghiên cứu)", lifespan=lifespan)
    limits, one_at_a_time = Limits(per_minute), asyncio.Lock()

    @app.middleware("http")
    async def small_requests(request: Request, call_next):
        size = request.headers.get("content-length", "0")
        if not size.isdigit() or int(size) > MAX_BODY or "chunked" in request.headers.get("transfer-encoding", ""):
            return JSONResponse(dict(detail="Yêu cầu quá dài."), 413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(Exception)
    async def failed(request, problem):
        # The message of an exception may quote the question, so only its type is kept.
        LOG.error("unhandled %s", type(problem).__name__)
        return JSONResponse(dict(detail="Hệ thống gặp lỗi. Hãy thử lại sau."), 500)

    def owner(authorization: Annotated[str, Header()] = ""):
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not 20 <= len(token) <= 200:
            raise HTTPException(401, "Thiếu mã truy cập phiên.")
        return token

    def warning(day):
        manifest = state["pipeline"].router.manifest
        docs = manifest.get_effective_documents(day)
        stale = any(d.is_stale(day, manifest.stale_after_days) for d in docs)
        return STALE.format(days=manifest.stale_after_days) if stale else ""

    async def answer(token, key, ask):
        limits.take(token)
        if limits.waiting >= WAITING:
            raise HTTPException(503, "Hệ thống đang bận. Hãy thử lại sau ít phút.", headers={"Retry-After": "60"})
        request_id, start = uuid4().hex[:12], time.monotonic()
        pipeline, sessions, day = state["pipeline"], state["sessions"], today()
        limits.waiting += 1
        try:
            async with one_at_a_time:
                response = await asyncio.to_thread(
                    pipeline.run_turn, sessions, token, key, redact(ask.text), day,
                    follow_up=ask.follow_up, expected_revision=ask.expected_revision,
                )
        except PermissionError:
            raise HTTPException(404, "Không tìm thấy phiên, hoặc phiên đã hết hạn.") from None
        except StaleTurn:
            raise HTTPException(409, "Phiên đã có câu hỏi mới hơn. Hãy tải lại.") from None
        except ValueError as problem:
            LOG.info("%s refused %s", request_id, type(problem).__name__)
            raise HTTPException(422, "Câu hỏi không hợp lệ.") from None
        finally:
            limits.waiting -= 1
        LOG.info(
            "%s %s %s %.1fs", request_id, response.action, response.reason_code, time.monotonic() - start
        )
        calculation = response.calculation
        return Answer(
            request_id=request_id, action=response.action, reply=response.user_reply,
            written_by_ai=response.written is not None and bool(response.answer),
            passages=passages(response, pipeline.store.chunks),
            calculation=calculation and dict(
                rule=calculation.rule_id, formula=calculation.formula, inputs=calculation.inputs,
                result=calculation.result, unit=calculation.unit, rounding=calculation.rounding_rule,
            ),
            missing_facts=tuple(ASK_LABELS.get(f, f) for f in response.missing_facts),
            query_date=response.query_date, applicable_date=response.applicable_date,
            revision=sessions.state(token, key).revision, stale_warning=warning(day),
        )

    @app.get("/health")
    async def health():
        manifest = state["pipeline"].router.manifest
        return dict(status="ok", sources_verified_on=str(manifest.verified_on), stale_warning=warning(today()),
                    written_answers=state["pipeline"].writer is not None, disclaimer=DISCLAIMER)

    @app.post("/sessions", status_code=201)
    async def open_session(request: Request, x_access_key: Annotated[str, Header()] = "") -> Opened:
        if access_key and not secrets.compare_digest(x_access_key.encode(), access_key.encode()):
            raise HTTPException(401, "Sai mã truy cập.")
        limits.take("open:" + (request.client.host if request.client else ""))
        token = secrets.token_urlsafe(32)
        try:
            key = state["sessions"].open(token)
        except RuntimeError:
            raise HTTPException(503, "Hệ thống đang có quá nhiều phiên.") from None
        return Opened(session=key, token=token, expires_in=int(state["sessions"]._ttl))

    @app.delete("/sessions/{key}", status_code=204)
    async def close_session(key: str, token: Annotated[str, Depends(owner)]):
        try:
            state["sessions"].close(token, key)
        except PermissionError:
            raise HTTPException(404, "Không tìm thấy phiên, hoặc phiên đã hết hạn.") from None

    @app.post("/sessions/{key}/messages")
    async def message(key: str, ask: Ask, token: Annotated[str, Depends(owner)]) -> Answer:
        return await answer(token, key, ask)

    @app.post("/sessions/{key}/stream")
    async def stream(key: str, ask: Ask, token: Annotated[str, Depends(owner)]):
        """Server-sent events: `working` while the reply is prepared, then one `answer` or `error`."""

        async def events():
            task, start = asyncio.create_task(answer(token, key, ask)), time.monotonic()
            while not task.done():
                yield f"event: working\ndata: {json.dumps(dict(seconds=round(time.monotonic() - start)))}\n\n"
                await asyncio.wait([task], timeout=3)
            try:
                yield f"event: answer\ndata: {task.result().model_dump_json()}\n\n"
            except HTTPException as problem:
                body = json.dumps(dict(status=problem.status_code, detail=problem.detail), ensure_ascii=False)
                yield f"event: error\ndata: {body}\n\n"
            except Exception as problem:
                LOG.error("unhandled %s", type(problem).__name__)
                body = json.dumps(dict(status=500, detail="Hệ thống gặp lỗi. Hãy thử lại sau."), ensure_ascii=False)
                yield f"event: error\ndata: {body}\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    return app


if __name__ == "__main__":
    import uvicorn

    from api.engine import pipeline

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=8000)
    cli.add_argument("--writer", help='"colab:L4" or the https address of a Qwen3-14B server; needs WRITER_KEY')
    args = cli.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    # Only this computer can connect. A public demo needs the checks in docs/threat_model.md.
    uvicorn.run(
        create_app(lambda: pipeline(args.writer), access_key=os.environ.get("ACCESS_KEY", "")),
        host="127.0.0.1", port=args.port, access_log=False,
    )
