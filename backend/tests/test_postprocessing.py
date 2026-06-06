from __future__ import annotations

from app.postprocessing import (
    collapse_citations,
    dedup_nodes,
    insert_target_edges,
    normalize_label,
    postprocess_graph,
)


def test_normalize_label_is_conservative_but_case_insensitive() -> None:
    assert normalize_label("Flash-Attention!") == "flash attention"


def test_collapse_citations_deduplicates_by_url_and_renumbers() -> None:
    sources = [
        {"local_id": 10, "title": "A", "url": "https://a.test/", "publisher": "P"},
        {"local_id": 11, "title": "A copy", "url": "https://a.test", "publisher": "P"},
        {"local_id": 12, "title": "B", "url": "https://b.test", "publisher": "P"},
    ]

    result = collapse_citations(sources)

    assert [source["local_id"] for source in result] == [1, 2]
    assert [source["url"] for source in result] == ["https://a.test/", "https://b.test"]


def test_dedup_nodes_merges_sources_and_keeps_stronger_support() -> None:
    nodes = [
        {
            "id": "a",
            "label": "Online Softmax",
            "layer": "L2",
            "sources": [{"local_id": 1, "title": "A", "url": "https://a.test", "publisher": "P"}],
            "source_ids": [1],
            "support_level": "weak",
        },
        {
            "id": "b",
            "label": "online-softmax",
            "layer": "L2",
            "sources": [{"local_id": 2, "title": "B", "url": "https://b.test", "publisher": "P"}],
            "source_ids": [2],
            "support_level": "strong",
        },
    ]

    result, id_map = dedup_nodes(nodes)

    assert len(result) == 1
    assert id_map == {"b": "a"}
    assert result[0]["support_level"] == "strong"
    assert {source["url"] for source in result[0]["sources"]} == {
        "https://a.test",
        "https://b.test",
    }


def test_insert_target_edges_repairs_missing_l1_edges() -> None:
    nodes = [
        {"id": "flashattention", "label": "FlashAttention", "layer": "L0"},
        {
            "id": "prerequisites",
            "label": "Prerequisites",
            "layer": "L1",
            "edge_type": "requires",
        },
    ]

    edges = insert_target_edges(nodes, [])

    assert edges[0]["source"] == "prerequisites"
    assert edges[0]["target"] == "flashattention"
    assert edges[0]["type"] == "requires"


def test_postprocess_graph_remaps_edges_after_node_dedup() -> None:
    state = {
        "nodes": [
            {"id": "target", "label": "Target", "layer": "L0", "sources": [], "source_ids": []},
            {
                "id": "a",
                "label": "Online Softmax",
                "layer": "L2",
                "sources": [{"local_id": 1, "title": "A", "url": "https://a.test", "publisher": "P"}],
                "source_ids": [1],
            },
            {
                "id": "b",
                "label": "online-softmax",
                "layer": "L2",
                "sources": [{"local_id": 2, "title": "B", "url": "https://b.test", "publisher": "P"}],
                "source_ids": [2],
            },
        ],
        "edges": [
            {
                "source": "b",
                "target": "target",
                "type": "explains",
                "reason": "Relation.",
                "support_level": "moderate",
                "source_ids": [2],
            }
        ],
        "sources": [],
    }

    result = postprocess_graph(state)

    assert {node["id"] for node in result["nodes"]} == {"target", "a"}
    assert result["edges"][0]["source"] == "a"
    assert result["edges"][0]["target"] == "target"
    assert [source["local_id"] for source in result["sources"]] == [1, 2]


def test_postprocess_graph_drops_edges_to_removed_self_loops() -> None:
    state = {
        "nodes": [
            {"id": "a", "label": "Tiling", "layer": "L2", "sources": [], "source_ids": []},
            {"id": "b", "label": "tiling", "layer": "L2", "sources": [], "source_ids": []},
        ],
        "edges": [
            {
                "source": "a",
                "target": "b",
                "type": "compares_with",
                "reason": "Duplicate.",
                "support_level": "weak",
                "source_ids": [],
            }
        ],
        "sources": [],
    }

    result = postprocess_graph(state)

    assert result["edges"] == []
