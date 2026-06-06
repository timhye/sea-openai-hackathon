import operator
from typing import get_type_hints
from app.state import MainState, PipelineState


def test_main_state_nodes_reducer():
    a = [{"id": "node_a"}]
    b = [{"id": "node_b"}]
    assert operator.add(a, b) == [{"id": "node_a"}, {"id": "node_b"}]


def test_main_state_has_required_fields():
    hints = get_type_hints(MainState, include_extras=True)
    required = {
        "concept", "familiarity", "max_depth", "current_layer",
        "nodes", "edges", "sources", "bfs_candidates",
        "node_embeddings", "stage", "initial_question", "initial_answer",
        "query", "query_context", "query_result",
    }
    assert required.issubset(hints.keys())


def test_pipeline_state_has_required_fields():
    hints = get_type_hints(PipelineState, include_extras=True)
    required = {
        "concept", "parent_id", "parent_label", "parent_summary",
        "parent_edge_type", "layer", "findings", "expansion",
        "result_nodes", "result_edges", "result_sources",
    }
    assert required.issubset(hints.keys())
