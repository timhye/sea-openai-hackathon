import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.agents.linker import linker_node
from app.state import PipelineState


def _make_state(expansion=None) -> PipelineState:
    return {
        "concept": "FlashAttention",
        "parent_id": "mechanism",
        "parent_label": "Mechanism",
        "parent_summary": "Tiling.",
        "parent_edge_type": "explains",
        "layer": "L2",
        "findings": [],
        "expansion": expansion or {
            "child_nodes": [
                {"id": "tiling", "label": "Tiling", "summary": "SRAM tiling.", "sources": [], "support_level": "strong", "layer": "L2"}
            ],
            "edges": [],
            "continue_signal": "EXPAND_DEEPER",
            "branch_priority": "high",
            "rationale": "Rich.",
        },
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
async def test_linker_node_runs_on_leaf_expansion():
    from app.schemas import LinkerOutput

    parsed = LinkerOutput(merges=[], additional_parents=[])

    with patch("app.agents.linker.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.beta.chat.completions.parse = AsyncMock(
            return_value=_make_mock_parse_response(parsed)
        )
        mock_get_client.return_value = mock_client

        state = _make_state(expansion={
            "child_nodes": [],
            "edges": [],
            "continue_signal": "LEAF",
            "branch_priority": "low",
            "rationale": "Atomic.",
        })
        result = await linker_node(state)

    mock_client.beta.chat.completions.parse.assert_awaited_once()
    assert result["expansion"]["child_nodes"] == []


@pytest.mark.asyncio
async def test_linker_node_records_merges():
    from app.schemas import LinkerOutput, LinkerMerge

    parsed = LinkerOutput(
        merges=[LinkerMerge(node_a_id="tiling", node_b_id="tiling_v2", canonical_label="Tiling")],
        additional_parents=[],
    )

    with patch("app.agents.linker.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.beta.chat.completions.parse = AsyncMock(
            return_value=_make_mock_parse_response(parsed)
        )
        mock_get_client.return_value = mock_client

        result = await linker_node(_make_state())

    merges = result["expansion"].get("merges", [])
    assert any(merge["node_a_id"] == "tiling" for merge in merges)


@pytest.mark.asyncio
async def test_linker_node_preserves_existing_expansion_fields():
    from app.schemas import LinkerOutput

    parsed = LinkerOutput(merges=[], additional_parents=[])

    with patch("app.agents.linker.get_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.beta.chat.completions.parse = AsyncMock(
            return_value=_make_mock_parse_response(parsed)
        )
        mock_get_client.return_value = mock_client

        result = await linker_node(_make_state())

    assert result["expansion"]["branch_priority"] == "high"
    assert result["expansion"]["continue_signal"] == "EXPAND_DEEPER"
