from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents.task_classifier import classify_task
from app.agents.tool_selector import select_tools
from app.config import settings
from app.task_state import TaskState


def _normalize_run_id(raw: object) -> str:
    return str(raw)


def intake_task(state: TaskState) -> dict:
    return {
        "status": "running",
        "run_id": _normalize_run_id(state["run_id"]),
        "task": state["task"],
        "user_context": state["user_context"],
        "intent": state.get("intent") or None,
        "required_capabilities": list(state["required_capabilities"]),
        "selected_tools": list(state["selected_tools"]),
        "plan": state.get("plan"),
        "steps": [],
        "approvals": [],
        "artifacts": [],
        "result": None,
        "errors": [],
        "conversation_turns": [{"role": "user", "message": state["task"]}],
    }


def classify_intent_node(state: TaskState) -> dict:
    inferred = classify_task(state["task"])
    return {
        "intent": inferred["intent"],
        "required_capabilities": inferred["required_capabilities"],
    }


def infer_capabilities_node(state: TaskState) -> dict:
    ordered = list(dict.fromkeys(state["required_capabilities"]))
    return {"required_capabilities": ordered, "status": "running"}


def select_tools_node(state: TaskState) -> dict:
    selected_tools, _ = select_tools(state["required_capabilities"])
    if selected_tools:
        return {"selected_tools": selected_tools, "status": "running"}
    return {
        "selected_tools": [],
        "errors": [
            {
                "code": "missing_capabilities",
                "message": "No available tools match the required capabilities.",
                "required_capabilities": state["required_capabilities"],
            }
        ],
        "status": "error",
    }


def build_plan_node(state: TaskState) -> dict:
    steps = []
    for index, tool in enumerate(state["selected_tools"], start=1):
        steps.append(
            {
                "id": f"step-{index}",
                "tool_id": tool["tool_id"],
                "status": "pending",
                "summary": f"Run {tool['tool_id']} for task intent.",
            }
        )
    if not steps:
        steps = [{"id": "step-1", "tool_id": None, "status": "pending", "summary": "Summarize directly."}]

    return {
        "plan": {
            "id": "plan-1",
            "title": state["task"],
            "steps": steps,
        },
        "steps": [
            {
                "id": "plan-created",
                "status": "completed",
                "summary": "Plan has been created.",
            }
        ],
        "status": "running",
    }


def validate_plan_node(state: TaskState) -> dict:
    requires_approval = "destructive_action" in state["required_capabilities"]
    return {
        "status": "awaiting_approval" if requires_approval else "approved",
        "errors": [],
    }

def _latest_approval_from_interrupt(resume_value: object) -> dict | None:
    if isinstance(resume_value, dict):
        if "approved" in resume_value:
            return resume_value
        approvals = resume_value.get("approvals")
        if isinstance(approvals, list) and approvals:
            candidate = approvals[-1]
            if isinstance(candidate, dict):
                return candidate
        return None
    if isinstance(resume_value, list) and resume_value:
        candidate = resume_value[-1]
        if isinstance(candidate, dict):
            return candidate
    return None


def approval_gate_node(state: TaskState) -> dict:
    if state["status"] == "cancelled":
        return {"status": "cancelled"}
    if state["status"] == "awaiting_approval":
        resume_value = interrupt({"status": "awaiting_approval", "reason": "human_confirmation_required"})
        approval = _latest_approval_from_interrupt(resume_value)
        if approval is None:
            return {"status": "awaiting_approval"}
        if bool(approval.get("approved")) is True:
            return {"status": "approved", "approvals": [approval]}
        if approval.get("approved") is False:
            return {"status": "cancelled", "approvals": [approval]}
        return {
            "status": "awaiting_approval",
            "errors": [{"message": "approval decision was not recognized"}],
        }
    return {"status": state["status"]}


def _artifact_for_step(tool_id: str | None, index: int) -> dict:
    return {
        "id": f"artifact-{index}",
        "source": tool_id or "system",
        "status": "created",
        "value": f"artifact from {tool_id or 'direct path'}",
    }


