import asyncio
import logging
from pathlib import Path
from uuid import uuid4
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from langgraph.types import Command

from app.config import settings
from app.graph import compiled_graph
from app.streaming.bus import registry, format_sse
from app.streaming.driver import drive_build, drive_query
from app.task_runtime import TaskRunStore
from app.task_schemas import TaskStatus, ToolSelection

_logger = logging.getLogger(__name__)

app = FastAPI(title="MA-KDS")
task_store = TaskRunStore()

# Browser frontends run on a different origin than the API, so they need
# explicit CORS permission to call /run, /status, /graph, /query, and SSE.
_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Retain references to in-flight build tasks. asyncio holds only a weak reference
# to a bare create_task() result, so without this the task can be garbage-collected
# mid-build. The done-callback discards the handle and surfaces any build error.
_background_tasks: set[asyncio.Task] = set()


def _on_build_done(task: asyncio.Task) -> None:
    _background_tasks.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        _logger.error("graph build failed: %s", exc, exc_info=exc)


def _launch_build(run_id: str, state: dict, config: dict) -> asyncio.Task:
    # Register the EventBus topic synchronously BEFORE launching the background
    # build, so a client can GET /run/{run_id}/stream immediately without racing
    # the task. drive_build streams the build via astream and pushes envelope
    # events to this topic; it also wraps the run in one Opik trace (traced_run),
    # preserving the per-run trace bundling the old traced_ainvoke path gave us.
    registry.create(run_id)
    task = asyncio.create_task(drive_build(run_id, state, config))
    _background_tasks.add(task)
    task.add_done_callback(_on_build_done)
    return task


class RunRequest(BaseModel):
    concept: str
    familiarity: str
    question: str | None = None
    # Omit to use the configured depth (config/config.yaml). A request may ask for a
    # shallower build, but settings.max_depth is the ceiling — see _resolve_max_depth.
    max_depth: int | None = None


class QueryRequest(BaseModel):
    run_id: str
    question: str


class TaskRequest(BaseModel):
    task: str
    selected_tools: list[ToolSelection] | None = None


class ApprovalDecisionRequest(BaseModel):
    decision: str


class TaskMessageRequest(BaseModel):
    role: str = "user"
    message: str


class TaskApprovalRequest(BaseModel):
    approved: bool
    reason: str | None = None


def _config(run_id: str) -> dict:
    return {"configurable": {"thread_id": run_id}}


def _require_legacy_concept_graph_enabled() -> None:
    if not settings.enable_legacy_concept_graph:
        raise HTTPException(
            status_code=404,
            detail="Legacy concept graph runtime is disabled.",
        )


def _resolve_max_depth(requested: int | None) -> int:
    """settings.max_depth (config/config.yaml) is the default and the ceiling.
    A request may ask for a shallower build; anything deeper is clamped to the cap."""
    if requested is None:
        return settings.max_depth
    return max(1, min(requested, settings.max_depth))


async def _require_state(run_id: str):
    """Fetch graph state for a thread, or 404 if no checkpoint exists for it."""
    state = await compiled_graph.aget_state(_config(run_id))
    if not state.values:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}")
    return state


def _graph_payload(values: dict) -> dict:
    return {
        "nodes": values.get("nodes", []),
        "edges": values.get("edges", []),
        "sources": values.get("sources", []),
        "initial_answer": values.get("initial_answer"),
    }


async def _snapshot_event(run_id: str, rs, seq: int, phase: str = "build") -> dict:
    """Build the first SSE snapshot from checkpoint state when available.

    The EventBus and translator are transient live-transport state. LangGraph
    checkpoint state is the source of truth for reconnect snapshots when it has
    been populated; immediately after /run, the checkpoint can still be empty, so
    we fall back to the translator's in-memory projection.
    """
    state = await compiled_graph.aget_state(_config(run_id))
    data = _graph_payload(state.values) if state.values else rs.translator.snapshot()
    return {
        "type": "snapshot",
        "phase": phase,
        "layer": None,
        "seq": seq,
        "data": data,
    }


@app.post("/run")
async def run(body: RunRequest):
    _require_legacy_concept_graph_enabled()
    run_id = str(uuid4())
    _launch_build(
        run_id,
        {
            "concept": body.concept,
            "familiarity": body.familiarity,
            "max_depth": _resolve_max_depth(body.max_depth),
            "current_layer": 2,
            "nodes": [],
            "edges": [],
            "sources": [],
            "bfs_candidates": [],
            "node_embeddings": {},
            "stage": "building",
            "initial_question": body.question or body.concept,
            "initial_answer": None,
            "query": None,
            "query_context": None,
            "query_result": None,
        },
        _config(run_id),
    )
    return {"run_id": run_id}


@app.post("/tasks")
async def create_task(body: TaskRequest):
    record = await task_store.create_task(body.task, body.selected_tools)
    return record.snapshot().model_dump(mode="json")


@app.get("/tasks/{run_id}")
async def get_task(run_id: str):
    record = task_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}")
    return record.snapshot().model_dump(mode="json")


