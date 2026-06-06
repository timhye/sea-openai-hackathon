from app.agents.execution_planner import ExecutionPlanner
from app.task_schemas import StepStatus
from app.tools.mock_tools import register_mock_tools
from app.tools.registry import ToolRegistry


def _planner() -> ExecutionPlanner:
    return ExecutionPlanner(register_mock_tools(ToolRegistry()))


def test_planner_selects_tools_for_repo_report_task_in_deterministic_order():
    output = _planner().plan("Review this repository and write a report.")

    assert [selection.tool_id for selection in output.selected_tools] == [
        "repo_analyzer_mock",
        "report_writer_mock",
    ]
    assert [step.tool_id for step in output.plan.steps] == [
        "repo_analyzer_mock",
        "report_writer_mock",
    ]
    assert output.plan.steps[1].depends_on == [output.plan.steps[0].id]


def test_planner_marks_message_tool_as_awaiting_approval():
    output = _planner().plan("Send a message to the stakeholder.")
    step = output.plan.steps[0]

    assert step.tool_id == "message_sender_mock"
    assert step.requires_approval is True
    assert step.status == StepStatus.awaiting_approval


def test_planner_reports_missing_capabilities_without_fake_tools():
    output = _planner().plan("Schedule a calendar meeting with the team.")

    assert output.missing_capabilities == ["calendar.write"]
    assert output.plan.steps[0].tool_id is None
    assert output.intent.required_capabilities == ["calendar.write"]


def test_planner_reports_travel_booking_as_missing_capability():
    output = _planner().plan("Book a flight.")

    assert output.selected_tools == []
    assert output.missing_capabilities == ["travel.book"]
    assert output.intent.required_capabilities == ["travel.book"]


def test_planner_selects_draft_before_send_for_approval_smoke():
    output = _planner().plan("Draft and send a message to the team.")

    assert [selection.tool_id for selection in output.selected_tools] == [
        "report_writer_mock",
        "message_sender_mock",
    ]
    assert output.plan.steps[1].depends_on == [output.plan.steps[0].id]


def test_planner_builds_file_reader_input_from_task_path():
    output = _planner().plan("Read backend/config/config.yaml and summarize it.")

    assert output.plan.steps[0].tool_id == "file_reader_mock"
    assert output.plan.steps[0].input["path"] == "backend/config/config.yaml"
