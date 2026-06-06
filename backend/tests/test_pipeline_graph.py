from __future__ import annotations

from copy import deepcopy

from app.pipeline_graph import map_results_node


def _base_state(expansion: dict | None = None) -> dict:
    return {
        "concept": "FlashAttention",
        "parent_id": "mechanism",
        "parent_label": "Mechanism",
        "parent_summary": "How it works.",
        "parent_edge_type": "explains",
        "layer": "L2",
        "findings": [],
        "expansion": expansion,
        "result_nodes": [],
        "result_edges": [],
        "result_sources": [],
    }


def test_map_results_leaf_returns_empty() -> None:
    result = map_results_node(
        _base_state(
            {
                "child_nodes": [],
                "edges": [],
                "continue_signal": "LEAF",
                "branch_priority": "low",
                "rationale": "Atomic.",
            }
        )
    )

    assert result == {"result_nodes": [], "result_edges": [], "result_sources": []}


def test_map_results_stamps_layer_parent_and_expansion_metadata() -> None:
    result = map_results_node(
        _base_state(
            {
                "child_nodes": [
                    {
                        "id": "online_softmax",
                        "label": "Online softmax",
                        "summary": "Maintains a running normalizer.",
                        "sources": [
                            {
                                "local_id": 1,
                                "title": "FlashAttention",
                                "url": "https://arxiv.org/abs/2205.14135",
                                "publisher": "arXiv",
                            }
                        ],
                        "support_level": "strong",
                        "layer": "ignored",
                    }
                ],
                "edges": [],
                "continue_signal": "EXPAND_DEEPER",
                "branch_priority": "high",
                "rationale": "Rich.",
            }
        )
    )

    node = result["result_nodes"][0]
    assert node["layer"] == "L2"
    assert node["parent_id"] == "mechanism"
    assert node["branch_priority"] == "high"
    assert node["continue_signal"] == "EXPAND_DEEPER"
    assert node["source_ids"] == [1]
    assert result["result_sources"][0]["local_id"] == 1


def test_map_results_adds_deterministic_hierarchy_edge() -> None:
    result = map_results_node(
        _base_state(
            {
                "child_nodes": [
                    {
                        "id": "tiling",
                        "label": "Tiling",
                        "summary": "Blocks computation.",
                        "sources": [],
                        "support_level": "moderate",
                        "layer": "L2",
                    }
                ],
                "edges": [],
                "continue_signal": "LEAF",
                "branch_priority": "medium",
                "rationale": "Done.",
            }
        )
    )

    assert result["result_edges"] == [
        {
            "source": "tiling",
            "target": "mechanism",
            "type": "part_of",
            "label": "part_of",
            "reason": "Tiling is part of Mechanism.",
            "support_level": "moderate",
            "source_ids": [],
        }
    ]


def test_map_results_filters_invalid_semantic_edges() -> None:
    result = map_results_node(
        _base_state(
            {
                "child_nodes": [
                    {
                        "id": "tiling",
                        "label": "Tiling",
                        "summary": "Blocks computation.",
                        "sources": [],
                        "support_level": "strong",
                        "layer": "L2",
                    }
                ],
                "edges": [
                    {
                        "source": "tiling",
                        "target": "missing",
                        "type": "explains",
                        "reason": "Invalid.",
                        "support_level": "weak",
                    }
                ],
                "continue_signal": "LEAF",
                "branch_priority": "low",
                "rationale": "Done.",
            }
        )
    )

    assert len(result["result_edges"]) == 1
    assert result["result_edges"][0]["type"] == "part_of"


def test_map_results_does_not_mutate_input() -> None:
    state = _base_state(
        {
            "child_nodes": [
                {
                    "id": "tiling",
                    "label": "Tiling",
                    "summary": "Blocks computation.",
                    "sources": [],
                    "support_level": "strong",
                    "layer": "L2",
                }
            ],
            "edges": [],
            "continue_signal": "LEAF",
            "branch_priority": "low",
            "rationale": "Done.",
        }
    )
    original = deepcopy(state)

    map_results_node(state)

    assert state == original
