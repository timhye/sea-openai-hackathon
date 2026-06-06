from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.artifacts import artifacts_from_tool_output
from app.task_schemas import (
    ApprovalRequest,
    ExecutionArtifact,
    ExecutionPlan,
    ExecutionStep,
    StepStatus,
    TaskDebugInfo,
    TaskPromptSource,
    TaskResult,
    TaskStatus,
    TaskTraceMetadata,
    ToolRiskLevel,
    ToolSelection,
)
from app.tools.mock_tools import register_mock_tools
from app.tools.registry import ToolRegistry


@dataclass(frozen=True)
class TaskAgentFixture:
    run_id: str
    task: str
    status: TaskStatus
    plan: ExecutionPlan
    result: TaskResult | None = None
    approvals: list[ApprovalRequest] = field(default_factory=list)
    artifacts: list[ExecutionArtifact] = field(default_factory=list)
    missing_capabilities: list[str] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    follow_up_of: str | None = None
    debug: TaskDebugInfo | None = None


def create_task_tool_registry() -> ToolRegistry:
    return register_mock_tools(ToolRegistry())


def single_read_only_tool_task() -> TaskAgentFixture:
    step = ExecutionStep(
        id="read_readme",
        title="Read README",
        description="Read the repository README before answering.",
        tool_id="file_reader_mock",
        input={"path": "README.md"},
        status=StepStatus.completed,
    )
    artifact = artifacts_from_tool_output(
        step_id=step.id,
        tool_id=step.tool_id or "tool",
        output={
            "tool_id": step.tool_id,
            "path": "README.md",
            "content": "Setup instructions are available.",
            "found": True,
        },
    )[0]
    return TaskAgentFixture(
        run_id="run_single_read_only",
        task="Read README.md and summarize the setup instructions.",
        status=TaskStatus.completed,
        plan=ExecutionPlan(steps=[step], rationale="Read-only file access is enough."),
        result=TaskResult(
            summary="README.md was read successfully.",
            artifacts=[artifact],
            key_artifact_ids=[artifact.id],
            next_actions=["Share setup summary."],
        ),
        artifacts=[artifact],
    )


def multi_tool_task() -> TaskAgentFixture:
    steps = [
        ExecutionStep(
            id="inspect_repo",
            title="Inspect repository",
            description="Summarize source tree shape.",
            tool_id="repo_analyzer_mock",
            input={"path": "backend", "files": ["app/main.py", "app/config.py"]},
            status=StepStatus.completed,
        ),
        ExecutionStep(
            id="collect_context",
            title="Collect context",
            description="Collect background references.",
            tool_id="web_search_mock",
            input={"query": "task agent execution plans"},
            depends_on=["inspect_repo"],
            status=StepStatus.completed,
        ),
        ExecutionStep(
            id="write_report",
            title="Write report",
            description="Write a concise implementation report.",
            tool_id="report_writer_mock",
            input={"title": "Task Agent Report", "findings": ["Schemas exist", "Tools registered"]},
            depends_on=["inspect_repo", "collect_context"],
            status=StepStatus.completed,
        ),
    ]
    artifacts = [
        *artifacts_from_tool_output(
            step_id="inspect_repo",
            tool_id="repo_analyzer_mock",
            output={
                "tool_id": "repo_analyzer_mock",
                "path": "backend",
                "file_count": 2,
                "files": ["app/main.py", "app/config.py"],
                "summary": "Analyzed 2 files under backend.",
            },
        ),
        *artifacts_from_tool_output(
            step_id="collect_context",
            tool_id="web_search_mock",
            output={
                "tool_id": "web_search_mock",
                "query": "task agent execution plans",
                "results": [
                    {
                        "title": "Mock result for task agent execution plans",
                        "url": "mock://search/task-agent-execution-plans",
                        "snippet": "Deterministic background context.",
                    }
                ],
            },
        ),
        *artifacts_from_tool_output(
            step_id="write_report",
            tool_id="report_writer_mock",
            output={
                "tool_id": "report_writer_mock",
                "artifact": {
                    "type": "markdown",
                    "title": "Task Agent Report",
                    "data": "- Schemas exist\n- Tools registered",
                },
            },
        ),
    ]
    report_artifact = next(
        artifact for artifact in artifacts if artifact.id == "write_report_markdown"
    )
    return TaskAgentFixture(
        run_id="run_multi_tool",
        task="Inspect the repo, collect context, and write a report.",
        status=TaskStatus.completed,
        plan=ExecutionPlan(steps=steps, rationale="Analyze before researching, then write."),
        result=TaskResult(
            summary="Repository report is ready.",
            artifacts=artifacts,
            key_artifact_ids=[report_artifact.id],
            next_actions=["Review the report."],
        ),
        artifacts=artifacts,
    )


