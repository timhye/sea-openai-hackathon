from __future__ import annotations

import asyncio

import pytest

from app.task_schemas import ExecutionPlan, ExecutionStep, StepStatus, ToolDefinition, ToolRiskLevel
from app.tools.base import ToolAdapter
from app.tools.dispatcher import ToolDispatcher
from app.tools.mock_tools import register_mock_tools
from app.tools.registry import ToolRegistry


class ExplodingTool:
    definition = ToolDefinition(
        id="exploding_tool",
        name="Exploding Tool",
        description="Raises an exception.",
        capabilities=["test.explode"],
        risk_level=ToolRiskLevel.low,
        requires_approval=False,
        input_schema={},
    )

    async def invoke(self, input: dict, context: dict) -> dict:
        raise RuntimeError("boom")


class SlowTool:
    definition = ToolDefinition(
        id="slow_tool",
        name="Slow Tool",
        description="Sleeps too long.",
        capabilities=["test.slow"],
        risk_level=ToolRiskLevel.low,
        requires_approval=False,
        input_schema={},
    )

    async def invoke(self, input: dict, context: dict) -> dict:
        await asyncio.sleep(1)
        return {"ok": True}


def _registry() -> ToolRegistry:
    return register_mock_tools(ToolRegistry())


@pytest.mark.asyncio
async def test_dispatcher_executes_single_step_and_emits_artifact():
    plan = ExecutionPlan(
        rationale="read",
        steps=[
            ExecutionStep(
                id="read",
                title="Read README",
                description="Read",
                tool_id="file_reader_mock",
                input={"path": "README.md"},
            )
        ],
    )

    result = await ToolDispatcher(_registry()).dispatch(
        plan,
        context={"file_contents": {"README.md": "hello"}},
    )

    assert result.status == "completed"
    assert result.steps[0].status == StepStatus.completed
    assert result.artifacts[0].id == "read_tool_log"
    assert result.artifacts[0].type == "tool_log"
    assert result.artifacts[0].step_id == "read"


@pytest.mark.asyncio
async def test_dispatcher_executes_dependencies_in_order():
    plan = ExecutionPlan(
        rationale="multi",
        steps=[
            ExecutionStep(
                id="inspect",
                title="Inspect",
                description="Inspect",
                tool_id="repo_analyzer_mock",
                input={"files": ["a.py"]},
            ),
            ExecutionStep(
                id="report",
                title="Report",
                description="Report",
                tool_id="report_writer_mock",
                input={"title": "Report", "findings": ["ok"]},
                depends_on=["inspect"],
            ),
        ],
    )

    result = await ToolDispatcher(_registry()).dispatch(plan)

    assert [step.status for step in result.steps] == [
        StepStatus.completed,
        StepStatus.completed,
    ]
    assert [(artifact.step_id, artifact.type) for artifact in result.artifacts] == [
        ("inspect", "tool_log"),
        ("report", "markdown"),
        ("report", "tool_log"),
    ]


@pytest.mark.asyncio
async def test_dispatcher_blocks_steps_when_dependency_failed():
    plan = ExecutionPlan(
        rationale="fail",
        steps=[
            ExecutionStep(
                id="bad",
                title="Bad",
                description="Bad",
                tool_id="missing_tool",
            ),
            ExecutionStep(
                id="blocked",
                title="Blocked",
                description="Blocked",
                tool_id="report_writer_mock",
                depends_on=["bad"],
            ),
        ],
    )

    result = await ToolDispatcher(_registry()).dispatch(plan)

    assert result.status == "failed"
    assert result.steps[0].status == StepStatus.failed
    assert result.steps[1].status == StepStatus.blocked


@pytest.mark.asyncio
async def test_dispatcher_does_not_execute_unapproved_high_risk_step():
    plan = ExecutionPlan(
        rationale="approval",
        steps=[
            ExecutionStep(
                id="send",
                title="Send",
                description="Send",
                tool_id="message_sender_mock",
                input={"recipient": "demo@example.com", "message": "hi"},
                requires_approval=True,
                risk_level=ToolRiskLevel.high,
            )
        ],
    )

    result = await ToolDispatcher(_registry()).dispatch(plan)

    assert result.status == "awaiting_approval"
    assert result.steps[0].status == StepStatus.awaiting_approval
    assert result.approvals[0].step_id == "send"
    assert result.artifacts == []


@pytest.mark.asyncio
async def test_dispatcher_executes_approved_high_risk_step():
    plan = ExecutionPlan(
        rationale="approval",
        steps=[
            ExecutionStep(
                id="send",
                title="Send",
                description="Send",
                tool_id="message_sender_mock",
                input={"recipient": "demo@example.com", "message": "hi"},
                requires_approval=True,
                risk_level=ToolRiskLevel.high,
            )
        ],
    )

    result = await ToolDispatcher(_registry()).dispatch(plan, approved_step_ids={"send"})

    assert result.status == "completed"
    assert result.steps[0].status == StepStatus.completed
    assert result.artifacts[0].type == "tool_log"
    assert result.artifacts[0].data["queued"] is True


@pytest.mark.asyncio
async def test_dispatcher_handles_tool_exception():
    registry = _registry()
    registry.register_tool(ExplodingTool())
    plan = ExecutionPlan(
        rationale="boom",
        steps=[
            ExecutionStep(
                id="boom",
                title="Boom",
                description="Boom",
                tool_id="exploding_tool",
            )
        ],
    )

    result = await ToolDispatcher(registry).dispatch(plan)

    assert result.status == "failed"
    assert result.errors[0]["step_id"] == "boom"
    assert "boom" in result.errors[0]["message"]


@pytest.mark.asyncio
async def test_dispatcher_handles_timeout():
    registry = _registry()
    registry.register_tool(SlowTool())
    plan = ExecutionPlan(
        rationale="slow",
        steps=[
            ExecutionStep(
                id="slow",
                title="Slow",
                description="Slow",
                tool_id="slow_tool",
            )
        ],
    )

    result = await ToolDispatcher(registry, timeout_seconds=0.01).dispatch(plan)

    assert result.status == "failed"
    assert "timed out" in result.errors[0]["message"]


@pytest.mark.asyncio
async def test_dispatcher_treats_missing_file_output_as_failed_step():
    plan = ExecutionPlan(
        rationale="missing",
        steps=[
            ExecutionStep(
                id="missing",
                title="Read missing file",
                description="Read",
                tool_id="file_reader_mock",
                input={"path": "missing.env"},
            )
        ],
    )

    result = await ToolDispatcher(_registry()).dispatch(plan)

    assert result.status == "failed"
    assert result.steps[0].status == StepStatus.failed
    assert result.errors == [
        {"step_id": "missing", "message": "missing.env was not found."}
    ]
