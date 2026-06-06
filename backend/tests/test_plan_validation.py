import pytest

from app.plan_validation import PlanValidationError, validate_execution_plan
from app.task_schemas import ExecutionPlan, ExecutionStep, StepStatus, ToolRiskLevel
from app.tools.mock_tools import register_mock_tools
from app.tools.registry import ToolRegistry


def _registry() -> ToolRegistry:
    return register_mock_tools(ToolRegistry())


def test_validation_rejects_duplicate_step_ids():
    plan = ExecutionPlan(
        rationale="bad",
        steps=[
            ExecutionStep(id="same", title="A", description="A"),
            ExecutionStep(id="same", title="B", description="B"),
        ],
    )

    with pytest.raises(PlanValidationError, match="Duplicate"):
        validate_execution_plan(plan, _registry())


def test_validation_rejects_missing_dependencies():
    plan = ExecutionPlan(
        rationale="bad",
        steps=[
            ExecutionStep(
                id="write_report",
                title="Write",
                description="Write",
                depends_on=["missing"],
            )
        ],
    )

    with pytest.raises(PlanValidationError, match="Unknown dependency"):
        validate_execution_plan(plan, _registry())


def test_validation_rejects_dependency_cycles():
    plan = ExecutionPlan(
        rationale="bad",
        steps=[
            ExecutionStep(id="a", title="A", description="A", depends_on=["b"]),
            ExecutionStep(id="b", title="B", description="B", depends_on=["a"]),
        ],
    )

    with pytest.raises(PlanValidationError, match="cycle"):
        validate_execution_plan(plan, _registry())


def test_validation_rejects_unknown_tool_ids():
    plan = ExecutionPlan(
        rationale="bad",
        steps=[
            ExecutionStep(
                id="unknown",
                title="Unknown",
                description="Unknown",
                tool_id="missing_tool",
            )
        ],
    )

    with pytest.raises(KeyError, match="missing_tool"):
        validate_execution_plan(plan, _registry())


def test_validation_repairs_high_risk_tool_metadata():
    plan = ExecutionPlan(
        rationale="approval",
        steps=[
            ExecutionStep(
                id="send_message",
                title="Send",
                description="Send",
                tool_id="message_sender_mock",
                risk_level=ToolRiskLevel.low,
                requires_approval=False,
            )
        ],
    )

    repaired = validate_execution_plan(plan, _registry())
    step = repaired.steps[0]

    assert step.risk_level == ToolRiskLevel.high
    assert step.requires_approval is True
    assert step.status == StepStatus.awaiting_approval


def test_validation_orders_dependencies_deterministically():
    plan = ExecutionPlan(
        rationale="order",
        steps=[
            ExecutionStep(id="write", title="Write", description="Write", depends_on=["read"]),
            ExecutionStep(id="read", title="Read", description="Read"),
        ],
    )

    repaired = validate_execution_plan(plan, _registry())

    assert [step.id for step in repaired.steps] == ["read", "write"]