def approval_required_task() -> TaskAgentFixture:
    step = ExecutionStep(
        id="send_update",
        title="Send stakeholder update",
        description="Queue an outbound status update.",
        tool_id="message_sender_mock",
        input={"recipient": "demo@example.com", "message": "The task is ready for review."},
        status=StepStatus.awaiting_approval,
        risk_level=ToolRiskLevel.high,
        requires_approval=True,
    )
    approval = ApprovalRequest(
        id="approval_send_update",
        step_id=step.id,
        tool_id=step.tool_id,
        reason="Outbound messages require user approval.",
        risk_level=ToolRiskLevel.high,
    )
    return TaskAgentFixture(
        run_id="run_approval_required",
        task="Send a stakeholder update after review.",
        status=TaskStatus.awaiting_approval,
        plan=ExecutionPlan(steps=[step], rationale="The only action is high risk."),
        approvals=[approval],
    )


def missing_capability_task() -> TaskAgentFixture:
    step = ExecutionStep(
        id="schedule_meeting",
        title="Schedule follow-up",
        description="Schedule a follow-up meeting.",
        status=StepStatus.blocked,
    )
    return TaskAgentFixture(
        run_id="run_missing_capability",
        task="Schedule a meeting with the project team.",
        status=TaskStatus.failed,
        plan=ExecutionPlan(steps=[step], rationale="No registered tool can write calendars."),
        missing_capabilities=["calendar.write"],
        errors=[
            {
                "step_id": step.id,
                "message": "No tool registered for capability calendar.write.",
            }
        ],
    )


def failed_tool_task() -> TaskAgentFixture:
    step = ExecutionStep(
        id="read_missing_file",
        title="Read missing config",
        description="Read a config file that is not present in the fixture context.",
        tool_id="file_reader_mock",
        input={"path": "missing.env"},
        status=StepStatus.failed,
    )
    return TaskAgentFixture(
        run_id="run_failed_tool",
        task="Read missing.env and summarize it.",
        status=TaskStatus.failed,
        plan=ExecutionPlan(steps=[step], rationale="The file read must succeed first."),
        errors=[{"step_id": step.id, "message": "missing.env was not found."}],
    )


def artifact_producing_task() -> TaskAgentFixture:
    step = ExecutionStep(
        id="write_release_note",
        title="Write release note",
        description="Create a markdown release note.",
        tool_id="report_writer_mock",
        input={"title": "Release Note", "findings": ["Task schemas", "Tool registry"]},
        status=StepStatus.completed,
    )
    artifact = ExecutionArtifact(
        id="artifact_release_note",
        type="markdown",
        title="Release Note",
        data="## Release Note\n\n- Task schemas\n- Tool registry",
        step_id=step.id,
    )
    return TaskAgentFixture(
        run_id="run_artifact_producing",
        task="Write a release note for the task agent work.",
        status=TaskStatus.completed,
        plan=ExecutionPlan(steps=[step], rationale="Report writing produces the artifact."),
        result=TaskResult(
            summary="Release note produced.",
            artifacts=[artifact],
            key_artifact_ids=[artifact.id],
            next_actions=["Review markdown."],
        ),
        artifacts=[artifact],
    )


def follow_up_refinement_task() -> TaskAgentFixture:
    steps = [
        ExecutionStep(
            id="review_existing_report",
            title="Review existing report",
            description="Read the previous artifact before refining it.",
            tool_id="file_reader_mock",
            input={"path": "reports/task-agent.md"},
            status=StepStatus.completed,
        ),
        ExecutionStep(
            id="refine_report",
            title="Refine report",
            description="Add approval guidance to the existing report.",
            tool_id="report_writer_mock",
            input={"title": "Refined Task Agent Report", "findings": ["Approval gate added"]},
            depends_on=["review_existing_report"],
            status=StepStatus.completed,
        ),
    ]
    artifact = ExecutionArtifact(
        id="artifact_refined_report",
        type="markdown",
        title="Refined Task Agent Report",
        data="- Approval gate added",
        step_id="refine_report",
    )
    return TaskAgentFixture(
        run_id="run_follow_up_refinement",
        task="Refine the previous task report with approval guidance.",
        status=TaskStatus.completed,
        plan=ExecutionPlan(steps=steps, rationale="Refine only after reading the prior result."),
        result=TaskResult(
            summary="Prior report refined.",
            artifacts=[artifact],
            key_artifact_ids=[artifact.id],
            next_actions=["Send for approval."],
        ),
        artifacts=[artifact],
        follow_up_of="run_multi_tool",
    )


