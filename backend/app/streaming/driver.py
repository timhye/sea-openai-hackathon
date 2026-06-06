"""Drive the compiled graph with ``astream`` and fan the resulting deltas onto a
run's EventBus topic.

One private ``_drive`` covers both phases:

- **build** — ``astream(initial_state)`` until the graph parks at the
  ``build_complete`` interrupt; emits a ``complete`` event when it parks.
- **query_expand** — ``astream(Command(resume=...))`` for one query turn; an
  ``expand`` grows the graph (more ``node_added``), an answered turn just yields
  ``stage`` deltas. No ``complete`` (the run simply re-parks).

The whole astream loop runs inside ``traced_run`` so every nested OpenAI call still
bundles under one Opik trace, exactly as the non-streaming ``traced_ainvoke`` path
did. ``stream_mode="updates"`` is what gives the staggered per-parent fan-out and
exposes the ``Replace`` markers the translator diffs.
"""
from app.agents.base import traced_run
from app.graph import compiled_graph
from app.streaming.bus import registry


def _complete_event(phase: str) -> dict:
    return {"type": "complete", "phase": phase, "layer": None, "seq": None, "data": {"stage": "complete"}}


def _error_event(phase: str, message: str) -> dict:
    return {"type": "error", "phase": phase, "layer": None, "seq": None, "data": {"message": message}}


async def _drive(run_id: str, payload, config: dict, *, phase: str, name: str):
    rs = registry.get(run_id) or registry.create(run_id)

    async def _consume():
        parked = False
        try:
            async for chunk in compiled_graph.astream(payload, config, stream_mode="updates"):
                # The terminating interrupt surfaces as {"__interrupt__": (Interrupt(...),)}.
                if "__interrupt__" in chunk:
                    if phase == "build":
                        rs.publish([_complete_event(phase)])
                    parked = True
                    continue
                for node_name, update in chunk.items():
                    if isinstance(update, dict):
                        rs.publish(rs.translator.translate(node_name, update, phase=phase))
        except Exception as exc:  # surface the failure to subscribers, then propagate
            rs.publish([_error_event(phase, str(exc))])
            raise
        # Fallback so build always terminates with exactly one complete, even if a
        # langgraph version ends the stream without an explicit __interrupt__ chunk.
        if phase == "build" and not parked:
            rs.publish([_complete_event(phase)])
        rs.done = True

    return await traced_run(_consume, name=name, thread_id=run_id)


async def drive_build(run_id: str, state: dict, config: dict):
    """Stream a full graph build to the run's topic, ending with a ``complete`` event."""
    return await _drive(run_id, state, config, phase="build", name="build")


async def drive_query(run_id: str, command, config: dict):
    """Stream one query turn's graph deltas (phase ``query_expand``) to the topic."""
    return await _drive(run_id, command, config, phase="query_expand", name="query")
