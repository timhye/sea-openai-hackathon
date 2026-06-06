from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from langgraph.graph import StateGraph, START, END

import pytest

from app.graph import (
    initialize_node,
    advance_layer_node,
    route_advance_layer,
    bfs_score,
    build_graph,
    synthesize_initial_answer_node,
    classify_query_node,
    route_query,
    route_after_semantic_links,
    answer_query_node,
    expand_query_node,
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
        "initial_question": None,
        "initial_answer": None,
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


def _query_nodes() -> list[dict]:
    return [
        {
            "id": "flashattention",
            "label": "FlashAttention",
            "layer": "L0",
            "summary": "FlashAttention is an efficient attention algorithm.",
            "verbose_detail": "FlashAttention reduces memory traffic with tiling.",
            "source_ids": [1],
            "parent_id": None,
        },
        {
            "id": "mechanism",
            "label": "Mechanism",
            "layer": "L1",
            "summary": "Mechanism covers tiling and memory-aware attention computation.",
            "verbose_detail": "Tiling keeps attention blocks near SRAM.",
            "source_ids": [1],
            "parent_id": "flashattention",
        },
        {
            "id": "applications",
            "label": "Applications",
            "layer": "L1",
            "summary": "Applications include inference acceleration and long-context models.",
            "source_ids": [2],
            "parent_id": "flashattention",
        },
    ]


def _query_state(**overrides: object) -> dict:
    state = _base_main_state(
        concept="FlashAttention",
        stage="querying",
        query="How does TensorRT relate to FlashAttention?",
        nodes=_query_nodes(),
        edges=[
            {
                "source": "mechanism",
                "target": "flashattention",
                "type": "part_of",
                "reason": "Mechanism is part of FlashAttention.",
                "source_ids": [1],
            },
            {
                "source": "applications",
                "target": "flashattention",
                "type": "part_of",
                "reason": "Applications is part of FlashAttention.",
                "source_ids": [2],
            },
        ],
        sources=[
            {
                "local_id": 1,
                "title": "FlashAttention paper",
                "url": "https://arxiv.org/abs/2205.14135",
                "publisher": "arXiv",
            },
            {
                "local_id": 2,
                "title": "Application note",
                "url": "https://example.com/app",
                "publisher": "Example",
            },
        ],
        node_embeddings={
            "flashattention": [0.5, 0.5],
            "mechanism": [1.0, 0.0],
            "applications": [0.0, 1.0],
        },
    )
    state.update(overrides)
    return state


class _FakeQueryClient:
    def __init__(
        self,
        parsed: QueryAgentOutput | None = None,
        *,
        chat_content: str = "It uses SRAM tiling.",
    ) -> None:
        self.parsed = parsed or QueryAgentOutput(
            action=QueryAction.answered,
            target_node_id=None,
            rationale="The context contains the answer.",
        )
        self.chat_content = chat_content
        self.parse_messages = None
        self.chat_messages = None
        self.embeddings = SimpleNamespace(create=self._embeddings_create)
        self.beta = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(parse=self._parse)),
        )
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._chat_create)
        )

    async def _embeddings_create(self, **kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(data=[SimpleNamespace(embedding=[1.0, 0.0])])

    async def _parse(self, **kwargs: object) -> SimpleNamespace:
        self.parse_messages = kwargs["messages"]
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(parsed=self.parsed))]
        )

    async def _chat_create(self, **kwargs: object) -> SimpleNamespace:
        self.chat_messages = kwargs["messages"]
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content=self.chat_content))
            ],
        )


class _FakePipeline:
    def __init__(self) -> None:
        self.input_state = None

    async def ainvoke(self, state: dict) -> dict:
        self.input_state = state
        return {
            "result_nodes": [
                {
                    "id": "tensorrt",
                    "label": "TensorRT",
                    "layer": state["layer"],
                    "summary": "TensorRT optimizes neural network inference.",
                    "parent_id": state["parent_id"],
                }
            ],
            "result_edges": [
                {
                    "source": "tensorrt",
                    "target": state["parent_id"],
                    "type": "part_of",
                    "label": "part_of",
                    "reason": "TensorRT belongs under the selected parent.",
                    "support_level": "strong",
                }
            ],
            "result_sources": [],
        }


def test_initialize_creates_l0_and_l1():
    result = initialize_node(
        {"concept": "FlashAttention", "familiarity": "know_name", "max_depth": 3}
    )
    assert any(n["layer"] == "L0" for n in result["nodes"])
    l1_nodes = [n for n in result["nodes"] if n["layer"] == "L1"]
    assert len(l1_nodes) == 5
    assert result["current_layer"] == 2
    assert result["stage"] == "building"


