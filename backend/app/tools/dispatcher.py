from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from app.agents.base import traced_task_span
from app.task_schemas import (
    ApprovalRequest,
    ExecutionArtifact,
    ExecutionPlan,
    ExecutionStep,
    StepStatus,
    TaskResult,
    TaskStatus,
)
from app.tools.registry import ToolRegistry


@dataclass
class DispatchResult:
    status: TaskStatus
    steps: list[ExecutionStep]
    approvals: list[ApprovalRequest] = field(default_factory=list)
    artifacts: list[ExecutionArtifact] = field(default_factory=list)
    result: TaskResult | None = None
    errors: list[dict[str, Any]] = field(default_factory=list)


class ToolDispatcher:
    def __init__(self, registry: ToolRegistry, timeout_seconds: float = 5.0) -> None:
        self.registry = registry
        self.timeout_seconds = timeout_seconds

    async def dispatch(
        self,
        plan: ExecutionPlan,
        *,
        context: dict[str, Any] | None = None,
        approved_step_ids: set[str] | None = None,
    ) -> DispatchResult:
        context = context or {}
        approved_step_ids = approved_step_ids or set()
        steps = [step.model_copy(deep=True) for step in plan.steps]
        approvals: list[ApprovalRequest] = []
        artifacts: list[ExecutionArtifact] = []
        errors: list[dict[str, Any]] = []
        completed_step_ids: set[str] = set()
        failed_step_ids: set[str] = set()

        for index, step in enumerate(steps):
            if any(dependency in failed_step_ids for dependency in step.depends_on):
                steps[index] = step.model_copy(update={"status": StepStatus.blocked})
                continue
            if not all(dependency in completed_step_ids for dependency in step.depends_on):
                steps[index] = step.model_copy(update={"status": StepStatus.blocked})
                continue
            if step.requires_approval and step.id not in approved_step_ids:
                pending_step = step.model_copy(update={"status": StepStatus.awaiting_approval})
                steps[index] = pending_step
                approvals.append(approval_for_step(pending_step))
                continue
            if step.tool_id is None:
                steps[index] = step.model_copy(update={"status": StepStatus.completed})
                completed_step_ids.add(step.id)
                continue
            if not isinstance(step.input, dict):
                failed = _fail_step(step, "Step input must be a dict.")
                steps[index] = failed
                failed_step_ids.add(step.id)
                errors.append({"step_id": step.id, "message": "Step input must be a dict."})
                continue

            running_step = step.model_copy(update={"status": StepStatus.running})
            steps[index] = running_step
            try:
                adapter = self.registry.get_tool(step.tool_id)
                invoke_tool = traced_task_span(
                    "execute_step",
                    metadata={"step_id": step.id, "tool_id": step.tool_id},
                )(adapter.invoke)
                output = await asyncio.wait_for(
                    invoke_tool(
                        step.input,
                        {
                            **context,
                            "approval_id": approval_for_step(step).id
                            if step.requires_approval
                            else None,
                        },
                    ),
                    timeout=self.timeout_seconds,
                )
            except KeyError:
                message = f"Unknown tool: {step.tool_id}"
                steps[index] = _fail_step(step, message)
                failed_step_ids.add(step.id)
                errors.append({"step_id": step.id, "message": message})
                continue
            except TimeoutError:
                message = f"Tool timed out: {step.tool_id}"
                steps[index] = _fail_step(step, message)
                failed_step_ids.add(step.id)
                errors.append({"step_id": step.id, "message": message})
                continue
            except Exception as exc:  # pragma: no cover - exercised by tests with a fake.
                message = f"Tool failed: {exc}"
                steps[index] = _fail_step(step, message)
                failed_step_ids.add(step.id)
                errors.append({"step_id": step.id, "message": message})
                continue
            if is_failed_tool_output(output):
                message = failure_message_for_output(step, output)
                steps[index] = _fail_step(step, message)
                failed_step_ids.add(step.id)
                errors.append({"step_id": step.id, "message": message})
                continue

            completed = step.model_copy(update={"status": StepStatus.completed})
            steps[index] = completed
            completed_step_ids.add(step.id)
            artifacts.append(artifact_from_tool_output(completed, output))

        if approvals:
            status = TaskStatus.awaiting_approval
            result = None
        elif errors:
            status = TaskStatus.failed
            result = synthesize_result(
                status=TaskStatus.failed,
                artifacts=artifacts,
                completed_step_count=len(completed_step_ids),
            )
        else:
            status = TaskStatus.completed
            result = synthesize_result(
                status=TaskStatus.completed,
                artifacts=artifacts,
                completed_step_count=len(completed_step_ids),
            )

        return DispatchResult(
            status=status,
            steps=steps,
            approvals=approvals,
            artifacts=artifacts,
            result=result,
            errors=errors,
        )


def approval_for_step(step: ExecutionStep) -> ApprovalRequest:
    return ApprovalRequest(
        id=f"approval_{step.id}",
        step_id=step.id,
        tool_id=step.tool_id,
        reason="This step uses a tool marked as requiring approval.",
        risk_level=step.risk_level,
    )


def artifact_from_tool_output(step: ExecutionStep, output: dict[str, Any]) -> ExecutionArtifact:
    raw_artifact = output.get("artifact") if isinstance(output, dict) else None
    if isinstance(raw_artifact, dict):
        return ExecutionArtifact(
            id=f"artifact_{step.id}",
            type=str(raw_artifact.get("type", "tool_output")),
            title=str(raw_artifact.get("title", step.title)),
            data=raw_artifact.get("data", output),
            step_id=step.id,
        )

    return ExecutionArtifact(
        id=f"artifact_{step.id}",
        type="tool_output",
        title=step.title,
        data=output,
        step_id=step.id,
    )


def is_failed_tool_output(output: dict[str, Any]) -> bool:
    return output.get("found") is False or output.get("ok") is False


def failure_message_for_output(step: ExecutionStep, output: dict[str, Any]) -> str:
    if output.get("found") is False:
        path = output.get("path")
        if not path and isinstance(step.input, dict):
            path = step.input.get("path")
        return f"{path or step.title} was not found."
    return str(output.get("message") or f"Tool reported failure: {step.tool_id}")


@traced_task_span("synthesize_result")
def synthesize_result(
    *,
    status: TaskStatus,
    artifacts: list[ExecutionArtifact],
    completed_step_count: int,
) -> TaskResult:
    if status == TaskStatus.failed:
        return TaskResult(
            summary="Task failed before all steps completed.",
            artifacts=artifacts,
            next_actions=["Review failed or blocked steps."],
        )
    return TaskResult(
        summary=f"Completed {completed_step_count} step(s).",
        artifacts=artifacts,
        next_actions=["Review generated artifacts."],
    )


def _fail_step(step: ExecutionStep, message: str) -> ExecutionStep:
    return step.model_copy(
        update={
            "status": StepStatus.failed,
            "input": {**step.input, "_error": message}
            if isinstance(step.input, dict)
            else step.input,
        }
    )
