from app.postprocessing import (
    collapse_citations,
    dedup_edges,
    dedup_nodes,
    insert_target_edges,
    postprocess_node,
)


def test_collapse_citations_deduplicates_by_url():
    sources = [
        {"local_id": 1, "url": "https://a.com", "title": "A", "publisher": "P"},
        {"local_id": 2, "url": "https://b.com", "title": "B", "publisher": "P"},
        {"local_id": 3, "url": "https://a.com", "title": "A dup", "publisher": "P"},
    ]
    result = collapse_citations(sources)
    urls = [s["url"] for s in result]
    assert len(urls) == len(set(urls))
    assert len(result) == 2


def test_collapse_citations_renumbers_from_one():
    sources = [
        {"local_id": 99, "url": "https://a.com", "title": "A", "publisher": "P"},
        {"local_id": 7, "url": "https://b.com", "title": "B", "publisher": "P"},
    ]
    result = collapse_citations(sources)
    ids = [s["local_id"] for s in result]
    assert ids == [1, 2]


def test_dedup_nodes_removes_exact_label_duplicates():
    nodes = [
        {"id": "a", "label": "Tiling", "layer": "L2"},
        {"id": "b", "label": "Tiling", "layer": "L2"},
        {"id": "c", "label": "Online Softmax", "layer": "L2"},
    ]
    result, _ = dedup_nodes(nodes)
    labels = [n["label"] for n in result]
    assert labels.count("Tiling") == 1
    assert len(result) == 2


def test_dedup_nodes_keeps_first_occurrence():
    nodes = [
        {"id": "first", "label": "Tiling", "layer": "L2"},
        {"id": "second", "label": "Tiling", "layer": "L2"},
    ]
    result, _ = dedup_nodes(nodes)
    assert result[0]["id"] == "first"


def test_dedup_nodes_returns_id_map_for_removed():
    nodes = [
        {"id": "first", "label": "Tiling", "layer": "L2"},
        {"id": "second", "label": "Tiling", "layer": "L2"},
    ]
    _, id_map = dedup_nodes(nodes)
    assert id_map["second"] == "first"


def test_insert_target_edges_adds_l1_to_l0():
    nodes = [
        {"id": "flashattention", "label": "FlashAttention", "layer": "L0"},
        {"id": "mechanism", "label": "Mechanism", "layer": "L1"},
        {"id": "prerequisites", "label": "Prerequisites", "layer": "L1"},
    ]
    edges = []
    result = insert_target_edges(nodes, edges)
    targets = {e["target"] for e in result}
    assert "flashattention" in targets
    assert len(result) == 2


def test_dedup_edges_removes_duplicate_triples():
    edges = [
        {"source": "a", "target": "b", "type": "part_of", "label": "part_of", "reason": "r1", "support_level": "strong"},
        {"source": "a", "target": "b", "type": "part_of", "label": "part_of", "reason": "r2", "support_level": "weak"},
        {"source": "a", "target": "b", "type": "explains", "label": "explains", "reason": "r3", "support_level": "moderate"},
    ]
    result = dedup_edges(edges)
    assert len(result) == 2
    assert result[0]["reason"] == "r1"


def test_insert_target_edges_uses_part_of():
    nodes = [
        {"id": "flashattention", "label": "FlashAttention", "layer": "L0"},
        {"id": "prerequisites", "label": "Prerequisites", "layer": "L1"},
        {"id": "failure_modes", "label": "Failure Modes", "layer": "L1"},
    ]
    result = insert_target_edges(nodes, [])
    types = {e["source"]: e["type"] for e in result}
    assert types["prerequisites"] == "part_of"
    assert types["failure_modes"] == "part_of"


def test_insert_target_edges_adds_part_of_even_when_semantic_edge_exists():
    nodes = [
        {"id": "flashattention", "label": "FlashAttention", "layer": "L0"},
        {"id": "mechanism", "label": "Mechanism", "layer": "L1"},
    ]
    existing = [{
        "source": "mechanism",
        "target": "flashattention",
        "type": "explains",
        "label": "explains",
        "reason": "semantic note",
        "support_level": "strong",
    }]
    result = insert_target_edges(nodes, existing)
    types = {e["type"] for e in result}
    assert types == {"explains", "part_of"}


def test_postprocessing_remaps_edge_source_ids():
    state = {
        "sources": [
            {"local_id": 10, "url": "https://a.com", "title": "A", "publisher": "P"},
            {"local_id": 20, "url": "https://b.com", "title": "B", "publisher": "P"},
            {"local_id": 30, "url": "https://a.com", "title": "A duplicate", "publisher": "P"},
        ],
        "nodes": [
            {"id": "root", "label": "Root", "layer": "L0", "sources": []},
            {"id": "child", "label": "Child", "layer": "L1", "sources": []},
        ],
        "edges": [
            {
                "source": "child",
                "target": "root",
                "type": "explains",
                "label": "explains",
                "reason": "Source-supported edge.",
                "support_level": "strong",
                "source_ids": [30, 20, 999],
            }
        ],
    }

    result = postprocess_node(state)

    edge = next(e for e in result["edges"] if e["type"] == "explains")
    assert edge["source_ids"] == [1, 2]
