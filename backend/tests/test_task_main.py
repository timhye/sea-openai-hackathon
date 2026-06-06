import json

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
