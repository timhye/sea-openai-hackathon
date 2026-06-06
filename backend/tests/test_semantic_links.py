import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from app.schemas import SemanticLinkDecision, SemanticLinkOutput
from app.semantic_links import select_semantic_link_candidates, semantic_link_node


def _state(**overrides):
    base = {
        "concept": "FlashAttention",
        "familiarity": "know_name",
        "max_depth": 3,
        "current_layer": 3,
        "nodes": [
            {
                "id": "mechanism",
                "label": "Mechanism",
                "layer": "L1",
                "summary": "How FlashAttention works.",
                "parent_id": "flashattention",
                "source_ids": [1],
            },
            {
                "id": "online_softmax",
                "label": "Online Softmax",
                "layer": "L2",
                "summary": "Online normalization inside tiled attention.",
                "parent_id": "mechanism",
                "source_ids": [1, 2],
            },
            {
                "id": "memory_bandwidth",
                "label": "Memory Bandwidth",
                "layer": "L2",
                "summary": "HBM traffic limits attention performance.",
                "parent_id": "failure_modes",
                "source_ids": [2],
            },
        ],
        "edges": [
            {"source": "online_softmax", "target": "mechanism", "type": "part_of"}
        ],
        "sources": [],
        "bfs_candidates": [],
        "node_embeddings": {
            "mechanism": [1.0, 0.0, 0.0],
            "online_softmax": [0.98, 0.02, 0.0],
            "memory_bandwidth": [0.96, 0.04, 0.0],
        },
        "stage": "complete",
        "initial_question": None,
        "initial_answer": None,
        "query": None,
        "query_context": None,
        "query_result": None,
    }
    base.update(overrides)
    return base


def _make_mock_parse_response(parsed_obj):
    choice = MagicMock()
    choice.message.parsed = parsed_obj
    resp = MagicMock()
    resp.choices = [choice]
    return resp


def test_candidate_selection_excludes_self_duplicates_and_existing_pairs():
    candidates = select_semantic_link_candidates(
        _state()["nodes"],
        _state()["node_embeddings"],
        _state()["edges"],
        max_candidates=10,
        per_node_limit=3,
        min_similarity=0.5,
    )

    pairs = {(candidate.source_id, candidate.target_id) for candidate in candidates}
    unordered = {frozenset(pair) for pair in pairs}

    assert all(source != target for source, target in pairs)
    assert len(unordered) == len(pairs)
    assert frozenset({"online_softmax", "mechanism"}) not in unordered
    assert frozenset({"mechanism", "memory_bandwidth"}) in unordered
    assert frozenset({"online_softmax", "memory_bandwidth"}) in unordered


def test_candidate_selection_respects_global_and_per_node_caps():
    nodes = [
        {"id": f"n{i}", "label": f"N{i}", "layer": "L2", "summary": "", "parent_id": f"p{i}"}
        for i in range(5)
    ]
    embeddings = {node["id"]: [1.0, 0.0] for node in nodes}

    candidates = select_semantic_link_candidates(
        nodes,
        embeddings,
        [],
        max_candidates=2,
        per_node_limit=1,
        min_similarity=0.1,
    )

    seen_counts: dict[str, int] = {}
    for candidate in candidates:
        seen_counts[candidate.source_id] = seen_counts.get(candidate.source_id, 0) + 1
        seen_counts[candidate.target_id] = seen_counts.get(candidate.target_id, 0) + 1

    assert len(candidates) <= 2
    assert all(count <= 1 for count in seen_counts.values())


def test_semantic_link_node_returns_valid_typed_edges_with_evidence():
    parsed = SemanticLinkOutput(
        links=[
            SemanticLinkDecision(
                source="memory_bandwidth",
                target="online_softmax",
                type="limits",
                reason="Memory bandwidth constrains the tiled online softmax path.",
                support_level="moderate",
                source_ids=[2],
            ),
            SemanticLinkDecision(
                source="mechanism",
                target="memory_bandwidth",
                type="none",
                reason="No direct relationship.",
                support_level="weak",
                source_ids=[],
            ),
        ]
    )

    with patch("app.semantic_links.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.beta.chat.completions.parse = AsyncMock(
            return_value=_make_mock_parse_response(parsed)
        )
        mock_get_client.return_value = mock_client

        result = asyncio.run(semantic_link_node(_state()))

    assert result["edges"] == [
        {
            "source": "memory_bandwidth",
            "target": "online_softmax",
            "type": "limits",
            "label": "limits",
            "reason": "Memory bandwidth constrains the tiled online softmax path.",
            "support_level": "moderate",
            "source_ids": [2],
        }
    ]


def test_semantic_link_node_provider_failure_returns_empty():
    with patch("app.semantic_links.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.beta.chat.completions.parse = AsyncMock(side_effect=Exception("API error"))
        mock_get_client.return_value = mock_client

        result = asyncio.run(semantic_link_node(_state()))

    assert result == {}
