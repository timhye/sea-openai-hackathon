"""Legacy concept-map graph runtime.

The task-agent pivot uses `/tasks` routes and `app.task_runtime` as the active
runtime. This module remains available for compatibility and can be disabled at
the route layer with `ENABLE_LEGACY_CONCEPT_GRAPH=false`.
"""

from __future__ import annotations

import math
import sqlite3
from pathlib import Path

from langgraph.graph import StateGraph, START
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt, Send

from app.agents.base import get_client, load_prompt, traced_node
from app.config import settings
from app.pipeline_graph import pipeline_graph
from app.postprocessing import postprocess_node
from app.reconciliation import reconcile_node
from app.schemas import QueryAgentOutput
from app.semantic_links import semantic_link_node
from app.state import MainState, PipelineState, Replace


_L1_ANCHORS = [
    ("prerequisites", "Prerequisites"),
    ("mechanism", "Mechanism"),
    ("failure_modes", "Failure Modes"),
    ("history", "History & Motivation"),
    ("applications", "Applications"),
]

def initialize_node(state: dict) -> dict:
    concept = state["concept"]
    l0_id = concept.lower().replace(" ", "_")
    l0 = {
        "id": l0_id,
        "label": concept,
        "layer": "L0",
        "summary": f"The concept of {concept}.",
        "sources": [],
        "support_level": "strong",
        "parent_id": None,
    }

    anchors = []
    for anchor_id, anchor_label in _L1_ANCHORS:
        anchors.append(
            {
                "id": anchor_id,
                "label": anchor_label,
                "layer": "L1",
                "summary": f"{anchor_label} of {concept}.",
                "sources": [],
                "support_level": "strong",
                "parent_id": l0_id,
            }
        )

    return {
        "nodes": [l0] + anchors,
        "edges": [],
        "sources": [],
        "bfs_candidates": anchors,
        "current_layer": 2,
        "stage": "building",
    }


def _make_sends(state: MainState) -> list[Send]:
    layer = f"L{state['current_layer']}"
    return [
        Send(
            "pipeline_subgraph",
            {
                "concept": state["concept"],
                "parent_id": node["id"],
                "parent_label": node.get("label", node["id"]),
                "parent_summary": node.get("summary", ""),
                "parent_edge_type": "explains",
                "layer": layer,
                "findings": [],
                "expansion": None,
                "result_nodes": [],
                "result_edges": [],
                "result_sources": [],
            },
        )
        for node in state["bfs_candidates"]
    ]


_PRIORITY_WEIGHT = {"high": 1.0, "medium": 0.5, "low": 0.1}


def bfs_score(node: dict) -> float:
    # Ranks within the EXPAND_DEEPER pool only; continue_signal filtering happens in advance_layer_node.
    priority = _PRIORITY_WEIGHT.get(node.get("branch_priority", "low"), 0.1)
    source_count = len(node.get("sources", []))
    source_score = min(source_count / 3.0, 1.0) * 0.2
    return priority + source_score


def advance_layer_node(state: MainState) -> dict:
    current = state["current_layer"]
    layer_nodes = [n for n in state["nodes"] if n.get("layer") == f"L{current}"]
    expandable = [n for n in layer_nodes if n.get("continue_signal") == "EXPAND_DEEPER"]
    scored = sorted(expandable, key=bfs_score, reverse=True)
    candidates = scored[: settings.bfs_k]
    return {
        "current_layer": current + 1,
        "bfs_candidates": candidates,
    }


def route_advance_layer(state: MainState):
    # Returns list[Send] to fan-out into pipeline_subgraph, or str to exit loop.
    # Guard on bfs_candidates: an empty pool (no EXPAND_DEEPER nodes at this layer)
    # would make _make_sends return [], yielding zero destinations from the
    # conditional edge and silently stalling the graph before postprocess.
    if state["current_layer"] <= state["max_depth"] and state["bfs_candidates"]:
        return _make_sends(state)
    return "postprocess"


async def precompute_embeddings_node(state: MainState) -> dict:
    client = get_client()
    nodes = state["nodes"]
    if not nodes:
        return {"node_embeddings": {}, "stage": "complete"}

    summaries = [n.get("summary", "") for n in nodes]
    resp = await client.embeddings.create(
        model=settings.embedding_model, input=summaries
    )
    embeddings = {nodes[i]["id"]: resp.data[i].embedding for i in range(len(nodes))}
    return {"node_embeddings": embeddings, "stage": "complete"}


def build_complete_node(state: MainState) -> dict:
    query_data = interrupt({"status": "ready"})
    return {"query": query_data.get("query"), "stage": "querying"}


