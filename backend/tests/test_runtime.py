from __future__ import annotations

import pytest

from app.config import load_settings
from app.pipeline_graph import map_results_node
from app.runtime import InMemoryRuntime, RunNotFoundError


def test_create_run_builds_complete_graph() -> None:
    runtime = InMemoryRuntime(load_settings())

    record = runtime.create_run("FlashAttention", "know_name", build=False)

    status = runtime.get_status(record.run_id)
    graph = runtime.get_graph(record.run_id)
    assert status["stage"] == "building"
    assert len(graph["nodes"]) == 6

    runtime.build_run(record.run_id)
    status = runtime.get_status(record.run_id)
    graph = runtime.get_graph(record.run_id)
    assert status["stage"] == "complete"
    assert status["node_count"] == len(graph["nodes"])
    assert len(graph["nodes"]) > 6
    assert len(graph["edges"]) >= len(graph["nodes"]) - 1


def test_create_run_caps_depth_at_settings() -> None:
    runtime = InMemoryRuntime(load_settings(max_depth=2))

    record = runtime.create_run("FlashAttention", "know_name", max_depth=99)

    assert record.state["max_depth"] == 2


def test_create_run_can_use_injected_openai_agent_pipeline() -> None:
    calls = []

    async def fake_pipeline(state, *, runtime_settings):
        calls.append((state, runtime_settings.agent_mode))
        return map_results_node(
            {
                **state,
                "expansion": {
                    "child_nodes": [
                        {
                            "id": f"{state['parent_id']}_live",
                            "label": f"{state['parent_label']} Live",
                            "summary": "Live pipeline child.",
                            "sources": [],
                            "support_level": "moderate",
                            "layer": state["layer"],
                        }
                    ],
                    "edges": [],
                    "continue_signal": "LEAF",
                    "branch_priority": "low",
                    "rationale": "Fake live pipeline.",
                },
            }
        )

    runtime = InMemoryRuntime(
        load_settings(agent_mode="openai", openai_api_key="test"),
        agent_pipeline=fake_pipeline,
    )

    record = runtime.create_run("FlashAttention", "know_name")

    assert len(calls) == 5
    assert calls[0][1] == "openai"
    assert any(node["id"].endswith("_live") for node in record.state["nodes"])


def test_answer_query_returns_supporting_nodes() -> None:
    runtime = InMemoryRuntime(load_settings())
    record = runtime.create_run("FlashAttention", "know_name")

    result = runtime.answer_query(record.run_id, "How does the mechanism work?")

    assert result["action"] == "answered"
    assert result["supporting_nodes"]
    assert "mechanism" in result["synthesis"].lower()


def test_answer_query_appends_history_turn() -> None:
    runtime = InMemoryRuntime(load_settings())
    record = runtime.create_run("FlashAttention", "know_name")

    runtime.answer_query(record.run_id, "How does the mechanism work?")

    history = runtime.get_thread(record.run_id)["history"]
    assert len(history) == 1
    assert history[0]["question"] == "How does the mechanism work?"
    assert history[0]["action"] == "answered"
    assert history[0]["node_ids"]


def test_followup_query_uses_recent_history_for_retrieval() -> None:
    runtime = InMemoryRuntime(load_settings())
    record = runtime.create_run("FlashAttention", "know_name")
    runtime.answer_query(record.run_id, "How does the mechanism work?")

    result = runtime.answer_query(record.run_id, "Why is that useful?")

    assert result["action"] == "answered"
    assert result["supporting_nodes"]
    assert len(runtime.get_thread(record.run_id)["history"]) == 2


def test_answer_query_can_expand_graph() -> None:
    runtime = InMemoryRuntime(load_settings())
    record = runtime.create_run("FlashAttention", "know_name")
    before = len(runtime.get_graph(record.run_id)["nodes"])

    result = runtime.answer_query(record.run_id, "Go deeper on the mechanism")

    after = len(runtime.get_graph(record.run_id)["nodes"])
    assert result["action"] == "expand"
    assert result["new_node_ids"]
    assert after == before + 1
    assert runtime.get_thread(record.run_id)["history"][0]["node_ids"] == result["new_node_ids"]


def test_thread_unknown_run_raises() -> None:
    runtime = InMemoryRuntime(load_settings())

    with pytest.raises(RunNotFoundError):
        runtime.get_thread("missing")


def test_unknown_run_raises() -> None:
    runtime = InMemoryRuntime(load_settings())

    with pytest.raises(RunNotFoundError):
        runtime.get_status("missing")
