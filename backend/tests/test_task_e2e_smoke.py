from fastapi.testclient import TestClient


def _client() -> TestClient:
    from app.main import app

    return TestClient(app)


def test_smoke_simple_read_only_repo_task():
    data = _client().post(
        "/tasks",
        json={"task": "Summarize this repo structure."},
    ).json()

    assert data["status"] == "completed"
    assert any(
        selection["tool_id"] == "repo_analyzer_mock"
        for selection in data["selected_tools"]
    )
    assert data["plan"]["steps"]
    assert any(artifact["step_id"] for artifact in data["artifacts"])
    assert data["result"]["summary"].startswith("Completed")


def test_smoke_multi_tool_research_brief_task():
    data = _client().post(
        "/tasks",
        json={"task": "Research a topic and create an implementation brief."},
    ).json()

    assert data["status"] == "completed"
    assert [selection["tool_id"] for selection in data["selected_tools"]] == [
        "web_search_mock",
        "report_writer_mock",
    ]
    artifact_types = {artifact["type"] for artifact in data["artifacts"]}
    assert {"tool_output", "report"} <= artifact_types


def test_smoke_approval_required_reject_and_approve_paths():
    rejected_client = _client()
    rejected_run = rejected_client.post(
        "/tasks",
        json={"task": "Draft and send a message to the team."},
    ).json()

    assert rejected_run["status"] == "awaiting_approval"
    assert [selection["tool_id"] for selection in rejected_run["selected_tools"]] == [
        "report_writer_mock",
        "message_sender_mock",
    ]
    approval = rejected_run["approvals"][0]
    rejected = rejected_client.post(
        f"/tasks/{rejected_run['run_id']}/approvals/{approval['id']}",
        json={"decision": "rejected"},
    ).json()

    assert rejected["status"] == "failed"
    assert rejected["artifacts"]
    assert all(
        artifact["step_id"] != approval["step_id"]
        for artifact in rejected["artifacts"]
    )

    approved_client = _client()
    approved_run = approved_client.post(
        "/tasks",
        json={"task": "Draft and send a message to the team."},
    ).json()
    approved = approved_client.post(
        f"/tasks/{approved_run['run_id']}/approvals/{approved_run['approvals'][0]['id']}",
        json={"decision": "approved"},
    ).json()

    assert approved["status"] == "completed"
    assert any(
        artifact["step_id"] == approved_run["approvals"][0]["step_id"]
        for artifact in approved["artifacts"]
    )


def test_smoke_missing_capability_does_not_fake_unsafe_execution():
    data = _client().post("/tasks", json={"task": "Book a flight."}).json()

    assert data["status"] == "failed"
    assert data["missing_capabilities"] == ["travel.book"]
    assert data["artifacts"] == []


def test_smoke_failed_tool_task_surfaces_failed_step():
    data = _client().post(
        "/tasks",
        json={"task": "Read missing.env and summarize it."},
    ).json()

    assert data["status"] == "failed"
    assert any(step["status"] == "failed" for step in data["plan"]["steps"])
    assert data["errors"][0]["message"] == "missing.env was not found."
    assert data["result"]["summary"] == "Task failed before all steps completed."
