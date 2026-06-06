# NOT a pytest test — run manually inside Docker (a few cheap gpt-4o-mini calls):
#   docker run --rm -v "<repo>/backend:/app" -w /app -e PYTHONPATH=/app \
#       --env-file backend/.env ma-kds-backend python tests/smoke_opik_nesting.py
#
# Proves PIPELINE-SHAPED nesting is achievable: @opik.track on the node/agent
# functions creates intermediate spans, so the trace tree mirrors the pyramid
# (pipeline[node] -> research/expansion/linker -> llm) instead of being flat.
# Mirrors the real shape: parallel Send fan-out into run_pipeline_node, each
# invoking a config-less subgraph of research -> expansion -> linker.

import asyncio
import operator
import os
from collections import defaultdict
from typing import Annotated, TypedDict

import opik
from opik import Opik, opik_context
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

from app.agents.base import get_client, traced_ainvoke

PROJECT = os.environ.get("OPIK_PROJECT_NAME")
MODEL = "gpt-4o-mini"
PARENTS = ["Mechanism", "Prerequisites"]  # 2 parallel pipelines
_captured: dict = {}


async def _call(tag: str) -> str:
    resp = await get_client().chat.completions.create(
        model=MODEL, messages=[{"role": "user", "content": f"Reply with exactly: {tag}"}], max_tokens=5,
    )
    return resp.choices[0].message.content


# ---- agents: each gets its own @track span; llm calls nest under it ----
class PipeState(TypedDict):
    parent: str
    out: Annotated[list, operator.add]


@opik.track(name="research")
async def research_node(state: PipeState) -> dict:
    await _call("R1")
    await _call("R2")  # real research does 2 web searches
    return {"out": ["research"]}


@opik.track(name="expansion")
async def expansion_node(state: PipeState) -> dict:
    await _call("E")
    return {"out": ["expansion"]}


@opik.track(name="linker")
async def linker_node(state: PipeState) -> dict:
    await _call("L")
    return {"out": ["linker"]}


_pb = StateGraph(PipeState)
_pb.add_node("research", research_node)
_pb.add_node("expansion", expansion_node)
_pb.add_node("linker", linker_node)
_pb.add_edge(START, "research")
_pb.add_edge("research", "expansion")
_pb.add_edge("expansion", "linker")
_pb.add_edge("linker", END)
pipeline_graph = _pb.compile()


# ---- main graph: Send fan-out into run_pipeline_node (one @track span per node) ----
class MainState(TypedDict):
    parents: list
    out: Annotated[list, operator.add]


@opik.track(name="pipeline")
async def run_pipeline_node(state: dict) -> dict:
    # dynamic span name + a layer tag so you can group by level even without a layer span
    opik_context.update_current_span(name=f"pipeline[{state['parent']}]", metadata={"layer": "L2"})
    if "trace_id" not in _captured:
        td = opik_context.get_current_trace_data()
        _captured["trace_id"] = td.id if td else None
    res = await pipeline_graph.ainvoke({"parent": state["parent"], "out": []})  # config-less, like the real graph
    return {"out": [res]}


def _fan_out(state: MainState):
    return [Send("run_pipeline", {"parent": p}) for p in state["parents"]]


_mb = StateGraph(MainState)
_mb.add_node("run_pipeline", run_pipeline_node)
_mb.add_conditional_edges(START, _fan_out, ["run_pipeline"])
_mb.add_edge("run_pipeline", END)
app = _mb.compile()


def _print_tree(spans) -> None:
    by_id = {s.id: s for s in spans}
    children = defaultdict(list)
    roots = []
    for s in spans:
        pid = getattr(s, "parent_span_id", None)
        (children[pid].append(s) if pid in by_id else roots.append(s))
    def children_sorted(lst):
        return sorted(lst, key=lambda s: getattr(s, "start_time", None) or "")

    def walk(s, depth):
        print("  " + "    " * depth + f"- {s.name} [{getattr(s, 'type', '?')}]")
        for c in children_sorted(children[s.id]):
            walk(c, depth + 1)

    for r in children_sorted(roots):
        walk(r, 0)


async def main() -> None:
    if not os.environ.get("OPIK_API_KEY"):
        raise SystemExit("OPIK_API_KEY not set — run with --env-file backend/.env")
    n_calls = len(PARENTS) * 4  # research(2)+expansion(1)+linker(1)
    print(f"Firing {len(PARENTS)} parallel pipelines = {n_calls} cheap {MODEL} calls...\n")

    await traced_ainvoke(app, {"parents": PARENTS, "out": []}, {}, name="nesting_demo", thread_id="nesting-demo")

    trace_id = _captured.get("trace_id")
    if not trace_id:
        raise SystemExit("NOT NESTED ❌ no trace context inside graph")

    client = Opik()
    client.flush()
    spans = client.search_spans(project_name=PROJECT, trace_id=trace_id, max_results=500,
                                wait_for_at_least=n_calls, wait_for_timeout=30)
    print(f"Trace {trace_id} — {len(spans)} spans. Tree:\n")
    _print_tree(spans)
    print(f"\nOpen trace 'nesting_demo' in Opik project {PROJECT!r} to see it visually.")


if __name__ == "__main__":
    asyncio.run(main())
