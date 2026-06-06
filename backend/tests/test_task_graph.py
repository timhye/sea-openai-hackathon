from app.task_schemas import StepStatus, TaskStatus, ToolRiskLevel
from tests.task_agent_fixtures import (
    all_task_fixtures,
    approval_required_task,
    artifact_producing_task,
    create_task_tool_registry,
    missing_capability_task,
    multi_tool_task,
)


def test_task_fixtures_have_valid_plan_dependencies_and_tool_ids():
    registry = create_task_tool_registry()

    for fixture in all_task_fixtures():
        step_ids = [step.id for step in fixture.plan.steps]
        assert len(step_ids) == len(set(step_ids))

        for index, step in enumerate(fixture.plan.steps):
            assert all(dependency in step_ids[:index] for dependency in step.depends_on)
            if step.tool_id:
                adapter = registry.get_tool(step.tool_id)
                assert step.risk_level == adapter.definition.risk_level
                assert step.requires_approval == adapter.definition.requires_approval


def test_multi_tool_fixture_preserves_dependency_order():
    fixture = multi_tool_task()
    steps = {step.id: step for step in fixture.plan.steps}

    assert list(steps) == ["inspect_repo", "collect_context", "write_report"]
    assert steps["collect_context"].depends_on == ["inspect_repo"]
    assert steps["write_report"].depends_on == ["inspect_repo", "collect_context"]
    assert fixture.status == TaskStatus.completed


def test_approval_fixture_blocks_high_risk_message_step():
    fixture = approval_required_task()
    step = fixture.plan.steps[0]

    assert fixture.status == TaskStatus.awaiting_approval
    assert step.status == StepStatus.awaiting_approval
    assert step.risk_level == ToolRiskLevel.high
    assert step.requires_approval is True
    assert fixture.approvals[0].step_id == step.id
    assert fixture.approvals[0].tool_id == "message_sender_mock"


def test_missing_capability_fixture_has_no_registered_adapter():
    registry = create_task_tool_registry()
    fixture = missing_capability_task()

    assert fixture.missing_capabilities == ["calendar.write"]
    assert registry.find_tools_by_capability("calendar.write") == []
    assert fixture.plan.steps[0].status == StepStatus.blocked
    assert fixture.status == TaskStatus.failed


def test_artifact_fixture_links_artifacts_to_completed_steps():
    fixture = artifact_producing_task()
    completed_step_ids = {
        step.id for step in fixture.plan.steps if step.status == StepStatus.completed
    }

    assert fixture.artifacts
    assert {artifact.step_id for artifact in fixture.artifacts} <= completed_step_ids
    assert fixture.result is not None
    assert fixture.result.artifacts == fixture.artifacts
