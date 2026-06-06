import json

import pytest
from fastapi.testclient import TestClient

from tests.task_agent_fixtures import (
    all_task_fixtures,
    failed_tool_task,
    single_read_only_tool_task,
    task_payload,
)


def test_task_payloads_are_json_serializable_contracts():
    for fixture in all_task_fixtures():
        payload = task_payload(fixture)
        encoded = json.dumps(payload, sort_keys=True)

        assert fixture.run_id in encoded
        assert set(payload) == {
            "run_id",
            "task",
            "status",
            "plan",
            "approvals",
            "artifacts",
            "result",
            "missing_capabilities",
            "errors",
            "follow_up_of",
            "debug",
        }


def test_single_read_only_payload_completes_without_approval():
    payload = task_payload(single_read_only_tool_task())
    step = payload["plan"]["steps"][0]

    assert payload["status"] == "completed"
    assert payload["approvals"] == []
    assert step["tool_id"] == "file_reader_mock"
    assert step["status"] == "completed"
    assert step["requires_approval"] is False


def test_failed_tool_payload_exposes_step_error():
    payload = task_payload(failed_tool_task())

    assert payload["status"] == "failed"
    assert payload["plan"]["steps"][0]["status"] == "failed"
    assert payload["errors"] == [
        {"step_id": "read_missing_file", "message": "missing.env was not found."}
    ]
    assert payload["debug"]["trace_name"] == "task_run"
    assert payload["debug"]["prompt_source"] == {
        "type": "prompt_file",
        "label": "task planner v1",
        "path": "backend/prompts/task_planner/v1.md",
    }
    assert payload["debug"]["metadata"] == {
        "run_id": "run_failed_tool",
        "selected_tool_ids": ["file_reader_mock"],
        "approval_count": 0,
        "artifact_count": 0,
        "final_status": "failed",
    }
    assert payload["debug"]["errors"] == [
        {
            "step_id": "read_missing_file",
            "message": "Step failed. See task errors for user-facing details.",
        }
    ]


def test_debug_payload_does_not_log_sensitive_tool_inputs_by_default():
    payload = task_payload(failed_tool_task())
    encoded_debug = json.dumps(payload["debug"], sort_keys=True)

    assert "missing.env" not in encoded_debug
    assert "input" not in encoded_debug
    assert payload["debug"]["step_logs"][0]["metadata"] == {
        "tool_id": "file_reader_mock",
        "requires_approval": False,
    }


def test_follow_up_debug_uses_task_message_trace_name():
    fixture = next(
        item for item in all_task_fixtures() if item.run_id == "run_follow_up_refinement"
    )
    payload = task_payload(fixture)

    assert payload["debug"]["trace_name"] == "task_message"


def test_task_result_payload_carries_artifacts_and_next_actions():
    fixture = next(item for item in all_task_fixtures() if item.run_id == "run_multi_tool")
    payload = task_payload(fixture)

    assert payload["result"]["summary"] == "Repository report is ready."
    assert payload["result"]["key_artifact_ids"] == ["write_report_markdown"]
    assert payload["result"]["artifacts"][0]["id"] == "inspect_repo_tool_log"
    assert {artifact["step_id"] for artifact in payload["artifacts"]} == {
        "inspect_repo",
        "collect_context",
        "write_report",
    }
    assert payload["result"]["next_actions"] == ["Review the report."]


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app)


def test_post_tasks_returns_task_run_snapshot(client):
    resp = client.post("/tasks", json={"task": "Review this repository and write a report."})

    assert resp.status_code == 200
    data = resp.json()
    assert data["run_id"]
    assert data["status"] == "completed"
    assert data["selected_tools"][0]["tool_id"] == "repo_analyzer_mock"
    assert data["plan"]["steps"]
    assert data["artifacts"]
    assert data["debug"]["metadata"]["run_id"] == data["run_id"]
    assert data["debug"]["metadata"]["selected_tool_ids"]
    assert data["debug"]["metadata"]["final_status"] == "completed"


def test_post_tasks_reports_missing_capability(client):
    resp = client.post("/tasks", json={"task": "Schedule a calendar meeting."})

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "failed"
    assert data["missing_capabilities"] == ["calendar.write"]
    assert data["debug"]["metadata"]["final_status"] == "failed"


def test_task_approval_flow_approves_and_executes_high_risk_step(client):
    resp = client.post("/tasks", json={"task": "Send a message to the stakeholder."})
    data = resp.json()

    assert data["status"] == "awaiting_approval"
    approval = data["approvals"][0]

    approved = client.post(
        f"/tasks/{data['run_id']}/approvals/{approval['id']}",
        json={"decision": "approved"},
    )

    assert approved.status_code == 200
    next_data = approved.json()
    assert next_data["approvals"][0]["status"] == "approved"
    assert next_data["status"] == "completed"
    assert next_data["artifacts"][0]["step_id"] == approval["step_id"]


def test_task_approval_flow_rejects_without_running_step(client):
    resp = client.post("/tasks", json={"task": "Send a message to the stakeholder."})
    data = resp.json()
    approval = data["approvals"][0]

    rejected = client.post(
        f"/tasks/{data['run_id']}/approvals/{approval['id']}",
        json={"decision": "rejected"},
    )

    assert rejected.status_code == 200
    next_data = rejected.json()
    assert next_data["status"] == "failed"
    assert next_data["approvals"][0]["status"] == "rejected"
    assert next_data["plan"]["steps"][0]["status"] == "skipped"
    assert next_data["artifacts"] == []


@pytest.mark.asyncio
async def test_task_stream_endpoint_returns_event_stream_response(client):
    from app.main import stream_task

    run_id = client.post("/tasks", json={"task": "Read README.md"}).json()["run_id"]
    response = await stream_task(run_id)

    assert response.media_type == "text/event-stream"


@pytest.mark.asyncio
async def test_task_store_stream_replays_snapshot_then_events():
    from app.main import task_store

    record = await task_store.create_task("Read README.md")
    stream = task_store.stream(record.run_id)

    first = await stream.__anext__()
    second = await stream.__anext__()
    await stream.aclose()

    assert first["type"] == "snapshot"
    assert first["data"]["run_id"] == record.run_id
    assert second["seq"] > first["seq"]
    json.dumps(second)


def test_task_endpoint_reads_created_task(client):
    resp = client.post("/tasks", json={"task": "Inspect the repo and write a report."})

    assert resp.status_code == 200
    created = resp.json()
    fetched = client.get(f"/tasks/{created['run_id']}")

    assert fetched.status_code == 200
    assert fetched.json()["run_id"] == created["run_id"]
    assert fetched.json()["status"] == "completed"
