# NOT a pytest test — run manually inside Docker (spends OpenAI tokens + web search):
#   docker run --rm -v ${PWD}/backend:/app --env-file backend/.env -e PYTHONPATH=/app \
#       makds-backend python tests/smoke_build.py
#
# Drives the REAL compiled_graph end-to-end at full depth (max_depth=3) with
# gpt-4o-mini, pausing at the build_complete interrupt. Reports the built graph
# so we can eyeball groundedness/structure. All LLM calls are Opik-traced.
#
# Models are NOT chosen here — they come from app.config.settings
# (settings.main_model / cheap_model / embedding_model, gpt-4o-mini by default for dev).
# Override via the corresponding env vars in backend/.env to change them.

import asyncio
import os
from collections import Counter

from app.graph import compiled_graph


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


async def main() -> None:
    concept, familiarity = "FlashAttention", "know_name"
    max_depth = int(os.environ.get("BUILD_MAX_DEPTH", "3"))
    config = {"configurable": {"thread_id": f"smoke-build-d{max_depth}"}}

    print(f"Building graph for '{concept}' (familiarity={familiarity}, max_depth={max_depth})...\n")
    await compiled_graph.ainvoke(_initial_state(concept, familiarity, max_depth), config)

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

    # integrity checks
    ids = [n.get("id") for n in nodes]
    dup_ids = [i for i, c in Counter(ids).items() if c > 1]
    node_id_set = set(ids)
    dangling = [e for e in edges if e.get("source") not in node_id_set or e.get("target") not in node_id_set]
    print("\nINTEGRITY")
    print(f"  duplicate node ids : {dup_ids or 'none'}")
    print(f"  dangling edges     : {len(dangling)}")

    print("\nSAMPLE NODES")
    for n in nodes:
        if n.get("layer") in ("L2", "L3"):
            srcs = n.get("sources", [])
            print(f"  [{n.get('layer')}] {n.get('label')!r} <- parent={n.get('parent_id')} "
                  f"sources={len(srcs)} support={n.get('support_level')}")

    print("\nSAMPLE SOURCES")
    for s in sources[:8]:
        print(f"  [{s.get('local_id')}] {s.get('title')!r} ({s.get('publisher')}) {s.get('url')}")

    # flush Opik traces before the process exits (best-effort: optional dependency)
    try:
        import opik
    except ImportError:
        print("\n(opik flush skipped: opik not installed)")
    else:
        try:
            opik.flush_tracker()
            print("\nOpik traces flushed.")
        except Exception as exc:
            print(f"\n(opik flush failed: {exc})")

    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
