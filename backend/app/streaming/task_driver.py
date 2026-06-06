from __future__ import annotations

from app.agents.base import traced_run
from app.streaming.bus import registry
from app.task_graph import compiled_task_graph


def _complete_event(phase: str) -> dict:
    return {
        "type": "complete",
        "phase": phase,
        "layer": None,
        "seq": None,
        "data": {"status": "complete"},
    }


def _error_event(phase: str, message: str) -> dict:
    return {
        "type": "error",
        "phase": phase,
        "layer": None,
        "seq": None,
        "data": {"message": message},
    }


async def _drive(run_id: str, payload, config: dict, *, phase: str, name: str):
    rs = registry.get(run_id) or registry.create(run_id)

    async def _consume():
        parked = False
        try:
            async for chunk in compiled_task_graph.astream(payload, config, stream_mode="updates"):
                if "__interrupt__" in chunk:
                    for interrupt in chunk["__interrupt__"]:
                        if hasattr(interrupt, "value"):
                            rs.publish([rs.translator.approval_requested_event(interrupt.value, phase=phase)])
                    parked = True
                    continue
                for node_name, update in chunk.items():
                    if isinstance(update, dict):
                        rs.publish(rs.translator.translate(node_name, update, phase=phase))
        except Exception as exc:
            rs.publish([_error_event(phase, str(exc))])
            raise
        if phase == "run" and not parked:
            rs.publish([_complete_event(phase)])
        rs.done = True

    return await traced_run(_consume, name=name, thread_id=run_id)


async def drive_task(run_id: str, state: dict, config: dict):
    """Stream a full task run and emit task-oriented events."""
    return await _drive(run_id, state, config, phase="run", name="task_run")


async def drive_task_resume(run_id: str, command, config: dict, *, phase: str = "resume"):
    """Resume a parked task run (typically from /tasks/{id}/approve or /cancel)."""
    return await _drive(run_id, command, config, phase=phase, name="task_resume")
