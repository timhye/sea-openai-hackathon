"""End-to-end flow test of the REAL compiled graph with only the LLM boundary
faked (no OpenAI API calls).

This exercises the contract the FastAPI layer in app/main.py depends on:
  1. POST /run  -> ainvoke(initial_state) builds the graph and PARKS at the
     build_complete interrupt, leaving stage == "complete".
  2. POST /query -> ainvoke(Command(resume={"query": ...})) must run the query
     agent (classify -> answer) and populate query_result BEFORE the endpoint
     reads state.values["query_result"].

The plain unit tests in test_main.py mock compiled_graph wholesale, so they
cannot catch a broken interrupt/resume contract. This test can.
"""
from types import SimpleNamespace

import pytest

from app.schemas import (
    ExpansionOutput, ExpansionNode, ExpansionEdge,
    ContinueSignal, BranchPriority, SupportLevel, EdgeType,
    LinkerOutput, QueryAgentOutput, QueryAction,
    SemanticLinkOutput,
)


# --------------------------------------------------------------------------- #
# fake OpenAI client — returns canned, schema-valid responses for every call
# the build + query path makes.
# --------------------------------------------------------------------------- #

async def _responses_create(**kwargs):
    # research_node: Responses API -> .output[*].content[*].text (JSON findings)
    text = (
        '{"findings": [{"label": "Tiling", "summary": "SRAM tiling reduces HBM reads.", '
        '"sources": [{"local_id": 1, "title": "FlashAttention", "url": "https://arxiv.org/abs/2205.14135", "publisher": "arXiv"}]}]}'
    )
    block = SimpleNamespace(text=text)
    msg = SimpleNamespace(type="message", content=[block])
    return SimpleNamespace(output=[msg])


async def _parse(**kwargs):
    rf = kwargs["response_format"]
    if rf is ExpansionOutput:
        parsed = ExpansionOutput(
            child_nodes=[ExpansionNode(
                id="tiling", label="Tiling", summary="SRAM tiling.",
                sources=[], support_level=SupportLevel.strong, layer="L2",
            )],
            edges=[ExpansionEdge(
                source="mechanism", target="tiling", type=EdgeType.explains,
                reason="core mechanism", support_level=SupportLevel.strong,
            )],
            # LEAF keeps the build shallow: no EXPAND_DEEPER -> no L3 round.
            continue_signal=ContinueSignal.LEAF,
            branch_priority=BranchPriority.low,
            rationale="atomic",
        )
    elif rf is LinkerOutput:
        parsed = LinkerOutput(merges=[], additional_parents=[])
    elif rf is QueryAgentOutput:
        parsed = QueryAgentOutput(action=QueryAction.answered, target_node_id=None, rationale="found in Mechanism")
    elif rf is SemanticLinkOutput:
        parsed = SemanticLinkOutput(links=[])
    else:
        raise AssertionError(f"unexpected response_format: {rf}")
    msg = SimpleNamespace(parsed=parsed)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


async def _chat_create(**kwargs):
    # reconcile_node expects JSON; answer synthesis uses prose.
    system_prompt = kwargs.get("messages", [{}])[0].get("content", "")
    if "synthesis agent" in system_prompt:
        content = "FlashAttention reduces attention memory traffic using graph-grounded tiling."
    else:
        content = '{"merges": [], "cross_links": []}'
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


async def _embeddings_create(**kwargs):
    inp = kwargs.get("input")
    n = len(inp) if isinstance(inp, list) else 1
    data = [SimpleNamespace(embedding=[0.1, 0.2, 0.3]) for _ in range(n)]
    return SimpleNamespace(data=data)


def _make_fake_client():
    return SimpleNamespace(
        responses=SimpleNamespace(create=_responses_create),
        beta=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=_parse))),
        chat=SimpleNamespace(completions=SimpleNamespace(create=_chat_create)),
        embeddings=SimpleNamespace(create=_embeddings_create),
    )


def _initial_state(concept="FlashAttention", max_depth=3):
    return {
        "concept": concept,
        "familiarity": "know_name",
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


@pytest.fixture
def patched(monkeypatch):
    fake = _make_fake_client()
    for mod in ("research", "expansion", "linker"):
        monkeypatch.setattr(f"app.agents.{mod}.get_client", lambda: fake)
    monkeypatch.setattr("app.reconciliation.get_client", lambda: fake)
    monkeypatch.setattr("app.semantic_links.get_client", lambda: fake)
    monkeypatch.setattr("app.graph.get_client", lambda: fake)
    return fake


@pytest.mark.asyncio
async def test_build_parks_at_interrupt(patched):
    from app.graph import compiled_graph

    config = {"configurable": {"thread_id": "flow-build"}}
    await compiled_graph.ainvoke(_initial_state(), config)

    state = await compiled_graph.aget_state(config)
    v = state.values
    # build finished and parked: stage set by precompute_embeddings
    assert v["stage"] == "complete"
    assert v["initial_answer"]["synthesis"].startswith("FlashAttention reduces")
    assert v["initial_answer"]["evidence_context"]["answer_mode"] == "initial"
    assert v["initial_answer"]["evidence_context"]["used_node_ids"]
    # real L2 nodes were produced by the fanned-out pipeline
    assert any(n.get("layer") == "L2" for n in v["nodes"]), "no L2 nodes built"
    # no query has been asked yet
    assert v.get("query_result") is None
    # graph is genuinely parked (a pending task remains)
    assert state.next, "graph did not park — expected a pending node"


@pytest.mark.asyncio
async def test_build_initial_answer_preserves_question_and_support(patched):
    from app.graph import compiled_graph

    config = {"configurable": {"thread_id": "flow-initial-answer"}}
    await compiled_graph.ainvoke(
        {
            **_initial_state(concept="FlashAttention"),
            "initial_question": "explain flash attention",
        },
        config,
    )

    state = await compiled_graph.aget_state(config)
    initial_answer = state.values.get("initial_answer")

    assert initial_answer["question"] == "explain flash attention"
    assert initial_answer["synthesis"] == (
        "FlashAttention reduces attention memory traffic using graph-grounded tiling."
    )
    assert initial_answer["supporting_nodes"]
    assert initial_answer["supporting_nodes"][0]["id"] == "flashattention"
    assert initial_answer["evidence_context"]["query"] == "explain flash attention"
    assert initial_answer["evidence_context"]["retrieved_nodes"]
    assert initial_answer["evidence_context"]["citations"]


@pytest.mark.asyncio
async def test_query_resume_populates_result(patched):
    from langgraph.types import Command
    from app.graph import compiled_graph

    config = {"configurable": {"thread_id": "flow-query"}}
    await compiled_graph.ainvoke(_initial_state(), config)

    # Resume exactly as POST /query does.
    await compiled_graph.ainvoke(Command(resume={"query": "How does tiling work?"}), config)

    state = await compiled_graph.aget_state(config)
    qr = state.values.get("query_result")
    # This is what the /query endpoint returns to the caller.
    assert qr is not None, "query_result is None after resume — /query would return {}"
    assert qr.get("action") == "answered"
    assert "synthesis" in qr, "classify/answer did not run in a single resume — /query returns no answer"
    assert qr["evidence_context"]["answer_mode"] == "follow_up"
    assert qr["evidence_context"]["retrieved_nodes"]
    assert qr["evidence_context"]["used_node_ids"]
