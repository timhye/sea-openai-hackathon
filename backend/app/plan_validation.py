from __future__ import annotations

from collections import defaultdict, deque
from typing import Iterable

from app.task_schemas import (
    ExecutionPlan,
    ExecutionStep,
    StepStatus,
    ToolRiskLevel,
)
from app.tools.registry import ToolRegistry


class PlanValidationError(ValueError):
    pass


def validate_execution_plan(plan: ExecutionPlan, registry: ToolRegistry) -> ExecutionPlan:
    if not plan.steps:
        raise PlanValidationError("Plan must include at least one step.")

    steps = [_repair_step_tool_metadata(step, registry) for step in plan.steps]
    _validate_unique_step_ids(steps)
    _validate_dependencies_exist(steps)
    _validate_acyclic(steps)
    _validate_step_inputs(steps)

    return ExecutionPlan(steps=_topological_order(steps), rationale=plan.rationale)


def _repair_step_tool_metadata(
    step: ExecutionStep,
    registry: ToolRegistry,
) -> ExecutionStep:
    if step.tool_id is None:
        return step

    adapter = registry.get_tool(step.tool_id)
    definition = adapter.definition
    patch = {
        "risk_level": definition.risk_level,
        "requires_approval": definition.requires_approval,
    }
    if definition.risk_level == ToolRiskLevel.high or definition.requires_approval:
        patch["requires_approval"] = True
        if step.status in {StepStatus.pending, StepStatus.running}:
            patch["status"] = StepStatus.awaiting_approval
    return step.model_copy(update=patch)


def _validate_unique_step_ids(steps: Iterable[ExecutionStep]) -> None:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for step in steps:
        if step.id in seen:
            duplicates.add(step.id)
        seen.add(step.id)
    if duplicates:
        raise PlanValidationError(f"Duplicate step id(s): {', '.join(sorted(duplicates))}")


def _validate_dependencies_exist(steps: list[ExecutionStep]) -> None:
    step_ids = {step.id for step in steps}
    missing = sorted(
        {
            dependency
            for step in steps
            for dependency in step.depends_on
            if dependency not in step_ids
        }
    )
    if missing:
        raise PlanValidationError(f"Unknown dependency id(s): {', '.join(missing)}")


def _validate_acyclic(steps: list[ExecutionStep]) -> None:
    ordered = _topological_order(steps)
    if len(ordered) != len(steps):
        raise PlanValidationError("Plan dependencies contain a cycle.")


def _validate_step_inputs(steps: Iterable[ExecutionStep]) -> None:
    invalid = [step.id for step in steps if not isinstance(step.input, dict)]
    if invalid:
        raise PlanValidationError(f"Step input must be a dict: {', '.join(invalid)}")


def _topological_order(steps: list[ExecutionStep]) -> list[ExecutionStep]:
    by_id = {step.id: step for step in steps}
    original_index = {step.id: index for index, step in enumerate(steps)}
    incoming_count = {step.id: len(step.depends_on) for step in steps}
    children: dict[str, list[str]] = defaultdict(list)

    for step in steps:
        for dependency in step.depends_on:
            children[dependency].append(step.id)

    ready = deque(
        sorted(
            [step.id for step in steps if incoming_count[step.id] == 0],
            key=original_index.get,
        )
    )
    ordered: list[ExecutionStep] = []

    while ready:
        step_id = ready.popleft()
        ordered.append(by_id[step_id])
        for child_id in sorted(children[step_id], key=original_index.get):
            incoming_count[child_id] -= 1
            if incoming_count[child_id] == 0:
                ready.append(child_id)

    return ordered