def test_initialize_l1_labels():
    result = initialize_node(
        {"concept": "FlashAttention", "familiarity": "know_name", "max_depth": 3}
    )
    l1_labels = {n["label"] for n in result["nodes"] if n["layer"] == "L1"}
    assert "Prerequisites" in l1_labels
    assert "Mechanism" in l1_labels
    assert "Failure Modes" in l1_labels
    assert "History & Motivation" in l1_labels
    assert "Applications" in l1_labels


def test_initialize_sets_bfs_candidates_to_anchors():
    result = initialize_node(
        {"concept": "FlashAttention", "familiarity": "know_name", "max_depth": 3}
    )
    assert len(result["bfs_candidates"]) == 5


def test_bfs_score_high_beats_low():
    node_high = {"branch_priority": "high", "sources": []}
    node_low = {"branch_priority": "low", "sources": []}
    assert bfs_score(node_high) > bfs_score(node_low)


def test_advance_layer_excludes_leaf_nodes():
    nodes = [
        {
            "id": "a",
            "layer": "L2",
            "branch_priority": "high",
            "continue_signal": "EXPAND_DEEPER",
            "sources": [],
        },
        {
            "id": "b",
            "layer": "L2",
            "branch_priority": "high",
            "continue_signal": "LEAF",
            "sources": [],
        },
        {
            "id": "c",
            "layer": "L2",
            "branch_priority": "high",
            "continue_signal": "INSUFFICIENT_SOURCES",
            "sources": [],
        },
    ]
    state = _base_main_state(current_layer=2, nodes=nodes)
    result = advance_layer_node(state)
    candidate_ids = {n["id"] for n in result["bfs_candidates"]}
    assert "a" in candidate_ids
    assert "b" not in candidate_ids
    assert "c" not in candidate_ids


def test_advance_layer_increments_current_layer():
    nodes = [
        {
            "id": "a",
            "layer": "L2",
            "branch_priority": "high",
            "continue_signal": "EXPAND_DEEPER",
            "sources": [],
        },
        {
            "id": "b",
            "layer": "L2",
            "branch_priority": "low",
            "continue_signal": "LEAF",
            "sources": [],
        },
    ]
    state = _base_main_state(current_layer=2, nodes=nodes)
    result = advance_layer_node(state)
    assert result["current_layer"] == 3


def test_advance_layer_selects_top_k():
    nodes = [
        {
            "id": f"n{i}",
            "layer": "L2",
            "branch_priority": "medium",
            "continue_signal": "EXPAND_DEEPER",
            "sources": [],
        }
        for i in range(10)
    ]
    state = _base_main_state(current_layer=2, nodes=nodes, max_depth=3)
    result = advance_layer_node(state)
    assert len(result["bfs_candidates"]) <= 8


def test_route_advance_layer_loops_when_under_max():
    nodes = [
        {
            "id": "a",
            "layer": "L2",
            "branch_priority": "high",
            "continue_signal": "EXPAND_DEEPER",
            "sources": [],
        }
    ]
    state = _base_main_state(
        current_layer=3, max_depth=3, nodes=nodes, bfs_candidates=nodes
    )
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
        "initialize",
        "pipeline_subgraph",
        "reconcile",
        "advance_layer",
        "postprocess",
        "precompute_embeddings",
        "semantic_links",
        "synthesize_initial_answer",
        "build_complete",
        "classify_query",
    ):
        assert expected in node_names, f"missing node {expected!r} in compiled graph"


@pytest.mark.asyncio
async def test_synthesize_initial_answer_uses_question_and_graph_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeQueryClient(chat_content="FlashAttention uses SRAM tiling.")
    monkeypatch.setattr("app.graph.get_client", lambda: fake)

    result = await synthesize_initial_answer_node(
        _base_main_state(
            concept="FlashAttention",
            initial_question="explain flash attention",
            nodes=_query_nodes(),
        )
    )

    answer = result["initial_answer"]
    assert answer["question"] == "explain flash attention"
    assert answer["synthesis"] == "FlashAttention uses SRAM tiling."
    assert any(node["id"] == "flashattention" for node in answer["supporting_nodes"])
    assert answer["evidence_context"]["answer_mode"] == "initial"
    assert "flashattention" in answer["evidence_context"]["used_node_ids"]
    assert answer["evidence_context"]["retrieved_nodes"][0]["verbose_detail"]
    user_prompt = fake.chat_messages[1]["content"]
    assert "Evidence context" in user_prompt
    assert '"retrieved_nodes"' in user_prompt
    assert "Question: explain flash attention" in user_prompt
    assert "FlashAttention is an efficient attention algorithm." in user_prompt


@pytest.mark.asyncio
async def test_synthesize_initial_answer_does_not_rerun_existing_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeQueryClient(chat_content="Should not be called.")
    monkeypatch.setattr("app.graph.get_client", lambda: fake)

    result = await synthesize_initial_answer_node(
        _base_main_state(initial_answer={"synthesis": "Already answered."})
    )

    assert result == {}
    assert fake.chat_messages is None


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


