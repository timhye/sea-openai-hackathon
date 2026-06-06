from __future__ import annotations

import pytest

from app.graph_builder import (
    ANCHORS,
    bfs_score,
    build_initial_state,
    edge_type_for_anchor,
    select_bfs_candidates,
    slugify_label,
)


def test_slugify_label_is_stable_for_concepts() -> None:
    assert slugify_label("FlashAttention-2 / IO Aware!") == "flashattention_2_io_aware"


def test_build_initial_state_creates_target_and_anchors() -> None:
    state = build_initial_state("FlashAttention", "know_name", max_depth=3)

    assert state["current_layer"] == 2
    assert state["stage"] == "building"
    assert state["query_history"] == []
    assert [node["layer"] for node in state["nodes"]].count("L0") == 1
    assert [node["layer"] for node in state["nodes"]].count("L1") == len(ANCHORS)
    assert len(state["bfs_candidates"]) == len(ANCHORS)


def test_build_initial_state_connects_each_anchor_to_target() -> None:
    state = build_initial_state("FlashAttention", "know_name", max_depth=3)
    target = next(node for node in state["nodes"] if node["layer"] == "L0")

    pairs = {(edge["source"], edge["target"], edge["type"]) for edge in state["edges"]}
    for anchor in ANCHORS:
        assert (anchor.id, target["id"], anchor.edge_type.value) in pairs


def test_build_initial_state_rejects_empty_concept() -> None:
    with pytest.raises(ValueError):
        build_initial_state("   ", "know_name", max_depth=3)


def test_build_initial_state_rejects_unknown_familiarity() -> None:
    with pytest.raises(ValueError):
        build_initial_state("FlashAttention", "expert", max_depth=3)


def test_edge_type_for_anchor_defaults_safely() -> None:
    assert edge_type_for_anchor("prerequisites") == "requires"
    assert edge_type_for_anchor("unknown") == "explains"


def test_bfs_score_orders_priority_before_source_count() -> None:
    high = {"branch_priority": "high", "source_ids": []}
    low_with_sources = {"branch_priority": "low", "source_ids": [1, 2, 3]}

    assert bfs_score(high) > bfs_score(low_with_sources)


def test_select_bfs_candidates_filters_and_limits() -> None:
    nodes = [
        {
            "id": "high",
            "layer": "L2",
            "continue_signal": "EXPAND_DEEPER",
            "branch_priority": "high",
            "source_ids": [],
        },
        {
            "id": "leaf",
            "layer": "L2",
            "continue_signal": "LEAF",
            "branch_priority": "high",
            "source_ids": [1, 2, 3],
        },
        {
            "id": "other_layer",
            "layer": "L3",
            "continue_signal": "EXPAND_DEEPER",
            "branch_priority": "high",
            "source_ids": [],
        },
    ]

    result = select_bfs_candidates(nodes, layer="L2", limit=1)

    assert [node["id"] for node in result] == ["high"]
