import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.reconciliation import reconcile_node


def _make_state(nodes=None, edges=None):
    return {
        "concept": "FlashAttention",
        "familiarity": "know_name",
        "max_depth": 3,
        "current_layer": 2,
        "nodes": nodes or [
            {"id": "tiling", "label": "Tiling", "layer": "L2", "summary": "SRAM tiling.", "sources": [], "support_level": "strong", "parent_id": "mechanism"},
            {"id": "softmax", "label": "Online Softmax", "layer": "L2", "summary": "Fused softmax.", "sources": [], "support_level": "strong", "parent_id": "mechanism"},
        ],
        "edges": edges or [],
        "sources": [],
        "bfs_candidates": [],
        "node_embeddings": {},
        "stage": "building",
        "initial_question": None,
        "initial_answer": None,
        "query": None,
        "query_context": None,
        "query_result": None,
    }


def _mock_llm(content: str):
    mock_resp = MagicMock()
    mock_resp.choices = [MagicMock()]
    mock_resp.choices[0].message.content = content
    return mock_resp


@pytest.mark.asyncio
async def test_reconcile_node_adds_cross_link():
    payload = '{"merges": [], "cross_links": [{"source": "tiling", "target": "softmax", "reason": "Both are SRAM optimizations."}]}'

    with patch("app.reconciliation.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=_mock_llm(payload))
        mock_get_client.return_value = mock_client

        result = await reconcile_node(_make_state())

    cross = [e for e in result["edges"] if e["type"] == "compares_with"]
    assert len(cross) == 1
    assert cross[0]["source"] == "tiling"
    assert cross[0]["target"] == "softmax"


@pytest.mark.asyncio
async def test_reconciliation_preserves_edge_source_ids():
    payload = '{"merges": [], "cross_links": [{"source": "tiling", "target": "softmax", "reason": "Both cite the same implementation note.", "source_ids": [2]}]}'

    with patch("app.reconciliation.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=_mock_llm(payload))
        mock_get_client.return_value = mock_client

        result = await reconcile_node(_make_state())

    cross = [e for e in result["edges"] if e["type"] == "compares_with"]
    assert cross[0]["source_ids"] == [2]


@pytest.mark.asyncio
async def test_reconcile_node_merge_removes_node():
    payload = '{"merges": [{"node_a_id": "tiling", "node_b_id": "softmax", "canonical_label": "Tiling"}], "cross_links": []}'

    with patch("app.reconciliation.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=_mock_llm(payload))
        mock_get_client.return_value = mock_client

        result = await reconcile_node(_make_state())

    remaining_ids = {n["id"] for n in result["nodes"]}
    assert "softmax" not in remaining_ids
    assert "tiling" in remaining_ids


@pytest.mark.asyncio
async def test_reconcile_node_merge_drops_dangling_edges():
    edges = [{"source": "tiling", "target": "softmax", "type": "compares_with", "label": "compares_with", "reason": "related", "support_level": "moderate"}]
    payload = '{"merges": [{"node_a_id": "tiling", "node_b_id": "softmax", "canonical_label": "Tiling"}], "cross_links": []}'

    with patch("app.reconciliation.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=_mock_llm(payload))
        mock_get_client.return_value = mock_client

        result = await reconcile_node(_make_state(edges=edges))

    for e in result["edges"]:
        assert e.get("source") != "softmax" and e.get("target") != "softmax"


@pytest.mark.asyncio
async def test_reconcile_node_provider_failure_returns_empty():
    with patch("app.reconciliation.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(side_effect=Exception("API error"))
        mock_get_client.return_value = mock_client

        result = await reconcile_node(_make_state())

    assert result == {}


@pytest.mark.asyncio
async def test_reconcile_node_skips_malformed_cross_link():
    payload = '{"merges": [], "cross_links": [{"source": "tiling"}, {"source": "tiling", "target": "softmax", "reason": "valid"}]}'

    with patch("app.reconciliation.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=_mock_llm(payload))
        mock_get_client.return_value = mock_client

        result = await reconcile_node(_make_state())

    cross = [e for e in result["edges"] if e["type"] == "compares_with"]
    assert len(cross) == 1
    assert cross[0]["source"] == "tiling"
    assert cross[0]["target"] == "softmax"


@pytest.mark.asyncio
async def test_reconcile_node_single_node_skips_llm():
    state = _make_state(nodes=[
        {"id": "tiling", "label": "Tiling", "layer": "L2", "summary": "SRAM tiling.", "sources": [], "support_level": "strong", "parent_id": "mechanism"},
    ])
    result = await reconcile_node(state)
    assert result == {}
