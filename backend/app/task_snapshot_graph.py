from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.checkpointing import make_checkpointer


def _write_snapshot(state: dict) -> dict:
    return dict(state)


def build_task_snapshot_graph():
    builder = StateGraph(dict)
    builder.add_node("write_snapshot", _write_snapshot)
    builder.add_edge(START, "write_snapshot")
    builder.add_edge("write_snapshot", END)
    return builder.compile(checkpointer=make_checkpointer())


compiled_task_snapshot_graph = build_task_snapshot_graph()