def _cosine_sim(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _rrf_fuse(ranking_a: list[str], ranking_b: list[str], k: int = 60) -> list[str]:
    scores: dict[str, float] = {}
    for rank, node_id in enumerate(ranking_a):
        scores[node_id] = scores.get(node_id, 0.0) + 1.0 / (k + rank + 1)
    for rank, node_id in enumerate(ranking_b):
        scores[node_id] = scores.get(node_id, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.keys(), key=lambda x: scores[x], reverse=True)


def _format_query_context(concept: str, context: list[dict]) -> str:
    lines = [f"Graph topic: {concept}", "Context nodes:"]
    if not context:
        lines.append("- none")
        return "\n".join(lines)

    for node in context:
        parts = [
            f"- id: {node['id']}",
            f"  label: {node.get('label', node['id'])}",
            f"  layer: {node.get('layer', '')}",
            f"  summary: {node.get('summary', '')}",
        ]
        parent_id = node.get("parent_id")
        if parent_id:
            parts.append(f"  parent_id: {parent_id}")
        lines.extend(parts)
    return "\n".join(lines)


def _supporting_nodes(context: list[dict], limit: int = 3) -> list[dict]:
    return [
        {
            "id": node["id"],
            "label": node.get("label", node["id"]),
            "summary": node.get("summary", ""),
        }
        for node in context[:limit]
    ]


def _initial_answer_context(nodes: list[dict], limit: int = 8) -> list[dict]:
    return [
        node
        for node in nodes
        if node.get("id") and node.get("label") and node.get("summary")
    ][:limit]


def _query_result_with_context(
    query_result: dict | None,
    context: list[dict],
    *,
    synthesis: str | None = None,
    new_node_ids: list[str] | None = None,
) -> dict:
    result = dict(query_result or {})
    if synthesis is not None:
        result["synthesis"] = synthesis
    result["supporting_nodes"] = _supporting_nodes(context)
    result["new_node_ids"] = list(
        new_node_ids if new_node_ids is not None else result.get("new_node_ids", [])
    )
    return result


def _find_node(nodes: list[dict], node_id: object) -> dict | None:
    if not isinstance(node_id, str):
        return None
    return next((node for node in nodes if node.get("id") == node_id), None)


def _first_context_node(nodes: list[dict], context: list[dict]) -> dict | None:
    for context_node in context:
        node = _find_node(nodes, context_node.get("id"))
        if node is not None:
            return node
    return None


def _append_sentence(text: object, sentence: str) -> str:
    current = str(text or "").strip()
    if not current:
        return sentence
    if current.endswith("."):
        return f"{current} {sentence}"
    return f"{current}. {sentence}"


async def synthesize_initial_answer_node(state: MainState) -> dict:
    if state.get("initial_answer"):
        return {}

    question = str(state.get("initial_question") or state.get("concept") or "").strip()
    context = _initial_answer_context(state.get("nodes", []))
    if not question:
        return {}
    if not context:
        return {
            "initial_answer": {
                "question": question,
                "synthesis": "I do not have enough graph context yet to answer.",
                "supporting_nodes": [],
            }
        }

    client = get_client()
    context_text = "\n\n".join(
        f"{node.get('label', node['id'])}: {node.get('summary', '')}"
        for node in context
    )
    resp = await client.chat.completions.create(
        model=settings.cheap_model,
        messages=[
            {"role": "system", "content": load_prompt("query", "v1_answer")},
            {
                "role": "user",
                "content": f"Context:\n{context_text}\n\nQuestion: {question}",
            },
        ],
    )
    synthesis = (resp.choices[0].message.content or "").strip()

    return {
        "initial_answer": {
            "question": question,
            "synthesis": synthesis,
            "supporting_nodes": _supporting_nodes(context, limit=5),
        }
    }


async def classify_query_node(state: MainState) -> dict:
    from rank_bm25 import BM25Okapi

    client = get_client()
    nodes = state["nodes"]
    query = state["query"] or ""

    corpus = [n.get("summary", "").split() for n in nodes]
    bm25 = BM25Okapi(corpus)
    bm25_scores = bm25.get_scores(query.split())
    bm25_ranking = [
        nodes[i]["id"]
        for i in sorted(range(len(nodes)), key=lambda x: bm25_scores[x], reverse=True)
    ]

    query_emb_resp = await client.embeddings.create(
        model=settings.embedding_model, input=query
    )
    query_emb = query_emb_resp.data[0].embedding
    cosine_ranking = sorted(
        state["node_embeddings"].keys(),
        key=lambda nid: _cosine_sim(query_emb, state["node_embeddings"][nid]),
        reverse=True,
    )

    top_ids = _rrf_fuse(bm25_ranking, cosine_ranking)[: settings.query_top_k]
    top_ids_set = set(top_ids)
    top_nodes = [n for n in nodes if n["id"] in top_ids_set]

    neighbors: list[dict] = []
    for edge in state["edges"]:
        src, tgt = edge.get("source"), edge.get("target")
        # One-hop traversal: the edge must touch a top node; add the far endpoint.
        if src in top_ids_set and tgt and tgt not in top_ids_set:
            nid = tgt
        elif tgt in top_ids_set and src and src not in top_ids_set:
            nid = src
        else:
            continue
        neighbor = next((n for n in nodes if n["id"] == nid), None)
        if neighbor and neighbor not in neighbors:
            neighbors.append(neighbor)
    context = top_nodes + neighbors[:5]

    context_text = _format_query_context(state["concept"], context)
    resp = await client.beta.chat.completions.parse(
        model=settings.cheap_model,
        messages=[
            {"role": "system", "content": load_prompt("query", "v1_classify")},
            {
                "role": "user",
                "content": f"Graph context:\n{context_text}\n\nQuestion: {query}",
            },
        ],
        response_format=QueryAgentOutput,
    )
    result: QueryAgentOutput = resp.choices[0].message.parsed

    return {
        "query_context": context,
        "query_result": {
            "action": result.action.value,
            "target_node_id": result.target_node_id,
            "rationale": result.rationale,
        },
        "stage": "querying",
    }


def route_query(state: MainState) -> str:
    action = (state.get("query_result") or {}).get("action", "answered")
    if action == "expand":
        return "expand_query"
    return "answer_query"


async def answer_query_node(state: MainState) -> dict:
    client = get_client()
    context = state.get("query_context") or []
    context_text = "\n\n".join(
        f"{n['label']}: {n.get('summary', '')}" for n in context[:3]
    )
    query_result = state.get("query_result") or {}
    action = query_result.get("action", "answered")

    if action == "clarify":
        synthesis = query_result.get("rationale", "")
    else:
        resp = await client.chat.completions.create(
            model=settings.cheap_model,
            messages=[
                {"role": "system", "content": load_prompt("query", "v1_answer")},
                {
                    "role": "user",
                    "content": f"Context:\n{context_text}\n\nQuestion: {state.get('query')}",
                },
            ],
        )
        synthesis = resp.choices[0].message.content or ""

    return {
        "query_result": _query_result_with_context(
            query_result,
            context,
            synthesis=synthesis,
            new_node_ids=[],
        )
    }


async def expand_query_node(state: MainState) -> dict:
    query_result = dict(state.get("query_result") or {})
    context = state.get("query_context") or []
    target_id = query_result.get("target_node_id")
    target_node = _find_node(state["nodes"], target_id)
    fallback_used = False

    if target_node is None:
        target_node = _first_context_node(state["nodes"], context)
        fallback_used = target_node is not None

    if target_node is None:
        rationale = _append_sentence(
            query_result.get("rationale", ""),
            "I could not expand the graph because no valid target node was available.",
        )
        query_result = {
            **query_result,
            "action": "clarify",
            "rationale": rationale,
        }
        return {
            "query_result": _query_result_with_context(
                query_result,
                context,
                synthesis=rationale,
                new_node_ids=[],
            )
        }

    if fallback_used:
        query_result["target_node_id"] = target_node["id"]
        query_result["rationale"] = _append_sentence(
            query_result.get("rationale", ""),
            (
                f"Using {target_node.get('label', target_node['id'])} as the expansion parent "
                "because the classifier did not provide a valid target node."
            ),
        )

    target_layer_num = int(target_node.get("layer", "L2")[1:])
    next_layer = f"L{target_layer_num + 1}"

    pipeline_input: PipelineState = {
        "concept": state["concept"],
        "parent_id": target_node["id"],
        "parent_label": target_node["label"],
        "parent_summary": target_node.get("summary", ""),
        "parent_edge_type": "explains",
        "layer": next_layer,
        "findings": [],
        "expansion": None,
        "result_nodes": [],
        "result_edges": [],
        "result_sources": [],
    }
    result = await pipeline_graph.ainvoke(pipeline_input)

    new_node_ids = [n["id"] for n in result.get("result_nodes", [])]
    return {
        "nodes": result.get("result_nodes", []),
        "edges": result.get("result_edges", []),
        "sources": result.get("result_sources", []),
        "query_result": _query_result_with_context(
            query_result, context, new_node_ids=new_node_ids
        ),
    }


async def reembed_node(state: MainState) -> dict:
    client = get_client()
    nodes = state["nodes"]
    if not nodes:
        return {}
    summaries = [n.get("summary", "") for n in nodes]
    resp = await client.embeddings.create(
        model=settings.embedding_model, input=summaries
    )
    embeddings = {nodes[i]["id"]: resp.data[i].embedding for i in range(len(nodes))}
    return {"node_embeddings": embeddings}


@traced_node("pipeline")
async def run_pipeline_node(state: PipelineState) -> dict:
    """Invoke the pipeline subgraph for one Send payload and remap its
    PipelineState outputs (``result_*``) onto the MainState channels
    (``nodes``/``edges``/``sources``).

    The compiled ``pipeline_graph`` cannot be added as a node directly: its
    output keys (``result_nodes`` ...) do not exist on ``MainState``, so LangGraph
    would silently drop them and no L2/L3 node would ever reach the main graph.
    Returning plain lists here means ``merge_list`` appends them, so each parallel
    Send accumulates its own children.
    """
    result = await pipeline_graph.ainvoke(state)
    return {
        "nodes": result.get("result_nodes", []),
        "edges": result.get("result_edges", []),
        "sources": result.get("result_sources", []),
    }


@traced_node("reconcile", capture_input=False, capture_output=False)
async def reconcile_main_node(state: MainState) -> dict:
    """Wrap ``reconcile_node``, emitting ``Replace`` so the corrected (post-merge)
    lists overwrite the accumulated channels instead of appending to them."""
    update = await reconcile_node(state)
    wrapped: dict = {}
    for key in ("nodes", "edges", "sources"):
        if key in update:
            wrapped[key] = Replace(update[key])
    return wrapped


@traced_node("postprocess", capture_input=False, capture_output=False)
def postprocess_main_node(state: MainState) -> dict:
    """Wrap ``postprocess_node``, emitting ``Replace`` for the final canonical
    (deduped / citation-collapsed) lists."""
    update = postprocess_node(state)
    return {
        "nodes": Replace(update.get("nodes", [])),
        "edges": Replace(update.get("edges", [])),
        "sources": Replace(update.get("sources", [])),
    }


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


def build_graph():
    builder = StateGraph(MainState)

    builder.add_node("initialize", initialize_node)
    builder.add_node("pipeline_subgraph", run_pipeline_node)
    builder.add_node("reconcile", reconcile_main_node)
    builder.add_node("advance_layer", advance_layer_node)
    builder.add_node("postprocess", postprocess_main_node)
    builder.add_node("precompute_embeddings", precompute_embeddings_node)
    builder.add_node("semantic_links", semantic_link_node)
    builder.add_node("synthesize_initial_answer", synthesize_initial_answer_node)
    builder.add_node("build_complete", build_complete_node)
    builder.add_node("classify_query", classify_query_node)
    builder.add_node("answer_query", answer_query_node)
    builder.add_node("expand_query", expand_query_node)
    builder.add_node("reembed", reembed_node)

    builder.add_edge(START, "initialize")
    # _make_sends returns list[Send]; LangGraph dispatches all in parallel, joins at reconcile.
    builder.add_conditional_edges("initialize", _make_sends, ["pipeline_subgraph"])
    builder.add_edge("pipeline_subgraph", "reconcile")
    builder.add_edge("reconcile", "advance_layer")
    # route_advance_layer returns list[Send] (loop) or "postprocess" (exit)
    builder.add_conditional_edges(
        "advance_layer", route_advance_layer, ["pipeline_subgraph", "postprocess"]
    )
    builder.add_edge("postprocess", "precompute_embeddings")
    builder.add_edge("precompute_embeddings", "semantic_links")
    builder.add_edge("semantic_links", "synthesize_initial_answer")
    builder.add_edge("synthesize_initial_answer", "build_complete")
    builder.add_edge("build_complete", "classify_query")
    builder.add_conditional_edges(
        "classify_query",
        route_query,
        {
            "answer_query": "answer_query",
            "expand_query": "expand_query",
        },
    )
    builder.add_edge("answer_query", "build_complete")
    builder.add_edge("expand_query", "reembed")
    builder.add_edge("reembed", "semantic_links")

    checkpointer = _make_checkpointer()
    # build_complete's dynamic interrupt() is the single park point between queries:
    # it both suspends the graph and receives the question via Command(resume={"query": ...}).
    # A static interrupt_before=["classify_query"] would re-park the graph a second time
    # after resume but before classify_query runs, so a single POST /query would return an
    # empty query_result. See tests/test_build_query_flow.py.
    return builder.compile(checkpointer=checkpointer)


compiled_graph = build_graph()
