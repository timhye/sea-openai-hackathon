import pytest
from pydantic import ValidationError

from app.task_schemas import (
    ApprovalRequest,
    ArtifactType,
    ConversationTurn,
    ExecutionArtifact,
    ExecutionPlan,
    ExecutionStep,
    PlannerContext,
    StepStatus,
    TaskDebugInfo,
    TaskPromptSource,
    TaskResult,
    TaskStatus,
    TaskTraceMetadata,
    ToolDefinition,
    ToolRiskLevel,
    ToolSelection,
)


def test_task_status_values():
    assert {status.value for status in TaskStatus} == {
        "received",
        "planning",
        "awaiting_approval",
        "executing",
        "completed",
        "failed",
        "cancelled",
    }


def test_step_status_values():
    assert {status.value for status in StepStatus} == {
        "pending",
        "running",
        "blocked",
        "awaiting_approval",
        "completed",
        "failed",
        "skipped",
    }


def test_tool_definition_requires_risk_and_approval_metadata():
    tool = ToolDefinition.model_validate({
        "id": "repo_analyzer_mock",
        "name": "Repository Analyzer",
        "description": "Summarizes repository structure.",
        "capabilities": ["repo.read", "repo.summarize"],
        "risk_level": "low",
        "requires_approval": False,
        "input_schema": {"type": "object"},
    })

    assert tool.risk_level == ToolRiskLevel.low
    assert tool.requires_approval is False


def test_tool_definition_rejects_unknown_risk_level():
    with pytest.raises(ValidationError):
        ToolDefinition.model_validate({
            "id": "danger",
            "name": "Danger",
            "description": "Invalid tool.",
            "capabilities": [],
            "risk_level": "critical",
            "requires_approval": True,
            "input_schema": {},
        })


def test_tool_selection_carries_capability_reasoning():
    selection = ToolSelection.model_validate({
        "tool_id": "web_search_mock",
        "reason": "The task needs external background context.",
        "required_capabilities": ["web.search"],
    })

    assert selection.required_capabilities == ["web.search"]


def test_execution_step_defaults_are_explicit_and_isolated():
    first = ExecutionStep.model_validate({
        "id": "step_1",
        "title": "Inspect repo",
        "description": "Read the source tree.",
    })
    second = ExecutionStep.model_validate({
        "id": "step_2",
        "title": "Write report",
        "description": "Summarize findings.",
    })

    first.input["path"] = "backend"
    first.depends_on.append("bootstrap")

    assert first.status == StepStatus.pending
    assert first.risk_level == ToolRiskLevel.low
    assert first.requires_approval is False
    assert second.input == {}
    assert second.depends_on == []


def test_execution_step_accepts_tool_risk_and_approval():
    step = ExecutionStep.model_validate({
        "id": "send_message",
        "title": "Send update",
        "description": "Notify a user.",
        "tool_id": "message_sender_mock",
        "input": {"recipient": "demo@example.com"},
        "depends_on": ["write_report"],
        "status": "awaiting_approval",
        "risk_level": "high",
        "requires_approval": True,
    })

    assert step.status == StepStatus.awaiting_approval
    assert step.risk_level == ToolRiskLevel.high
    assert step.requires_approval is True


def test_execution_plan_contains_steps_and_rationale():
    plan = ExecutionPlan.model_validate({
        "steps": [
            {
                "id": "step_1",
                "title": "Search",
                "description": "Find relevant context.",
                "tool_id": "web_search_mock",
            }
        ],
        "rationale": "Search before writing the answer.",
    })

    assert plan.steps[0].tool_id == "web_search_mock"
    assert plan.rationale


def test_approval_request_defaults_to_pending():
    approval = ApprovalRequest.model_validate({
        "id": "approval_1",
        "step_id": "send_message",
        "tool_id": "message_sender_mock",
        "reason": "Sending an external message needs review.",
        "risk_level": "high",
    })

    assert approval.status == "pending"
    assert approval.risk_level == ToolRiskLevel.high