def all_task_fixtures() -> list[TaskAgentFixture]:
    return [
        single_read_only_tool_task(),
        multi_tool_task(),
        approval_required_task(),
        missing_capability_task(),
        failed_tool_task(),
        artifact_producing_task(),
        follow_up_refinement_task(),
    ]


def _debug_info(fixture: TaskAgentFixture) -> TaskDebugInfo:
    selected_tools = [
        ToolSelection(
            tool_id=tool_id,
            reason=f"Selected for planned step '{step.title}'.",
            required_capabilities=[],
        )
        for step in fixture.plan.steps
        if (tool_id := step.tool_id)
    ]
    return TaskDebugInfo(
        trace_name="task_message" if fixture.follow_up_of else "task_run",
        prompt_source=TaskPromptSource(
            type="prompt_file",
            label="task planner v1",
            path="backend/prompts/task_planner/v1.md",
        ),
        planner_rationale=fixture.plan.rationale,
        selected_tools=selected_tools,
        step_logs=[
            {
                "step_id": step.id,
                "span_name": "execute_step",
                "message": f"{step.title}: {step.status.value}.",
                "status": step.status,
                "metadata": {
                    "tool_id": step.tool_id,
                    "requires_approval": step.requires_approval,
                },
            }
            for step in fixture.plan.steps
        ],
        errors=[
            {
                "step_id": error.get("step_id"),
                "message": "Step failed. See task errors for user-facing details.",
            }
            for error in fixture.errors
        ],
        metadata=TaskTraceMetadata(
            run_id=fixture.run_id,
            selected_tool_ids=[selection.tool_id for selection in selected_tools],
            approval_count=len(fixture.approvals),
            artifact_count=len(fixture.artifacts),
            final_status=fixture.status,
        ),
    )


def task_payload(fixture: TaskAgentFixture) -> dict[str, Any]:
    debug = fixture.debug or _debug_info(fixture)
    return {
        "run_id": fixture.run_id,
        "task": fixture.task,
        "status": fixture.status.value,
        "plan": fixture.plan.model_dump(mode="json"),
        "approvals": [approval.model_dump(mode="json") for approval in fixture.approvals],
        "artifacts": [artifact.model_dump(mode="json") for artifact in fixture.artifacts],
        "result": fixture.result.model_dump(mode="json") if fixture.result else None,
        "missing_capabilities": list(fixture.missing_capabilities),
        "errors": list(fixture.errors),
        "follow_up_of": fixture.follow_up_of,
        "debug": debug.model_dump(mode="json"),
    }


def task_events(fixture: TaskAgentFixture) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = [
        {
            "type": "snapshot",
            "seq": 0,
            "run_id": fixture.run_id,
            "data": task_payload(fixture),
        }
    ]

    seq = 1
    for step in fixture.plan.steps:
        if step.status == StepStatus.awaiting_approval:
            approval = next(
                approval for approval in fixture.approvals if approval.step_id == step.id
            )
            events.append({
                "type": "approval_required",
                "seq": seq,
                "run_id": fixture.run_id,
                "data": approval.model_dump(mode="json"),
            })
            seq += 1
        elif step.status == StepStatus.failed:
            error = next(
                (item for item in fixture.errors if item.get("step_id") == step.id),
                {"step_id": step.id, "message": "Step failed."},
            )
            events.append({
                "type": "step_failed",
                "seq": seq,
                "run_id": fixture.run_id,
                "data": error,
            })
            seq += 1
        else:
            events.append({
                "type": "step_updated",
                "seq": seq,
                "run_id": fixture.run_id,
                "data": {"step_id": step.id, "status": step.status.value},
            })
            seq += 1

    for artifact in fixture.artifacts:
        events.append({
            "type": "artifact_created",
            "seq": seq,
            "run_id": fixture.run_id,
            "data": artifact.model_dump(mode="json"),
        })
        seq += 1

    if fixture.status == TaskStatus.failed:
        events.append({
            "type": "task_failed",
            "seq": seq,
            "run_id": fixture.run_id,
            "data": {"status": fixture.status.value, "errors": fixture.errors},
        })
    elif fixture.status == TaskStatus.awaiting_approval:
        events.append({
            "type": "task_status",
            "seq": seq,
            "run_id": fixture.run_id,
            "data": {"status": fixture.status.value},
        })
    else:
        events.append({
            "type": "task_completed",
            "seq": seq,
            "run_id": fixture.run_id,
            "data": {
                "status": fixture.status.value,
                "result": fixture.result.model_dump(mode="json") if fixture.result else None,
            },
        })

    return events


def events_after_snapshot(
    events: list[dict[str, Any]],
    snapshot_seq: int,
) -> list[dict[str, Any]]:
    return [event for event in events if event["seq"] > snapshot_seq]
