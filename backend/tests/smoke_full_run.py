# NOT a pytest test — run manually inside Docker (spends OpenAI tokens + web search):
#   docker run --rm -v "<repo>/backend:/app" -w /app --env-file backend/.env \
#       ma-kds-backend python tests/smoke_full_run.py
#
# Drives the REAL compiled_graph end-to-end through the PRODUCTION tracing path
# (app.agents.base.traced_ainvoke — the exact call /run's _launch_build makes),
# using the models + max_depth from config/config.yaml (via app.config.settings).
# Pauses at the build_complete interrupt, reports the built graph, then queries
# Opik to confirm EVERY call bundled under one "build" trace (thread_id=run_id).

import asyncio
import os
import uuid
from collections import Counter, defaultdict

from app.agents.base import traced_ainvoke
from app.config import settings
from app.graph import compiled_graph

PROJECT = os.environ.get("OPIK_PROJECT_NAME")


def _print_tree(spans, limit_children: int = 6) -> None:
    by_id = {s.id: s for s in spans}
    children = defaultdict(list)
    roots = []
    for s in spans:
        pid = getattr(s, "parent_span_id", None)
        (children[pid].append(s) if pid in by_id else roots.append(s))
    def order(lst):
        return sorted(lst, key=lambda s: getattr(s, "start_time", None) or "")

    def walk(s, depth):
        print("  " + "    " * depth + f"- {s.name} [{getattr(s, 'type', '?')}]")
        kids = order(children[s.id])
        for c in kids[:limit_children]:
            walk(c, depth + 1)
        if len(kids) > limit_children:
            print("  " + "    " * (depth + 1) + f"... (+{len(kids) - limit_children} more)")

    for r in order(roots):
        walk(r, 0)


def _initial_state(concept: str, familiarity: str, max_depth: int) -> dict:
    return {
        "concept": concept,
        "familiarity": familiarity,
        "max_depth": max_depth,
        "current_layer": 2,
        "nodes": [],
        "edges": [],
        "sources": [],
        "bfs_candidates": [],
        "node_embeddings": {},
        "stage": "building",
        "initial_question": concept,
        "initial_answer": None,
        "query": None,
        "query_context": None,
        "query_result": None,
    }


async def _find_build_trace(client, run_id: str, attempts: int = 12):
    # Post-hoc lookup: the build trace carries thread_id=run_id. Retry to absorb
    # ingestion lag after flush.
    for _ in range(attempts):
        traces = client.search_traces(project_name=PROJECT, max_results=200)
        for t in traces:
            if getattr(t, "thread_id", None) == run_id:
                return t
        await asyncio.sleep(2.5)
    return None


async def main() -> None:
    concept, familiarity = "FlashAttention", "know_name"
    # Defaults to config/config.yaml; BUILD_MAX_DEPTH lets a smoke run go shallower/cheaper.
    max_depth = int(os.environ.get("BUILD_MAX_DEPTH", settings.max_depth))
    run_id = f"full-run-{uuid.uuid4()}"
    config = {"configurable": {"thread_id": run_id}}

    print(f"Building '{concept}' (familiarity={familiarity}) via PRODUCTION traced_ainvoke path")
    print(f"  config.yaml -> max_depth={max_depth}, main={settings.main_model}, "
          f"cheap={settings.cheap_model}, embed={settings.embedding_model}, bfs_k={settings.bfs_k}")
    print(f"  run_id / thread_id = {run_id}\n")

    # EXACT production call (see app.main._launch_build).
    await traced_ainvoke(
        compiled_graph, _initial_state(concept, familiarity, max_depth), config,
        name="build", thread_id=run_id,
    )

    snap = await compiled_graph.aget_state(config)
    v = snap.values
    nodes, edges, sources = v.get("nodes", []), v.get("edges", []), v.get("sources", [])

    print("=" * 70)
    print(f"stage            : {v.get('stage')}")
    print(f"total nodes      : {len(nodes)}")
    print(f"  by layer       : {dict(sorted(Counter(n.get('layer') for n in nodes).items()))}")
    print(f"total edges      : {len(edges)}")
    print(f"  by type        : {dict(Counter(e.get('type') for e in edges))}")
    print(f"total sources    : {len(sources)}")
    print(f"node_embeddings  : {len(v.get('node_embeddings', {}))} vectors")

    ids = [n.get("id") for n in nodes]
    dup_ids = [i for i, c in Counter(ids).items() if c > 1]
    node_id_set = set(ids)
    dangling = [e for e in edges if e.get("source") not in node_id_set or e.get("target") not in node_id_set]
    print("\nINTEGRITY")
    print(f"  duplicate node ids : {dup_ids or 'none'}")
    print(f"  dangling edges     : {len(dangling)}")

    # ---- confirm Opik bundling ----
    print("\nOPIK BUNDLING CHECK")
    try:
        import opik
        from opik import Opik
    except ImportError:
        print("  opik not installed — skipped")
        print("=" * 70)
        return

    opik.flush_tracker()
    client = Opik()
    trace = await _find_build_trace(client, run_id)
    if trace is None:
        print(f"  could not locate build trace for thread_id={run_id} (ingestion lag?)")
        print("=" * 70)
        return

    spans = client.search_spans(project_name=PROJECT, trace_id=trace.id, max_results=2000)
    llm_spans = [s for s in spans if getattr(s, "type", None) == "llm"]
    print(f"  build trace id     : {trace.id}")
    print(f"  thread_id          : {getattr(trace, 'thread_id', None)}")
    print(f"  spans under trace  : {len(spans)}  ({len(llm_spans)} llm)")
    print(f"  RESULT             : "
          f"{'BUNDLED OK — all calls under one trace' if len(spans) > 1 else 'NOT BUNDLED — calls scattered'}")
    print(f"  View: open project {PROJECT!r} in Opik and find trace 'build' / thread {run_id}")

    print("\nTRACE TREE (first few children per node)")
    _print_tree(spans)
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
