# NOT a pytest test — run manually inside Docker (a few cheap gpt-4o-mini calls):
#   docker run --rm -v "<repo>/backend:/app" -w /app --env-file backend/.env \
#       ma-kds-backend python tests/smoke_opik_bundling.py
#
# Proves the bundling fix by exercising the REAL production helper
# app.agents.base.traced_ainvoke against a minimal mirror of the real graph:
# a Send fan-out into parallel workers PLUS a config-less subgraph invoke
# (the same shape as pipeline_graph.ainvoke inside graph.py). Without the fix
# each track_openai call lands as its own top-level trace; with it, all calls
# nest under one "mini_run" trace.

import asyncio
import operator
import os
from typing import Annotated, TypedDict

import opik
from opik import Opik, opik_context
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

from app.agents.base import get_client, traced_ainvoke

PROJECT = os.environ.get("OPIK_PROJECT_NAME")
MODEL = "gpt-4o-mini"
N_WORKERS = 3
EXPECTED_CALLS = N_WORKERS + 1  # 3 parallel workers + 1 subgraph call

_captured: dict = {}


async def _cheap_call(tag: str) -> str:
    client = get_client()  # track_openai-wrapped, exactly like the real agents
    resp = await client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": f"Reply with exactly: {tag}"}],
        max_tokens=5,
    )
    return resp.choices[0].message.content


# ---- mini SUBGRAPH: invoked WITHOUT config inside a node, mirroring pipeline_graph ----
class SubState(TypedDict):
    out: Annotated[list, operator.add]


async def _sub_node(state: SubState) -> dict:
    return {"out": [await _cheap_call("SUB")]}


_sb = StateGraph(SubState)
_sb.add_node("sub", _sub_node)
_sb.add_edge(START, "sub")
_sb.add_edge("sub", END)
subgraph = _sb.compile()


# ---- mini MAIN graph: capture-trace -> Send fan-out into parallel workers ----
class MainState(TypedDict):
    n: int
    results: Annotated[list, operator.add]


async def capture_node(state: MainState) -> dict:
    # Runs inside traced_ainvoke's @opik.track scope. If context propagation works,
    # this is the bundling trace; if it doesn't, there is no current trace.
    td = opik_context.get_current_trace_data()
    _captured["trace_id"] = td.id if td else None
    return {}


async def worker_node(state: dict) -> dict:
    txt = await _cheap_call(f"W{state['i']}")
    if state["i"] == 0:
        # one worker drives the config-less subgraph — the detachment risk case
        sub = await subgraph.ainvoke({"out": []})
        return {"results": [txt] + sub["out"]}
    return {"results": [txt]}


def _fan_out(state: MainState):
    return [Send("worker", {"i": i}) for i in range(state["n"])]


_mb = StateGraph(MainState)
_mb.add_node("capture", capture_node)
_mb.add_node("worker", worker_node)
_mb.add_edge(START, "capture")
_mb.add_conditional_edges("capture", _fan_out, ["worker"])
_mb.add_edge("worker", END)
app = _mb.compile()


async def main() -> None:
    if not os.environ.get("OPIK_API_KEY"):
        raise SystemExit("OPIK_API_KEY not set — run with --env-file backend/.env")

    print(f"Firing ONE run = {EXPECTED_CALLS} cheap {MODEL} calls "
          f"({N_WORKERS} parallel workers + 1 config-less subgraph)...\n")

    # The exact production helper. config={} is fine — the mini graph has no checkpointer.
    result = await traced_ainvoke(
        app, {"n": N_WORKERS, "results": []}, {},
        name="mini_run", thread_id="mini-bundle-thread",
    )
    print("run results:", result["results"])

    trace_id = _captured.get("trace_id")
    if not trace_id:
        print("\nNOT BUNDLED ❌ no Opik trace context was active inside the graph")
        raise SystemExit(1)

    client = Opik()
    client.flush()
    spans = client.search_spans(
        project_name=PROJECT, trace_id=trace_id,
        max_results=100, wait_for_at_least=EXPECTED_CALLS, wait_for_timeout=30,
    )
    print(f"\nTrace id seen inside graph: {trace_id}")
    print(f"Spans nested under this ONE trace: {len(spans)} (expected >= {EXPECTED_CALLS})")
    for s in spans:
        print(f"  - {s.name} [{getattr(s, 'type', '?')}]")

    ok = len(spans) >= EXPECTED_CALLS
    print("\nRESULT:", "BUNDLED ✅ all calls under one trace"
          if ok else "NOT BUNDLED ❌ calls scattered")
    print(f"Open the 'mini_run' trace in Opik (project {PROJECT!r}) to eyeball the nesting.")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    asyncio.run(main())