def _merge_plan_steps(plan_steps: list[dict], state_steps: Iterable[dict]) -> list[dict]:
    updates = [dict(step) for step in state_steps]
    for step in updates:
        if step in (None,):
            continue
        step["status"] = "completed"
    merged = {}
    for step in updates:
        merged[step["id"]] = step
    for step in plan_steps:
        if step["id"] not in merged:
            merged[step["id"]] = {**step, "status": "completed"}
    return list(merged.values())


def execute_plan_node(state: TaskState) -> dict:
    if state["status"] == "cancelled":
        return {
            "status": "cancelled",
            "result": {"status": "cancelled", "message": "Execution was cancelled."},
        }

    plan_steps = (state.get("plan") or {}).get("steps", []) if state.get("plan") else []
    resolved_steps = _merge_plan_steps(plan_steps, state["steps"])
    artifacts = [
        _artifact_for_step(step.get("tool_id"), index)
        for index, step in enumerate(plan_steps, start=1)
        if isinstance(step, dict) and step.get("id")
    ]

    return {
        "status": "executing",
        "steps": resolved_steps,
        "artifacts": artifacts,
    }


def synthesize_result_node(state: TaskState) -> dict:
    if state["status"] == "cancelled":
        return {
            "result": {
                "status": "cancelled",
                "summary": "Task execution was cancelled.",
            },
            "status": "completed",
        }
    return {
        "result": {
            "status": "ok",
            "summary": f"Synthesized result for '{state['task']}'",
            "steps": len(state["steps"]),
        },
        "status": "completed",
        "artifacts": [
            {
                "id": "final-summary",
                "source": "task_orchestrator",
                "status": "created",
                "value": "result ready",
            }
        ],
    }


def complete_node(state: TaskState) -> dict:
    return {"status": "completed", "result": state.get("result")}


def _route_approval(state: TaskState) -> str:
    if state["status"] == "cancelled":
        return "synthesize_result"
    return "execute_plan"


def _make_checkpointer():
    backend = (settings.checkpoint_backend or "memory").lower()
    if backend == "memory":
        return MemorySaver()
    if backend == "sqlite":
        from langgraph.checkpoint.sqlite import SqliteSaver

        path = Path(settings.checkpoint_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), check_same_thread=False)
        return SqliteSaver(conn)
    raise ValueError(f"Unsupported checkpoint_backend: {settings.checkpoint_backend}")


def build_task_graph():
    builder = StateGraph(TaskState)

    builder.add_node("intake_task", intake_task)
    builder.add_node("classify_intent", classify_intent_node)
    builder.add_node("infer_capabilities", infer_capabilities_node)
    builder.add_node("select_tools", select_tools_node)
    builder.add_node("build_plan", build_plan_node)
    builder.add_node("validate_plan", validate_plan_node)
    builder.add_node("approval_gate", approval_gate_node)
    builder.add_node("execute_plan", execute_plan_node)
    builder.add_node("synthesize_result", synthesize_result_node)
    builder.add_node("complete", complete_node)

    builder.add_edge(START, "intake_task")
    builder.add_edge("intake_task", "classify_intent")
    builder.add_edge("classify_intent", "infer_capabilities")
    builder.add_edge("infer_capabilities", "select_tools")
    builder.add_edge("select_tools", "build_plan")
    builder.add_edge("build_plan", "validate_plan")
    builder.add_conditional_edges(
        "approval_gate",
        _route_approval,
        {"execute_plan": "execute_plan", "synthesize_result": "synthesize_result"},
    )
    builder.add_edge("validate_plan", "approval_gate")
    builder.add_edge("execute_plan", "synthesize_result")
    builder.add_edge("synthesize_result", "complete")
    builder.add_edge("complete", END)

    return builder.compile(checkpointer=_make_checkpointer())


compiled_task_graph = build_task_graph()
