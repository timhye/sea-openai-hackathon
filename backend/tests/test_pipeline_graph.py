from app.pipeline_graph import map_results_node, pipeline_graph


def _base_state(expansion=None, layer="L2", parent_id="mechanism"):
    return {
        "concept": "FlashAttention",
        "parent_id": parent_id,
        "parent_label": "Mechanism",
        "parent_summary": "Tiling.",
        "parent_edge_type": "explains",
        "layer": layer,
        "findings": [],
        "expansion": expansion,
        "result_nodes": [],
        "result_edges": [],
        "result_sources": [],
    }


def test_map_results_leaf_returns_empty():
    state = _base_state(expansion={
        "child_nodes": [],
        "edges": [],
        "continue_signal": "LEAF",
        "branch_priority": "low",
        "rationale": "Atomic.",
        "merges": [],
        "additional_parents": [],
    })
    result = map_results_node(state)
    assert result["result_nodes"] == []
    assert result["result_edges"] == []
    assert result["result_sources"] == []


def test_map_results_none_expansion_returns_empty():
    result = map_results_node(_base_state(expansion=None))
    assert result["result_nodes"] == []
    assert result["result_edges"] == []
    assert result["result_sources"] == []


def test_map_results_tags_layer_and_parent():
    state = _base_state(
        layer="L2",
        parent_id="mechanism",
        expansion={
            "child_nodes": [
                {"id": "tiling", "label": "Tiling", "summary": "SRAM.", "sources": [{"local_id": 1, "title": "T", "url": "u", "publisher": "p"}], "support_level": "strong", "layer": "L2"}
            ],
            "edges": [{"source": "mechanism", "target": "tiling", "type": "explains", "reason": "r", "support_level": "strong"}],
            "continue_signal": "EXPAND_DEEPER",
            "branch_priority": "high",
            "rationale": "Rich.",
            "merges": [],
            "additional_parents": [],
        }
    )
    result = map_results_node(state)
    assert result["result_nodes"][0]["layer"] == "L2"
    assert result["result_nodes"][0]["parent_id"] == "mechanism"
    assert result["result_nodes"][0]["verbose_detail"] == "SRAM."
    assert result["result_nodes"][0]["branch_priority"] == "high"
    assert len(result["result_sources"]) == 1
    hierarchy_edges = [e for e in result["result_edges"] if e["type"] == "part_of"]
    assert hierarchy_edges == [{
        "source": "tiling",
        "target": "mechanism",
        "type": "part_of",
        "label": "part_of",
        "reason": "Tiling is part of Mechanism",
        "support_level": "strong",
    }]
    explains = [e for e in result["result_edges"] if e["type"] == "explains"]
    assert explains[0]["label"] == "explains"


def test_map_results_preserves_expansion_edge_source_ids():
    state = _base_state(
        layer="L2",
        parent_id="mechanism",
        expansion={
            "child_nodes": [
                {
                    "id": "tiling",
                    "label": "Tiling",
                    "summary": "SRAM.",
                    "sources": [{"local_id": 1, "title": "T", "url": "u", "publisher": "p"}],
                    "support_level": "strong",
                    "layer": "L2",
                }
            ],
            "edges": [
                {
                    "source": "tiling",
                    "target": "mechanism",
                    "type": "explains",
                    "reason": "Cited by the source.",
                    "support_level": "strong",
                    "source_ids": [1],
                }
            ],
            "continue_signal": "EXPAND_DEEPER",
            "branch_priority": "high",
            "rationale": "Rich.",
            "merges": [],
            "additional_parents": [],
        },
    )

    result = map_results_node(state)

    explains = [e for e in result["result_edges"] if e["type"] == "explains"]
    assert explains[0]["source_ids"] == [1]


def test_map_results_dedupes_duplicate_hierarchy_edge():
    state = _base_state(
        layer="L2",
        parent_id="mechanism",
        expansion={
            "child_nodes": [
                {"id": "tiling", "label": "Tiling", "summary": "SRAM.", "sources": [], "support_level": "strong", "layer": "L2"}
            ],
            "edges": [{"source": "tiling", "target": "mechanism", "type": "part_of", "label": "part_of", "reason": "model edge", "support_level": "weak"}],
            "continue_signal": "EXPAND_DEEPER",
            "branch_priority": "high",
            "rationale": "Rich.",
            "merges": [],
            "additional_parents": [],
        }
    )
    result = map_results_node(state)
    hierarchy_edges = [e for e in result["result_edges"] if e["source"] == "tiling" and e["target"] == "mechanism" and e["type"] == "part_of"]
    assert len(hierarchy_edges) == 1
    assert hierarchy_edges[0]["reason"] == "Tiling is part of Mechanism"
    assert hierarchy_edges[0]["support_level"] == "strong"


def test_pipeline_graph_compiles():
    assert pipeline_graph is not None


def test_pipeline_graph_runtime_bypasses_linker():
    node_names = set(pipeline_graph.get_graph().nodes)
    assert "linker" not in node_names
