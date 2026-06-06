"""Integration-level tests for the main graph's data flow.

These do NOT hit the OpenAI API. They exercise LangGraph's actual state-merge
mechanics + the real graph wrappers to verify the structural assumptions the
build loop relies on:

1. The custom `merge_list` reducer: append by default, replace on `Replace`.
2. `run_pipeline_node` remaps the pipeline subgraph's `result_*` outputs onto the
   MainState `nodes`/`edges`/`sources` channels (otherwise L2/L3 nodes are dropped).
3. End-to-end fan-out: results from parallel Sends actually accumulate in
   `MainState.nodes`.
4. `postprocess_main_node` Replaces (dedups) rather than appending/duplicating.
"""
import pytest
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

from app.state import MainState, PipelineState, Replace, merge_list


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _full_main_state(**over):
    base = {
        "concept": "FlashAttention",
        "familiarity": "know_name",
        "max_depth": 3,
        "current_layer": 2,
        "nodes": [],
        "edges": [],
        "sources": [],
        "bfs_candidates": [],
        "node_embeddings": {},
        "stage": "building",
        "initial_question": None,
        "initial_answer": None,
        "query": None,
        "query_context": None,
        "query_result": None,
    }
    base.update(over)
    return base


def _full_pipeline_state(**over):
    base = {
        "concept": "FlashAttention",
        "parent_id": "mechanism",
        "parent_label": "Mechanism",
        "parent_summary": "",
        "parent_edge_type": "explains",
        "layer": "L2",
        "findings": [],
        "expansion": None,
        "result_nodes": [],
        "result_edges": [],
        "result_sources": [],
    }
    base.update(over)
    return base


def _build_stub_pipeline():
    """Compiled StateGraph(PipelineState) producing one child per parent, no LLM."""

    def stub_map(state: PipelineState) -> dict:
        cid = f"child_of_{state['parent_id']}"
        return {
            "result_nodes": [{
                "id": cid, "label": cid, "layer": state["layer"],
                "parent_id": state["parent_id"], "summary": "stub",
                "sources": [], "support_level": "strong",
                "branch_priority": "high", "continue_signal": "EXPAND_DEEPER",
            }],
            "result_edges": [{"source": state["parent_id"], "target": cid, "type": "explains"}],
            "result_sources": [],
        }

    b = StateGraph(PipelineState)
    b.add_node("map", stub_map)
    b.add_edge(START, "map")
    b.add_edge("map", END)
    return b.compile()


# --------------------------------------------------------------------------- #
# 1. reducer
# --------------------------------------------------------------------------- #

def test_merge_list_appends_plain_lists():
    assert merge_list([{"id": "a"}], [{"id": "b"}]) == [{"id": "a"}, {"id": "b"}]
    assert merge_list(None, [{"id": "a"}]) == [{"id": "a"}]


def test_merge_list_replaces_on_sentinel():
    existing = [{"id": "a"}, {"id": "b"}]
    assert merge_list(existing, Replace([{"id": "c"}])) == [{"id": "c"}]
    assert merge_list(existing, Replace([])) == []


# --------------------------------------------------------------------------- #
# 2. run_pipeline_node remap
# --------------------------------------------------------------------------- #

@pytest.mark.asyncio
async def test_run_pipeline_node_remaps_result_keys(monkeypatch):
    import app.graph as graph
    monkeypatch.setattr(graph, "pipeline_graph", _build_stub_pipeline())

    out = await graph.run_pipeline_node(_full_pipeline_state(parent_id="mechanism"))

    # remapped onto MainState channels, not left under result_*
    assert "nodes" in out and "result_nodes" not in out
    assert out["nodes"][0]["layer"] == "L2"
    assert out["edges"][0]["source"] == "mechanism"


# --------------------------------------------------------------------------- #
# 3. end-to-end fan-out propagation (real initialize + Send + run_pipeline_node)
# --------------------------------------------------------------------------- #

