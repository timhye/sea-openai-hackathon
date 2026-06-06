import json
import logging

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient


def _state(values):
    s = MagicMock()
    s.values = values
    return s


@pytest.fixture
def client():
    """Known run: state has a query_result. Drivers are stubbed so /run and /query
    never touch the real graph."""
    with patch("app.main.compiled_graph") as mock_graph, \
         patch("app.main.drive_build", new=AsyncMock()), \
         patch("app.main.drive_query", new=AsyncMock()):
        mock_graph.aget_state = AsyncMock(return_value=_state({
            "stage": "complete",
            "nodes": [{"id": "a"}], "edges": [], "sources": [],
            "initial_answer": {
                "question": "explain flash attention",
                "synthesis": "FlashAttention uses tiling.",
                "supporting_nodes": [{"id": "a", "label": "A"}],
                "evidence_context": {
                    "query": "explain flash attention",
                    "answer_mode": "initial",
                    "retrieved_nodes": [],
                    "retrieved_edges": [],
                    "citations": [],
                    "flow": [],
                    "used_node_ids": ["a"],
                    "used_edge_ids": [],
                },
            },
            "query_result": {
                "action": "answered",
                "synthesis": "It uses tiling.",
                "supporting_nodes": [],
                "evidence_context": {
                    "query": "How does it work?",
                    "answer_mode": "follow_up",
                    "retrieved_nodes": [],
                    "retrieved_edges": [],
                    "citations": [],
                    "flow": [],
                    "used_node_ids": ["a"],
                    "used_edge_ids": [],
                },
            },
        }))
        from app.main import app
        yield TestClient(app)


@pytest.fixture
def client_unknown():
    """A run with no checkpoint (empty state values) -> 404 on read endpoints."""
    with patch("app.main.compiled_graph") as mock_graph, \
         patch("app.main.drive_build", new=AsyncMock()), \
         patch("app.main.drive_query", new=AsyncMock()):
        mock_graph.aget_state = AsyncMock(return_value=_state({}))
        from app.main import app
        yield TestClient(app)


@pytest.fixture
def client_no_query_result():
    """Known run whose state has no query_result (query produced nothing)."""
    with patch("app.main.compiled_graph") as mock_graph, \
         patch("app.main.drive_build", new=AsyncMock()), \
         patch("app.main.drive_query", new=AsyncMock()):
        mock_graph.aget_state = AsyncMock(return_value=_state(
            {"stage": "complete", "nodes": [{"id": "a"}], "edges": [], "sources": []}
        ))
        from app.main import app
        yield TestClient(app)


def test_post_run_returns_run_id(client):
    resp = client.post("/run", json={"concept": "FlashAttention", "familiarity": "know_name"})
    assert resp.status_code == 200
    assert "run_id" in resp.json()


# --- /run drives the streaming build with the resolved state ----------------- #

def _build_state(mock_build):
    """The state dict passed to drive_build(run_id, state, config) by the last /run."""
    return mock_build.call_args.args[1]


def test_run_defaults_max_depth_to_config():
    from app.config import settings
    with patch("app.main.drive_build", new=AsyncMock()) as mock_build:
        from app.main import app
        TestClient(app).post("/run", json={"concept": "X", "familiarity": "know_name"})
        assert _build_state(mock_build)["max_depth"] == settings.max_depth


def test_run_caps_max_depth_at_config():
    from app.config import settings
    with patch("app.main.drive_build", new=AsyncMock()) as mock_build:
        from app.main import app
        TestClient(app).post("/run", json={"concept": "X", "familiarity": "know_name", "max_depth": 999})
        assert _build_state(mock_build)["max_depth"] == settings.max_depth


def test_run_allows_shallower_than_config():
    with patch("app.main.drive_build", new=AsyncMock()) as mock_build:
        from app.main import app
        TestClient(app).post("/run", json={"concept": "X", "familiarity": "know_name", "max_depth": 1})
        assert _build_state(mock_build)["max_depth"] == 1


def test_run_preserves_initial_question_for_answer_synthesis():
    with patch("app.main.drive_build", new=AsyncMock()) as mock_build:
        from app.main import app
        TestClient(app).post(
            "/run",
            json={
                "concept": "FlashAttention",
                "question": "explain flash attention",
                "familiarity": "know_name",
            },
        )
        state = _build_state(mock_build)
        assert state["initial_question"] == "explain flash attention"
        assert state["initial_answer"] is None


def test_run_registers_stream_topic():
    """The EventBus topic must exist the instant /run returns, so a fast client can
    connect to /run/{id}/stream without racing the background build."""
    from app.streaming.bus import registry
    with patch("app.main.drive_build", new=AsyncMock()):
        from app.main import app
        run_id = TestClient(app).post("/run", json={"concept": "X", "familiarity": "know_name"}).json()["run_id"]
        assert registry.get(run_id) is not None
        registry.drop(run_id)


def test_get_status_returns_stage(client):
    resp = client.get("/status/some-run-id")
    assert resp.status_code == 200
    assert resp.json()["stage"] == "complete"


def test_get_graph_returns_nodes_edges_sources(client):
    resp = client.get("/graph/some-run-id")
    assert resp.status_code == 200
    data = resp.json()
    assert "nodes" in data and "edges" in data and "sources" in data
    assert data["initial_answer"]["synthesis"] == "FlashAttention uses tiling."
    assert data["initial_answer"]["evidence_context"]["used_node_ids"] == ["a"]


