import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.agents.research import research_node
from app.state import PipelineState


def _make_state(layer: str = "L2") -> PipelineState:
    return {
        "concept": "FlashAttention",
        "parent_id": "mechanism",
        "parent_label": "Mechanism",
        "parent_summary": "FlashAttention reduces HBM reads via tiling.",
        "parent_edge_type": "explains",
        "layer": layer,
        "findings": [],
        "expansion": None,
        "result_nodes": [],
        "result_edges": [],
        "result_sources": [],
    }


def _make_mock_response(text: str):
    msg = MagicMock()
    msg.type = "message"
    content = MagicMock()
    content.text = text
    msg.content = [content]
    resp = MagicMock()
    resp.output = [msg]
    return resp


@pytest.mark.asyncio
async def test_research_node_returns_findings():
    findings_json = '{"findings": [{"label": "Tiling", "summary": "SRAM tiling reduces HBM reads.", "sources": []}]}'
    mock_response = _make_mock_response(findings_json)

    with patch("app.agents.research.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.responses.create = AsyncMock(return_value=mock_response)
        mock_get_client.return_value = mock_client

        result = await research_node(_make_state("L2"))

    assert "findings" in result
    assert len(result["findings"]) >= 1
    assert result["findings"][0]["label"] == "Tiling"


@pytest.mark.asyncio
async def test_research_node_l3_also_returns_findings():
    findings_json = '{"findings": [{"label": "Online softmax", "summary": "Fused kernel.", "sources": []}]}'
    mock_response = _make_mock_response(findings_json)

    with patch("app.agents.research.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.responses.create = AsyncMock(return_value=mock_response)
        mock_get_client.return_value = mock_client

        result = await research_node(_make_state("L3"))

    assert len(result["findings"]) >= 1


@pytest.mark.asyncio
async def test_research_node_handles_malformed_json_gracefully():
    mock_response = _make_mock_response("not valid json at all")

    with patch("app.agents.research.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.responses.create = AsyncMock(return_value=mock_response)
        mock_get_client.return_value = mock_client

        result = await research_node(_make_state("L2"))

    # should not raise, should return empty findings
    assert result["findings"] == []