@pytest.mark.asyncio
async def test_fanout_results_accumulate_in_mainstate(monkeypatch):
    import app.graph as graph
    monkeypatch.setattr(graph, "pipeline_graph", _build_stub_pipeline())

    builder = StateGraph(MainState)
    builder.add_node("initialize", graph.initialize_node)
    builder.add_node("pipeline_subgraph", graph.run_pipeline_node)
    builder.add_edge(START, "initialize")
    builder.add_conditional_edges("initialize", graph._make_sends, ["pipeline_subgraph"])
    builder.add_edge("pipeline_subgraph", END)
    compiled = builder.compile()

    out = await compiled.ainvoke(_full_main_state())

    l2 = [n for n in out["nodes"] if n.get("layer") == "L2"]
    # 5 L1 anchors each fan out one stub child → 5 distinct L2 nodes propagated
    assert len(l2) == 5, f"expected 5 L2 nodes, got {[n['id'] for n in l2]}"
    assert len({n["id"] for n in l2}) == 5  # all unique, none dropped/duplicated
    # L0 + 5 L1 still present
    assert any(n["layer"] == "L0" for n in out["nodes"])
    assert len([n for n in out["nodes"] if n["layer"] == "L1"]) == 5


# --------------------------------------------------------------------------- #
# 3b. empty fan-out routing: no EXPAND_DEEPER nodes must exit to postprocess
# --------------------------------------------------------------------------- #

@pytest.mark.asyncio
async def test_route_exits_to_postprocess_on_empty_fanout(monkeypatch):
    """When a layer yields no EXPAND_DEEPER nodes, bfs_candidates is empty and
    route_advance_layer must route to postprocess rather than emit an empty Send
    fan-out (which produces zero destinations and silently stalls the graph)."""
    import app.graph as graph
    monkeypatch.setattr(graph, "pipeline_graph", _build_stub_pipeline())

    def stub_postprocess(state: MainState) -> dict:
        return {"stage": "postprocessed"}

    builder = StateGraph(MainState)
    builder.add_node("initialize", graph.initialize_node)
    builder.add_node("advance_layer", graph.advance_layer_node)
    builder.add_node("pipeline_subgraph", graph.run_pipeline_node)
    builder.add_node("postprocess", stub_postprocess)
    builder.add_edge(START, "initialize")
    builder.add_edge("initialize", "advance_layer")
    builder.add_conditional_edges(
        "advance_layer", graph.route_advance_layer, ["pipeline_subgraph", "postprocess"]
    )
    builder.add_edge("pipeline_subgraph", END)
    builder.add_edge("postprocess", END)
    compiled = builder.compile()

    # current_layer=2 but no L2 nodes exist yet → advance produces empty candidates
    out = await compiled.ainvoke(_full_main_state())

    # graph reached postprocess (didn't stall) and preserved L0 + 5 L1 anchors
    assert out["stage"] == "postprocessed", "empty fan-out did not route to postprocess"
    assert any(n["layer"] == "L0" for n in out["nodes"])
    assert len([n for n in out["nodes"] if n["layer"] == "L1"]) == 5


# --------------------------------------------------------------------------- #
# 4. postprocess Replaces (dedups) instead of appending/duplicating
# --------------------------------------------------------------------------- #

@pytest.mark.asyncio
async def test_postprocess_replaces_and_dedups():
    import app.graph as graph

    def seed(state: MainState) -> dict:
        # two nodes share a label → postprocess should collapse to one
        return {
            "nodes": [
                {"id": "l0", "label": "FlashAttention", "layer": "L0", "sources": []},
                {"id": "a", "label": "Tiling", "layer": "L2", "sources": []},
                {"id": "b", "label": "Tiling", "layer": "L2", "sources": []},
            ],
            "edges": [],
            "sources": [],
        }

    builder = StateGraph(MainState)
    builder.add_node("seed", seed)
    builder.add_node("postprocess", graph.postprocess_main_node)
    builder.add_edge(START, "seed")
    builder.add_edge("seed", "postprocess")
    builder.add_edge("postprocess", END)
    compiled = builder.compile()

    out = await compiled.ainvoke(_full_main_state())

    ids = [n["id"] for n in out["nodes"]]
    labels = [n["label"] for n in out["nodes"]]
    # No append-duplication (would be 6 with operator.add), and label-dedup applied
    assert labels.count("Tiling") == 1, f"dedup failed / duplicated: {ids}"
    assert len(out["nodes"]) == 2, f"expected 2 nodes after dedup+replace, got {ids}"