@pytest.mark.asyncio
async def test_query_classifier_prompt_prefers_expand_for_related_missing_concept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeQueryClient(
        QueryAgentOutput(
            action=QueryAction.expand,
            target_node_id="applications",
            rationale="TensorRT is related but missing.",
        )
    )
    monkeypatch.setattr("app.graph.get_client", lambda: fake)

    result = await classify_query_node(_query_state())

    system_prompt = fake.parse_messages[0]["content"]
    assert "Prefer expand" in system_prompt
    assert "named technical concept" in system_prompt
    assert result["query_result"]["action"] == "expand"
    assert result["query_result"]["target_node_id"] == "applications"


@pytest.mark.asyncio
async def test_query_classifier_prompt_includes_node_ids_for_parent_selection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeQueryClient()
    monkeypatch.setattr("app.graph.get_client", lambda: fake)

    await classify_query_node(_query_state())

    user_prompt = fake.parse_messages[1]["content"]
    assert "Graph topic: FlashAttention" in user_prompt
    assert '"id": "mechanism"' in user_prompt
    assert '"label": "Mechanism"' in user_prompt
    assert '"id": "applications"' in user_prompt


def test_route_query_sends_expand_to_expand_node() -> None:
    state = _base_main_state(query_result={"action": "expand"})

    assert route_query(state) == "expand_query"


def test_route_after_semantic_links_answers_expanded_queries() -> None:
    state = _base_main_state(query_result={"action": "expand", "new_node_ids": ["x"]})

    assert route_after_semantic_links(state) == "answer_query"


def test_route_after_semantic_links_synthesizes_initial_answers() -> None:
    state = _base_main_state(query_result=None)

    assert route_after_semantic_links(state) == "synthesize_initial_answer"


@pytest.mark.parametrize("action", ["answered", "clarify"])
def test_route_query_sends_answered_and_clarify_to_answer_node(action: str) -> None:
    state = _base_main_state(query_result={"action": action})

    assert route_query(state) == "answer_query"


@pytest.mark.asyncio
async def test_answer_query_node_normalizes_supporting_nodes_and_new_node_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeQueryClient(chat_content="Tiling reduces memory traffic.")
    monkeypatch.setattr("app.graph.get_client", lambda: fake)
    context = _query_nodes()[:2]

    result = await answer_query_node(
        _query_state(
            query="How does tiling work?",
            query_context=context,
            query_result={
                "action": "answered",
                "target_node_id": "mechanism",
                "rationale": "Mechanism has the answer.",
            },
        )
    )

    query_result = result["query_result"]
    assert query_result["synthesis"] == "Tiling reduces memory traffic."
    assert query_result["evidence_context"]["answer_mode"] == "follow_up"
    assert query_result["evidence_context"]["used_node_ids"]
    assert query_result["supporting_nodes"] == [
        {
            "id": "flashattention",
            "label": "FlashAttention",
            "summary": "FlashAttention is an efficient attention algorithm.",
        },
        {
            "id": "mechanism",
            "label": "Mechanism",
            "summary": "Mechanism covers tiling and memory-aware attention computation.",
        },
    ]
    assert query_result["new_node_ids"] == []


@pytest.mark.asyncio
async def test_expand_query_invalid_target_returns_controlled_result() -> None:
    result = await expand_query_node(
        _query_state(
            query_context=[],
            query_result={
                "action": "expand",
                "target_node_id": "missing",
                "rationale": "Need a missing concept.",
            },
        )
    )

    query_result = result["query_result"]
    assert query_result["action"] == "clarify"
    assert "no valid target node" in query_result["rationale"]
    assert query_result["synthesis"] == query_result["rationale"]
    assert query_result["supporting_nodes"] == []
    assert query_result["new_node_ids"] == []


@pytest.mark.asyncio
async def test_expand_query_missing_target_uses_query_context_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_pipeline = _FakePipeline()
    monkeypatch.setattr("app.graph.pipeline_graph", fake_pipeline)
    context = [_query_nodes()[1]]

    result = await expand_query_node(
        _query_state(
            query_context=context,
            query_result={
                "action": "expand",
                "target_node_id": None,
                "rationale": "TensorRT is missing.",
            },
        )
    )

    query_result = result["query_result"]
    assert fake_pipeline.input_state["parent_id"] == "mechanism"
    assert query_result["target_node_id"] == "mechanism"
    assert "Using Mechanism as the expansion parent" in query_result["rationale"]
    assert query_result["supporting_nodes"][0]["id"] == "mechanism"
    assert query_result["new_node_ids"] == ["tensorrt"]
    assert result["nodes"][0]["id"] == "tensorrt"
