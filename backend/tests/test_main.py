from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from app.main import _background_tasks, _stream_events, app, runtime
from app.streaming.bus import RunStream


@pytest.fixture(autouse=True)
def clear_runtime() -> None:
    runtime._runs.clear()
    yield
    runtime._runs.clear()
    _background_tasks.clear()


def test_post_run_returns_run_id_and_builds_graph() -> None:
    client = TestClient(app)

    response = client.post(
        "/run",
        json={"concept": "FlashAttention", "familiarity": "know_name"},
    )

    assert response.status_code == 200
    run_id = response.json()["run_id"]
    status = _wait_for_complete(client, run_id)
    assert status["stage"] == "complete"
    assert status["node_count"] > 6


def test_post_run_rejects_invalid_familiarity() -> None:
    client = TestClient(app)

    response = client.post(
        "/run",
        json={"concept": "FlashAttention", "familiarity": "expert"},
    )

    assert response.status_code == 422


def test_get_graph_returns_nodes_edges_sources() -> None:
    client = TestClient(app)
    run_id = client.post(
        "/run",
        json={"concept": "FlashAttention", "familiarity": "know_name"},
    ).json()["run_id"]
    _wait_for_complete(client, run_id)

    response = client.get(f"/graph/{run_id}")

    assert response.status_code == 200
    payload = response.json()
    assert payload["nodes"]
    assert payload["edges"]
    assert "sources" in payload


def test_post_query_returns_answer() -> None:
    client = TestClient(app)
    run_id = client.post(
        "/run",
        json={"concept": "FlashAttention", "familiarity": "know_name"},
    ).json()["run_id"]
    _wait_for_complete(client, run_id)

    response = client.post(
        "/query",
        json={"run_id": run_id, "question": "How does the mechanism work?"},
    )

    assert response.status_code == 200
    assert response.json()["action"] == "answered"


def test_get_thread_returns_query_history() -> None:
    client = TestClient(app)
    run_id = client.post(
        "/run",
        json={"concept": "FlashAttention", "familiarity": "know_name"},
    ).json()["run_id"]
    _wait_for_complete(client, run_id)
    client.post(
        "/query",
        json={"run_id": run_id, "question": "How does the mechanism work?"},
    )

    response = client.get(f"/thread/{run_id}")

    assert response.status_code == 200
    assert response.json()["history"][0]["question"] == "How does the mechanism work?"


def test_unknown_run_returns_404() -> None:
    client = TestClient(app)

    assert client.get("/status/missing").status_code == 404
    assert client.get("/graph/missing").status_code == 404
    assert client.get("/thread/missing").status_code == 404
    assert client.post("/query", json={"run_id": "missing", "question": "q"}).status_code == 404


def test_stream_unknown_run_returns_404() -> None:
    client = TestClient(app)

    assert client.get("/run/missing/stream").status_code == 404


@pytest.mark.asyncio
async def test_stream_events_yields_snapshot_then_done() -> None:
    stream = RunStream("run")
    stream.set_snapshot({"nodes": [{"id": "a"}], "edges": [], "sources": []})
    stream.close()
    generator = _stream_events(stream)

    first = json.loads((await generator.__anext__())[len("data: "):])
    second = json.loads((await generator.__anext__())[len("data: "):])
    await generator.aclose()

    assert first["type"] == "snapshot"
    assert second["type"] == "done"


def test_post_run_registers_stream_before_build_finishes() -> None:
    client = TestClient(app)

    run_id = client.post(
        "/run",
        json={"concept": "FlashAttention", "familiarity": "know_name"},
    ).json()["run_id"]

    record = runtime.require_run(run_id)
    assert record.stream is not None
    assert record.stream.snapshot_event()["data"]["nodes"]
    _wait_for_complete(client, run_id)


def _wait_for_complete(client: TestClient, run_id: str) -> dict:
    for _ in range(50):
        status = client.get(f"/status/{run_id}").json()
        if status["stage"] == "complete":
            return status
        time.sleep(0.02)
    raise AssertionError(f"run {run_id} did not complete")
