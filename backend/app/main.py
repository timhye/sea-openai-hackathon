from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.runtime import InMemoryRuntime, RunNotFoundError
from app.streaming.bus import format_sse


app = FastAPI(title="MA-KDS")
runtime = InMemoryRuntime(settings)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunRequest(BaseModel):
    concept: str = Field(min_length=1)
    familiarity: str
    max_depth: int | None = Field(default=None, ge=1)


class QueryRequest(BaseModel):
    run_id: str
    question: str = Field(min_length=1)


@app.post("/run")
def run(body: RunRequest) -> dict[str, str]:
    try:
        record = runtime.create_run(
            concept=body.concept,
            familiarity=body.familiarity,
            max_depth=body.max_depth,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"run_id": record.run_id}


@app.get("/status/{run_id}")
def status(run_id: str) -> dict:
    try:
        return runtime.get_status(run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}") from exc


@app.get("/graph/{run_id}")
def graph(run_id: str) -> dict:
    try:
        return runtime.get_graph(run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}") from exc


@app.get("/thread/{run_id}")
def thread(run_id: str) -> dict:
    try:
        return runtime.get_thread(run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}") from exc


@app.post("/query")
def query(body: QueryRequest) -> dict:
    try:
        return runtime.answer_query(body.run_id, body.question)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {body.run_id}") from exc


@app.get("/run/{run_id}/stream")
def stream_run(run_id: str) -> StreamingResponse:
    try:
        record = runtime.require_run(run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}") from exc
    return StreamingResponse(
        _stream_events(record.stream),
        media_type="text/event-stream",
    )


async def _stream_events(stream) -> AsyncIterator[str]:
    queue = stream.subscribe()
    try:
        yield format_sse(stream.snapshot_event())
        if stream.done:
            yield format_sse({"type": "done", "seq": stream.seq, "data": {"run_id": stream.run_id}})
            return
        while True:
            event = await queue.get()
            yield format_sse(event)
            if event["type"] == "done":
                return
    finally:
        stream.unsubscribe(queue)