def test_task_result_accepts_artifacts_and_next_actions():
    result = TaskResult.model_validate({
        "summary": "Repository review complete.",
        "artifacts": [
            {
                "id": "artifact_1",
                "type": "json",
                "title": "Repository Summary",
                "data": {"files": 12},
                "step_id": "write_report",
            },
            {
                "id": "artifact_2",
                "type": "text",
                "title": "Plain Summary",
                "data": "No blockers found.",
                "step_id": "summarize",
            },
        ],
        "key_artifact_ids": ["artifact_1"],
        "next_actions": ["Review the report."],
    })

    assert isinstance(result.artifacts[0], ExecutionArtifact)
    assert result.artifacts[0].type == ArtifactType.json
    assert result.artifacts[1].step_id == "summarize"
    assert result.key_artifact_ids == ["artifact_1"]
    assert result.next_actions == ["Review the report."]


def test_execution_artifact_rejects_unknown_type_and_requires_step():
    with pytest.raises(ValidationError):
        ExecutionArtifact.model_validate({
            "id": "artifact_1",
            "type": "report",
            "title": "Report",
            "data": "body",
            "step_id": "write_report",
        })

    with pytest.raises(ValidationError):
        ExecutionArtifact.model_validate({
            "id": "artifact_2",
            "type": "markdown",
            "title": "Report",
            "data": "body",
        })


def test_planner_context_accepts_prior_conversation_and_artifacts():
    context = PlannerContext.model_validate({
        "run_id": "run_multi_tool",
        "current_message": "Make the prior report shorter.",
        "prior_turns": [
            {
                "id": "turn_1",
                "run_id": "run_multi_tool",
                "role": "user",
                "content": "Write a report.",
            }
        ],
        "artifacts": [
            {
                "id": "artifact_report",
                "type": "markdown",
                "title": "Report",
                "data": "- Finding",
                "step_id": "write_report",
            }
        ],
    })

    assert isinstance(context.prior_turns[0], ConversationTurn)
    assert context.prior_turns[0].role == "user"
    assert context.artifacts[0].id == "artifact_report"


def test_task_debug_info_makes_trace_and_prompt_source_explicit():
    debug = TaskDebugInfo.model_validate({
        "trace_name": "task_run",
        "prompt_source": {
            "type": "prompt_file",
            "label": "task planner v1",
            "path": "backend/prompts/task_planner/v1.md",
        },
        "planner_rationale": "Search before writing.",
        "selected_tools": [
            {
                "tool_id": "web_search_mock",
                "reason": "Needs context.",
                "required_capabilities": ["web.search"],
            }
        ],
        "step_logs": [
            {
                "step_id": "search",
                "span_name": "execute_step",
                "message": "Search completed.",
                "status": "completed",
                "metadata": {"tool_id": "web_search_mock"},
            }
        ],
        "metadata": {
            "run_id": "run_1",
            "selected_tool_ids": ["web_search_mock"],
            "approval_count": 0,
            "artifact_count": 1,
            "final_status": "completed",
        },
    })

    assert isinstance(debug.prompt_source, TaskPromptSource)
    assert isinstance(debug.metadata, TaskTraceMetadata)
    assert debug.trace_name == "task_run"
    assert debug.step_logs[0].span_name == "execute_step"


def test_task_schemas_are_independent_from_concept_graph_models():
    import app.schemas as graph_schemas
    import app.task_schemas as task_schemas

    assert task_schemas.ExecutionStep is not graph_schemas.GraphNode
    assert task_schemas.ExecutionArtifact is not graph_schemas.GraphSnapshot
    assert not hasattr(task_schemas, "GraphNode")
    assert not hasattr(task_schemas, "GraphEdge")
    assert not hasattr(task_schemas, "GraphSnapshot")