# --- SSE stream endpoint ----------------------------------------------------- #

def test_stream_unknown_run_returns_404():
    from app.main import app
    resp = TestClient(app).get("/run/does-not-exist/stream")
    assert resp.status_code == 404


def test_debug_page_served(client):
    # Placeholder consumer for the live stream (stands in for the real frontend).
    resp = client.get("/debug")
    assert resp.status_code == 200
    assert "EventSource" in resp.text


@pytest.mark.asyncio
async def test_stream_known_run_returns_event_stream_response():
    # Call the endpoint directly: it returns a StreamingResponse without consuming
    # the (endless) generator. Starlette's TestClient transport buffers the whole
    # body, so it cannot be used against an infinite SSE stream — see _sse_generator
    # tests for the streamed content.
    from app.main import stream_run
    from app.streaming.bus import registry
    registry.create("sse-known")
    try:
        resp = await stream_run("sse-known")
        assert resp.media_type == "text/event-stream"
    finally:
        registry.drop("sse-known")


@pytest.mark.asyncio
async def test_sse_generator_snapshot_then_delta():
    from app.main import _sse_generator
    from app.streaming.bus import RunStream

    rs = RunStream("r")
    rs.translator.translate("initialize", {"nodes": [{"id": "a", "label": "A", "layer": "L0"}], "edges": []})
    with patch("app.main.compiled_graph") as mock_graph:
        mock_graph.aget_state = AsyncMock(return_value=_state({}))
        gen = _sse_generator("r", rs)

        first = json.loads((await gen.__anext__())[len("data: "):])
        assert first["type"] == "snapshot"
        assert any(n["id"] == "a" for n in first["data"]["nodes"])

        rs.publish([{"type": "node_added", "seq": None, "data": {"id": "b"}}])
        nxt = json.loads((await gen.__anext__())[len("data: "):])
        assert nxt["type"] == "node_added"
        assert nxt["seq"] > first["seq"]

        await gen.aclose()


@pytest.mark.asyncio
async def test_sse_generator_prefers_checkpoint_snapshot():
    from app.main import _sse_generator
    from app.streaming.bus import RunStream

    rs = RunStream("r")
    rs.translator.translate("initialize", {"nodes": [{"id": "translator-only", "label": "T", "layer": "L0"}], "edges": []})
    checkpoint_values = {
        "nodes": [{"id": "checkpoint-node", "label": "C", "layer": "L0"}],
        "edges": [{"source": "child", "target": "checkpoint-node", "type": "part_of"}],
        "sources": [{"local_id": 1, "title": "S", "url": "u", "publisher": "p"}],
    }

    with patch("app.main.compiled_graph") as mock_graph:
        mock_graph.aget_state = AsyncMock(return_value=_state(checkpoint_values))
        gen = _sse_generator("r", rs)
        first = json.loads((await gen.__anext__())[len("data: "):])
        assert [n["id"] for n in first["data"]["nodes"]] == ["checkpoint-node"]
        assert first["data"]["edges"] == checkpoint_values["edges"]
        await gen.aclose()


# --- /query --- (resumes via drive_query, still returns the synthesized result) #

def test_post_query_returns_result(client):
    resp = client.post("/query", json={"run_id": "some-run-id", "question": "How does it work?"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["action"] == "answered"
    assert data["synthesis"] == "It uses tiling."
    assert data["evidence_context"]["answer_mode"] == "follow_up"


def test_post_query_unknown_run_id_returns_404(client_unknown):
    resp = client_unknown.post("/query", json={"run_id": "does-not-exist", "question": "q?"})
    assert resp.status_code == 404


def test_post_query_missing_result_returns_error(client_no_query_result):
    resp = client_no_query_result.post("/query", json={"run_id": "some-run-id", "question": "q?"})
    assert resp.status_code == 409
    assert "query_result" in resp.json()["detail"]


# --- CORS: browser frontends must be allowed origins ------------------------- #

@pytest.mark.parametrize("origin", [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
])
def test_cors_allows_frontend_origins(client, origin):
    resp = client.get("/status/some-run-id", headers={"Origin": origin})
    assert resp.headers.get("access-control-allow-origin") == origin


# --- /run background task is tracked and build failures are logged ----------- #

@pytest.mark.asyncio
async def test_launch_build_tracks_task():
    import app.main as main_mod
    with patch("app.main.drive_build", new=AsyncMock()):
        task = main_mod._launch_build("rid", {}, {"configurable": {"thread_id": "rid"}})
        assert task in main_mod._background_tasks
        await task
        assert task not in main_mod._background_tasks


def test_on_build_done_logs_failure_and_discards(caplog):
    import app.main as main_mod
    failed = MagicMock()
    failed.cancelled.return_value = False
    failed.exception.return_value = RuntimeError("build boom")
    main_mod._background_tasks.add(failed)

    with caplog.at_level(logging.ERROR):
        main_mod._on_build_done(failed)

    assert failed not in main_mod._background_tasks
    assert any("boom" in r.getMessage().lower() or "build" in r.getMessage().lower() for r in caplog.records)


# --- Unknown run_id -> 404 on read endpoints --------------------------------- #

def test_status_unknown_run_id_returns_404(client_unknown):
    assert client_unknown.get("/status/does-not-exist").status_code == 404


def test_graph_unknown_run_id_returns_404(client_unknown):
    assert client_unknown.get("/graph/does-not-exist").status_code == 404
