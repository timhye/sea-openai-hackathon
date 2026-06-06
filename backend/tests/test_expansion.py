import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.agents.expansion import expansion_node
from app.state import PipelineState


def _make_state(layer: str = "L2", findings=None) -> PipelineState:
    return {
        "concept": "FlashAttention",
        "parent_id": "mechanism",
        "parent_label": "Mechanism",
        "parent_summary": "Tiling reduces HBM reads.",
        "parent_edge_type": "explains",
        "layer": layer,
        "findings": findings or [
            {"label": "Tiling", "summary": "SRAM tiling.", "sources": []}
        ],
        "expansion": None,
        "result_nodes": [],
        "result_edges": [],
        "result_sources": [],
    }


def _make_mock_parse_response(parsed_obj):
    choice = MagicMock()
    choice.message.parsed = parsed_obj
    resp = MagicMock()
    resp.choices = [choice]
    return resp


@pytest.mark.asyncio
async def test_expansion_node_returns_expansion():
    from app.schemas import ExpansionOutput, ContinueSignal, BranchPriority

    parsed = ExpansionOutput(
        child_nodes=[],
        edges=[],
        continue_signal=ContinueSignal.LEAF,
        branch_priority=BranchPriority.low,
        rationale="Already atomic.",
    )

    with patch("app.agents.expansion.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.beta.chat.completions.parse = AsyncMock(
            return_value=_make_mock_parse_response(parsed)
        )
        mock_get_client.return_value = mock_client

        result = await expansion_node(_make_state())

    assert result["expansion"] is not None
    assert result["expansion"]["continue_signal"] == "LEAF"


@pytest.mark.asyncio
async def test_expansion_node_leaf_has_empty_children():
    from app.schemas import ExpansionOutput, ContinueSignal, BranchPriority

    parsed = ExpansionOutput(
        child_nodes=[],
        edges=[],
        continue_signal=ContinueSignal.LEAF,
        branch_priority=BranchPriority.low,
        rationale="Atomic.",
    )

    with patch("app.agents.expansion.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.beta.chat.completions.parse = AsyncMock(
            return_value=_make_mock_parse_response(parsed)
        )
        mock_get_client.return_value = mock_client

        result = await expansion_node(_make_state())

    assert result["expansion"]["child_nodes"] == []


@pytest.mark.asyncio
async def test_expansion_node_l3_returns_children():
    from app.schemas import ExpansionOutput, ContinueSignal, BranchPriority, ExpansionNode, SupportLevel

    child = ExpansionNode(
        id="online_softmax",
        label="Online Softmax",
        summary="Fused softmax kernel.",
        sources=[],
        support_level=SupportLevel.strong,
        layer="L3",
    )
    parsed = ExpansionOutput(
        child_nodes=[child],
        edges=[],
        continue_signal=ContinueSignal.EXPAND_DEEPER,
        branch_priority=BranchPriority.high,
        rationale="Deep subtopic.",
    )

    with patch("app.agents.expansion.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.beta.chat.completions.parse = AsyncMock(
            return_value=_make_mock_parse_response(parsed)
        )
        mock_get_client.return_value = mock_client

        result = await expansion_node(_make_state(layer="L3"))

    assert len(result["expansion"]["child_nodes"]) == 1
    assert result["expansion"]["continue_signal"] == "EXPAND_DEEPER"
