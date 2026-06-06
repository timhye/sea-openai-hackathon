from __future__ import annotations

import re
from dataclasses import dataclass

from app.agents.base import traced_task_span
from app.plan_validation import validate_execution_plan
from app.task_schemas import (
    ExecutionPlan,
    ExecutionStep,
    StepStatus,
    TaskIntent,
    ToolSelection,
)
from app.tools.registry import ToolRegistry


@dataclass(frozen=True)
class PlannerOutput:
    intent: TaskIntent
    selected_tools: list[ToolSelection]
    plan: ExecutionPlan
    missing_capabilities: list[str]


class ExecutionPlanner:
    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry

    def plan(
        self,
        task: str,
        selected_tools: list[ToolSelection] | None = None,
    ) -> PlannerOutput:
        clean_task = task.strip()
        required_capabilities = capabilities_for_task(clean_task)
        missing_capabilities = [
            capability
            for capability in required_capabilities
            if not self.registry.find_tools_by_capability(capability)
        ]
        selections = selected_tools or select_tools(clean_task, self.registry)
        raw_plan = build_plan(clean_task, selections, self.registry)
        plan = validate_execution_plan(raw_plan, self.registry)
        return PlannerOutput(
            intent=TaskIntent(
                task=clean_task,
                summary=summarize_task(clean_task),
                required_capabilities=required_capabilities,
            ),
            selected_tools=selections,
            plan=plan,
            missing_capabilities=missing_capabilities,
        )


@traced_task_span("classify_intent")
def capabilities_for_task(task: str) -> list[str]:
    text = task.lower()
    capabilities: list[str] = []
    if any(word in text for word in ["repo", "repository", "codebase"]):
        capabilities.append("repo.read")
    if any(word in text for word in ["read", "file", "config", "readme"]):
        capabilities.append("file.read")
    if any(word in text for word in ["search", "research", "web", "latest"]):
        capabilities.append("web.search")
    if any(word in text for word in ["report", "summary", "summarize", "write", "brief", "draft", "create"]):
        capabilities.append("report.write")
    if any(word in text for word in ["send", "email", "message", "notify"]):
        capabilities.append("message.send")
    if any(word in text for word in ["calendar", "meeting", "schedule"]):
        capabilities.append("calendar.write")
    if any(word in text for word in ["flight", "travel", "book"]):
        capabilities.append("travel.book")
    if not capabilities:
        capabilities.append("report.write")
    return _dedupe(capabilities)


@traced_task_span("select_tools")
def select_tools(task: str, registry: ToolRegistry) -> list[ToolSelection]:
    selections: list[ToolSelection] = []
    for capability in capabilities_for_task(task):
        tools = registry.find_tools_by_capability(capability)
        if not tools:
            continue
        tool = tools[0]
        if any(selection.tool_id == tool.definition.id for selection in selections):
            continue
        selections.append(
            ToolSelection(
                tool_id=tool.definition.id,
                reason=f"Provides {capability} for this task.",
                required_capabilities=[capability],
            )
        )
    return selections


@traced_task_span("build_plan")
def build_plan(
    task: str,
    selected_tools: list[ToolSelection],
    registry: ToolRegistry,
) -> ExecutionPlan:
    steps: list[ExecutionStep] = []
    prior_step_ids: list[str] = []

    for index, selection in enumerate(selected_tools, start=1):
        adapter = registry.get_tool(selection.tool_id)
        step_id = f"step_{index}_{selection.tool_id}"
        step = ExecutionStep(
            id=step_id,
            title=title_for_tool(selection.tool_id),
            description=adapter.definition.description,
            tool_id=selection.tool_id,
            input=input_for_tool(selection.tool_id, task),
            depends_on=list(prior_step_ids) if should_depend_on_prior(selection.tool_id) else [],
            status=StepStatus.awaiting_approval
            if adapter.definition.requires_approval
            else StepStatus.pending,
            risk_level=adapter.definition.risk_level,
            requires_approval=adapter.definition.requires_approval,
        )
        steps.append(step)
        prior_step_ids.append(step_id)

    if not steps:
        steps.append(
            ExecutionStep(
                id="step_1_reason",
                title="Reason through task",
                description="No matching tool is registered, so capture a clear blocked result.",
                input={},
            )
        )

    return ExecutionPlan(
        steps=steps,
        rationale="Execute selected tools in deterministic dependency order.",
    )


def summarize_task(task: str) -> str:
    return task if len(task) <= 120 else f"{task[:117]}..."


def title_for_tool(tool_id: str) -> str:
    titles = {
        "repo_analyzer_mock": "Inspect repository",
        "web_search_mock": "Collect web context",
        "report_writer_mock": "Write report",
        "file_reader_mock": "Read file",
        "message_sender_mock": "Send message",
    }
    return titles.get(tool_id, tool_id.replace("_", " ").title())


def input_for_tool(tool_id: str, task: str) -> dict:
    if tool_id == "repo_analyzer_mock":
        return {"path": "backend", "files": ["app/main.py", "app/task_schemas.py"]}
    if tool_id == "web_search_mock":
        return {"query": task}
    if tool_id == "report_writer_mock":
        return {"title": "Task Agent Report", "findings": [task]}
    if tool_id == "file_reader_mock":
        return {"path": file_path_for_task(task)}
    if tool_id == "message_sender_mock":
        return {
            "recipient": "demo@example.com",
            "message": task,
        }
    return {}


def file_path_for_task(task: str) -> str:
    match = re.search(r"([A-Za-z0-9_./-]+\.(?:env|md|txt|yaml|yml|json|py|ts|tsx))", task)
    return match.group(1) if match else "README.md"


def should_depend_on_prior(tool_id: str) -> bool:
    return tool_id in {"web_search_mock", "report_writer_mock", "message_sender_mock"}


def _dedupe(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        if value not in result:
            result.append(value)
    return result
