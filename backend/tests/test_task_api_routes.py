from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app)


def test_get_tools_route_returns_registered_tools(client):
    resp = client.get("/tools")

    assert resp.status_code == 200
    tool_ids = {tool["id"] for tool in resp.json()["tools"]}
    assert "repo_analyzer_mock" in tool_ids


def test_task_message_route_rejects_unknown_run(client):
    resp = client.post(
        "/tasks/does-not-exist/messages",
        json={"role": "user", "message": "go deeper"},
    )

    assert resp.status_code == 404


def test_task_message_route_accepts_known_run(client):
    run = client.post("/tasks", json={"task": "Read README.md"}).json()

    resp = client.post(
        f"/tasks/{run['run_id']}/messages",
        json={"role": "user", "message": "go deeper"},
    )

    assert resp.status_code == 200
    assert resp.json()["run_id"] == run["run_id"]


def test_task_approve_returns_409_without_pending_approval(client):
    run = client.post("/tasks", json={"task": "Read README.md"}).json()

    resp = client.post(
        f"/tasks/{run['run_id']}/approve",
        json={"approved": True, "reason": "ok"},
    )

    assert resp.status_code == 409


def test_task_approve_resolves_pending_approval(client):
    run = client.post("/tasks", json={"task": "Send a message to the stakeholder."}).json()

    resp = client.post(
        f"/tasks/{run['run_id']}/approve",
        json={"approved": True, "reason": "ok"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["approvals"][0]["status"] == "approved"


def test_task_cancel_rejects_completed_run(client):
    run = client.post("/tasks", json={"task": "Read README.md"}).json()

    resp = client.post(f"/tasks/{run['run_id']}/cancel")

    assert resp.status_code == 409


def test_task_cancel_marks_pending_approval_run_cancelled(client):
    run = client.post("/tasks", json={"task": "Send a message to the stakeholder."}).json()

    resp = client.post(f"/tasks/{run['run_id']}/cancel")

    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"