@app.get("/tasks/{run_id}/stream")
async def stream_task(run_id: str):
    record = task_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}")

    async def generator():
        async for event in task_store.stream(run_id):
            yield format_sse(event)

    return StreamingResponse(generator(), media_type="text/event-stream")


@app.post("/tasks/{run_id}/approvals/{approval_id}")
async def resolve_task_approval(
    run_id: str,
    approval_id: str,
    body: ApprovalDecisionRequest,
):
    if task_store.get(run_id) is None:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}")
    try:
        record = await task_store.resolve_approval(run_id, approval_id, body.decision)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown approval_id: {approval_id}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return record.snapshot().model_dump(mode="json")


@app.post("/tasks/{run_id}/messages")
async def task_messages(run_id: str, body: TaskMessageRequest):
    record = task_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}")
    task_store._emit(record, "message_received", body.model_dump(mode="json"))
    return record.snapshot().model_dump(mode="json")


@app.post("/tasks/{run_id}/approve")
async def task_approve(run_id: str, body: TaskApprovalRequest):
    record = task_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}")
    if record.status != TaskStatus.awaiting_approval:
        raise HTTPException(
            status_code=409,
            detail=f"Task {run_id} is not waiting for approval.",
        )

    pending = next(
        (approval for approval in record.approvals if approval.status == "pending"),
        None,
    )
    if pending is None:
        raise HTTPException(
            status_code=409,
            detail=f"Task {run_id} has no pending approval.",
        )

    decision = "approved" if body.approved else "rejected"
    record = await task_store.resolve_approval(run_id, pending.id, decision)
    return record.snapshot().model_dump(mode="json")


@app.post("/tasks/{run_id}/cancel")
async def task_cancel(run_id: str):
    record = task_store.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id}")
    if record.status in {TaskStatus.cancelled, TaskStatus.completed}:
        raise HTTPException(
            status_code=409,
            detail=f"Task {run_id} cannot be cancelled in status {record.status.value}.",
        )

    record.status = TaskStatus.cancelled
    task_store._emit(record, "task_cancelled", {"status": record.status.value})
    return record.snapshot().model_dump(mode="json")


async def _sse_generator(run_id: str, rs):
    """Yield SSE frames for one subscriber: a checkpoint-backed snapshot first,
    then live deltas. Events already covered by the snapshot sequence are skipped;
    the client should also dedup by seq across reconnects."""
    q = rs.subscribe()
    try:
        snapshot_seq = rs.seq
        snapshot = await _snapshot_event(run_id, rs, snapshot_seq)
        yield format_sse(snapshot)
        while True:
            event = await q.get()
            if event["seq"] <= snapshot_seq:
                continue
            yield format_sse(event)
    finally:
        rs.unsubscribe(q)


@app.get("/run/{run_id}/stream")
async def stream_run(run_id: str):
    _require_legacy_concept_graph_enabled()
    rs = registry.get(run_id)
    if rs is None:
        await _require_state(run_id)
        rs = registry.create(run_id)
    return StreamingResponse(_sse_generator(run_id, rs), media_type="text/event-stream")


_DEBUG_PAGE = Path(__file__).parent / "static" / "stream_debug.html"


@app.get("/debug")
async def debug_page():
    _require_legacy_concept_graph_enabled()
    """Placeholder consumer for the live build stream (stands in for the real
    frontend, which is a later spec). Served same-origin so EventSource needs no
    extra CORS allowance; also a handy demo-day fallback visualizer."""
    return FileResponse(_DEBUG_PAGE, media_type="text/html")


@app.get("/status/{run_id}")
async def status(run_id: str):
    _require_legacy_concept_graph_enabled()
    state = await _require_state(run_id)
    return {"stage": state.values.get("stage", "unknown")}


@app.get("/graph/{run_id}")
async def get_graph(run_id: str):
    _require_legacy_concept_graph_enabled()
    state = await _require_state(run_id)
    return _graph_payload(state.values)


@app.get("/tools")
async def tools():
    return {
        "tools": [
            adapter.definition.model_dump(mode="json")
            for adapter in task_store.registry.list_tools()
        ],
    }


@app.post("/query")
async def query(body: QueryRequest):
    _require_legacy_concept_graph_enabled()
    await _require_state(body.run_id)  # 404 if the run_id has no checkpoint
    # The build's topic is gone after a process restart; recreate it so a query
    # expand can still stream (snapshot will start empty until the next build).
    if registry.get(body.run_id) is None:
        registry.create(body.run_id)
    # Resume through the same astream+translator driver as the build: an `expand`
    # pushes phase="query_expand" graph deltas to this run's topic. Dual output —
    # graph deltas over SSE, the synthesized answer over this HTTP response.
    await drive_query(body.run_id, Command(resume={"query": body.question}), _config(body.run_id))
    state = await compiled_graph.aget_state(_config(body.run_id))
    query_result = state.values.get("query_result")
    if not query_result:
        # The resume produced nothing — e.g. the graph was not parked at the query
        # interrupt. Surface it instead of returning a silent empty 200.
        raise HTTPException(
            status_code=409,
            detail=f"Run {body.run_id} did not produce a query_result (graph not ready to answer queries).",
        )
    return query_result
