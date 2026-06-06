from app.graph import (
    initialize_node,
    advance_layer_node,
    route_advance_layer,
    bfs_score,
    build_graph,
)


def _base_main_state(**overrides):
    state = {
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
        "query": None,
        "query_context": None,
        "query_result": None,
    }
    state.update(overrides)
    return state


def test_initialize_creates_l0_and_l1():
    result = initialize_node({"concept": "FlashAttention", "familiarity": "know_name", "max_depth": 3})
    assert any(n["layer"] == "L0" for n in result["nodes"])
    l1_nodes = [n for n in result["nodes"] if n["layer"] == "L1"]
    assert len(l1_nodes) == 5
    assert result["current_layer"] == 2
    assert result["stage"] == "building"


def test_initialize_l1_labels():
    result = initialize_node({"concept": "FlashAttention", "familiarity": "know_name", "max_depth": 3})
    l1_labels = {n["label"] for n in result["nodes"] if n["layer"] == "L1"}
    assert "Prerequisites" in l1_labels
    assert "Mechanism" in l1_labels
    assert "Failure Modes" in l1_labels
    assert "History & Motivation" in l1_labels
    assert "Applications" in l1_labels


def test_initialize_sets_bfs_candidates_to_anchors():
    result = initialize_node({"concept": "FlashAttention", "familiarity": "know_name", "max_depth": 3})
    assert len(result["bfs_candidates"]) == 5


def test_bfs_score_high_beats_low():
    node_high = {"branch_priority": "high", "sources": []}
    node_low = {"branch_priority": "low", "sources": []}
    assert bfs_score(node_high) > bfs_score(node_low)


def test_advance_layer_excludes_leaf_nodes():
    nodes = [
        {"id": "a", "layer": "L2", "branch_priority": "high", "continue_signal": "EXPAND_DEEPER", "sources": []},
        {"id": "b", "layer": "L2", "branch_priority": "high", "continue_signal": "LEAF", "sources": []},
        {"id": "c", "layer": "L2", "branch_priority": "high", "continue_signal": "INSUFFICIENT_SOURCES", "sources": []},
    ]
    state = _base_main_state(current_layer=2, nodes=nodes)
    result = advance_layer_node(state)
    candidate_ids = {n["id"] for n in result["bfs_candidates"]}
    assert "a" in candidate_ids
    assert "b" not in candidate_ids
    assert "c" not in candidate_ids


def test_advance_layer_increments_current_layer():
    nodes = [
        {"id": "a", "layer": "L2", "branch_priority": "high", "continue_signal": "EXPAND_DEEPER", "sources": []},
        {"id": "b", "layer": "L2", "branch_priority": "low", "continue_signal": "LEAF", "sources": []},
    ]
    state = _base_main_state(current_layer=2, nodes=nodes)
    result = advance_layer_node(state)
    assert result["current_layer"] == 3


def test_advance_layer_selects_top_k():
    nodes = [{"id": f"n{i}", "layer": "L2", "branch_priority": "medium", "continue_signal": "EXPAND_DEEPER", "sources": []} for i in range(10)]
    state = _base_main_state(current_layer=2, nodes=nodes, max_depth=3)
    result = advance_layer_node(state)
    assert len(result["bfs_candidates"]) <= 8


def test_route_advance_layer_loops_when_under_max():
    nodes = [{"id": "a", "layer": "L2", "branch_priority": "high", "continue_signal": "EXPAND_DEEPER", "sources": []}]
    state = _base_main_state(current_layer=3, max_depth=3, nodes=nodes, bfs_candidates=nodes)
    result = route_advance_layer(state)
    # Returns list[Send] when looping
    assert isinstance(result, list)
    assert len(result) > 0


def test_route_advance_layer_exits_when_over_max():
    state = _base_main_state(current_layer=4, max_depth=3)
    assert route_advance_layer(state) == "postprocess"


def test_route_advance_layer_exits_when_no_candidates():
    # Empty bfs_candidates under max depth must still exit to postprocess, not
    # emit an empty Send fan-out (zero destinations) that stalls the graph.
    state = _base_main_state(current_layer=3, max_depth=3, bfs_candidates=[])
    assert route_advance_layer(state) == "postprocess"


def test_build_graph_compiles():
    graph = build_graph()
    assert graph is not None
    node_names = set(graph.get_graph().nodes)
    for expected in (
        "initialize", "pipeline_subgraph", "reconcile", "advance_layer",
        "postprocess", "build_complete", "classify_query",
    ):
        assert expected in node_names, f"missing node {expected!r} in compiled graph"
