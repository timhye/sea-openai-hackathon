from __future__ import annotations

import pytest

from app.config import load_settings
from app.runtime import InMemoryRuntime, RunNotFoundError


def test_create_run_builds_complete_graph() -> None:
    runtime = InMemoryRuntime(load_settings())

    record = runtime.create_run("FlashAttention", "know_name")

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


def test_answer_query_returns_supporting_nodes() -> None:
    runtime = InMemoryRuntime(load_settings())
    record = runtime.create_run("FlashAttention", "know_name")

    result = runtime.answer_query(record.run_id, "How does the mechanism work?")

    assert result["action"] == "answered"
    assert result["supporting_nodes"]
    assert "mechanism" in result["synthesis"].lower()


def test_answer_query_can_expand_graph() -> None:
    runtime = InMemoryRuntime(load_settings())
    record = runtime.create_run("FlashAttention", "know_name")
    before = len(runtime.get_graph(record.run_id)["nodes"])

    result = runtime.answer_query(record.run_id, "Go deeper on the mechanism")

    after = len(runtime.get_graph(record.run_id)["nodes"])
    assert result["action"] == "expand"
    assert result["new_node_ids"]
    assert after == before + 1


def test_unknown_run_raises() -> None:
    runtime = InMemoryRuntime(load_settings())

    with pytest.raises(RunNotFoundError):
        runtime.get_status("missing")
