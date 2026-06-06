from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.agents.research import research_node
from app.config import load_settings


class FakeResponses:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(output_text=self.text)


class FakeResearchClient:
    def __init__(self, text: str) -> None:
        self.responses = FakeResponses(text)


@pytest.mark.asyncio
async def test_research_node_runs_two_queries_and_renumbers_sources() -> None:
    client = FakeResearchClient(
        """
        {
          "findings": [
            {
              "label": "IO awareness",
              "summary": "FlashAttention reduces memory traffic.",
              "sources": [
                {"local_id": 99, "title": "Paper", "url": "https://paper.test", "publisher": "arXiv"}
              ]
            }
          ]
        }
        """
    )

    result = await research_node(
        _state(),
        client=client,
        runtime_settings=load_settings(openai_api_key="test"),
    )

    assert len(client.responses.calls) == 2
    assert [finding["sources"][0]["local_id"] for finding in result["findings"]] == [1, 2]


@pytest.mark.asyncio
async def test_research_node_ignores_malformed_json() -> None:
    result = await research_node(
        _state(),
        client=FakeResearchClient("not json"),
        runtime_settings=load_settings(openai_api_key="test"),
    )

    assert result == {"findings": []}


def _state() -> dict:
    return {
        "concept": "FlashAttention",
        "parent_id": "mechanism",
        "parent_label": "Mechanism",
        "parent_summary": "How it works.",
        "parent_edge_type": "explains",
        "layer": "L2",
        "findings": [],
        "expansion": None,
        "result_nodes": [],
        "result_edges": [],
        "result_sources": [],
    }
