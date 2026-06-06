from __future__ import annotations

import pytest
from langgraph.types import Command

from app.task_graph import compiled_task_graph


def _base_state(task: str) -> dict:
    return {
        "run_id": "test-task-run",
        "task": task,
        "user_context": {},
        "status": "created",
        "intent": None,
        "required_capabilities": [],
        "selected_tools": [],
        "plan": None,
        "steps": [],
        "approvals": [],
        "artifacts": [],
        "result": None,
        "errors": [],
        "conversation_turns": [],
    }


@pytest.mark.asyncio
async def test_task_graph_reaches_completed_without_approval():
    run_id = "task-runtime-no-approval"
    final_state = await compiled_task_graph.ainvoke(
        _base_state("Create a short repo summary"),
        {"configurable": {"thread_id": run_id}},
    )

    assert final_state["status"] == "completed"
    assert final_state["result"]["status"] == "ok"
    assert final_state["plan"] is not None
    assert final_state["steps"]


@pytest.mark.asyncio
async def test_task_graph_pauses_and_can_resume_after_approval():
    run_id = "task-runtime-approval"
    interrupted = False
    async for chunk in compiled_task_graph.astream(
        _base_state("Delete stale build artifacts"),
        {"configurable": {"thread_id": run_id}},
        stream_mode="updates",
    ):
        if "__interrupt__" in chunk:
            interrupted = True
            break

    state = await compiled_task_graph.aget_state({"configurable": {"thread_id": run_id}})
    assert interrupted is True
    assert state.values.get("status") == "awaiting_approval"
    assert state.values.get("approvals") == []

    resumed = await compiled_task_graph.ainvoke(
        Command(resume={"approvals": [{"approved": True, "reason": "safe to continue"}]}),
        {"configurable": {"thread_id": run_id}},
    )
    assert resumed["status"] == "completed"
    assert resumed["result"]["status"] == "ok"
