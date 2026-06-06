import asyncio
from unittest.mock import AsyncMock, MagicMock

from langgraph.graph import StateGraph, START, END

from app.graph import (
    initialize_node,
    advance_layer_node,
    route_advance_layer,
    bfs_score,
    build_graph,
)
from app.schemas import QueryAction, QueryAgentOutput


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


def _mock_parse_response(parsed_obj):
    choice = MagicMock()
    choice.message.parsed = parsed_obj
    resp = MagicMock()
    resp.choices = [choice]
    return resp


def _mock_chat_response(content: str):
    choice = MagicMock()
    choice.message.content = content
    resp = MagicMock()
    resp.choices = [choice]
    return resp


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
        "postprocess", "precompute_embeddings", "semantic_links",
        "build_complete", "classify_query",
    ):
        assert expected in node_names, f"missing node {expected!r} in compiled graph"


def test_classify_query_loads_prompt_file(monkeypatch):
    import app.graph as graph

    prompts: list[tuple[str, str]] = []

    def fake_load_prompt(agent: str, version: str) -> str:
        prompts.append((agent, version))
        return "CLASSIFY PROMPT FROM FILE"

    mock_client = AsyncMock()
    mock_client.embeddings.create = AsyncMock(
        return_value=MagicMock(data=[MagicMock(embedding=[1.0, 0.0])])
    )
    parsed = QueryAgentOutput(
        action=QueryAction.answered,
        target_node_id=None,
        rationale="Enough graph context.",
    )
    mock_client.beta.chat.completions.parse = AsyncMock(
        return_value=_mock_parse_response(parsed)
    )
    monkeypatch.setattr(graph, "load_prompt", fake_load_prompt)
    monkeypatch.setattr(graph, "get_client", lambda: mock_client)

    result = asyncio.run(graph.classify_query_node(_base_main_state(
        query="How does tiling work?",
        nodes=[{"id": "tiling", "label": "Tiling", "summary": "Uses SRAM tiling."}],
        node_embeddings={"tiling": [1.0, 0.0]},
    )))

    messages = mock_client.beta.chat.completions.parse.call_args.kwargs["messages"]
    assert prompts == [("query", "v1_classify")]
    assert messages[0]["content"] == "CLASSIFY PROMPT FROM FILE"
    assert result["query_result"]["action"] == "answered"


def test_answer_query_loads_prompt_file(monkeypatch):
    import app.graph as graph

    prompts: list[tuple[str, str]] = []

    def fake_load_prompt(agent: str, version: str) -> str:
        prompts.append((agent, version))
        return "ANSWER PROMPT FROM FILE"

    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(
        return_value=_mock_chat_response("Tiling reduces memory traffic.")
    )
    monkeypatch.setattr(graph, "load_prompt", fake_load_prompt)
    monkeypatch.setattr(graph, "get_client", lambda: mock_client)

    result = asyncio.run(graph.answer_query_node(_base_main_state(
        query="How does it work?",
        query_context=[
            {"id": "tiling", "label": "Tiling", "summary": "Uses SRAM tiling."}
        ],
        query_result={"action": "answered"},
    )))

    messages = mock_client.chat.completions.create.call_args.kwargs["messages"]
    assert prompts == [("query", "v1_answer")]
    assert messages[0]["content"] == "ANSWER PROMPT FROM FILE"
    assert result["query_result"]["synthesis"] == "Tiling reduces memory traffic."


def test_make_checkpointer_defaults_to_memory(monkeypatch):
    import app.graph as graph
    from langgraph.checkpoint.memory import MemorySaver

    monkeypatch.setattr(graph.settings, "checkpoint_backend", "memory", raising=False)

    assert isinstance(graph._make_checkpointer(), MemorySaver)


def test_sqlite_checkpointer_persists_across_reinstantiation(tmp_path, monkeypatch):
    import app.graph as graph

    checkpoint_path = tmp_path / "graph-checkpoints.sqlite"
    monkeypatch.setattr(graph.settings, "checkpoint_backend", "sqlite", raising=False)
    monkeypatch.setattr(graph.settings, "checkpoint_path", str(checkpoint_path), raising=False)

    def _build_small_graph(checkpointer):
        builder = StateGraph(dict)
        builder.add_node("write", lambda state: {"value": state.get("value", 0) + 1})
        builder.add_edge(START, "write")
        builder.add_edge("write", END)
        return builder.compile(checkpointer=checkpointer)

    config = {"configurable": {"thread_id": "persisted-run"}}
    first = _build_small_graph(graph._make_checkpointer())
    first.invoke({"value": 41}, config)

    second = _build_small_graph(graph._make_checkpointer())
    snapshot = second.get_state(config)

    assert snapshot.values["value"] == 42
