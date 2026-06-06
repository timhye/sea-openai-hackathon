from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.agents.pipeline import run_agent_pipeline
from app.config import load_settings
from app.schemas import ExpansionOutput


class FakeLiveClient:
    def __init__(self) -> None:
        self.responses = SimpleNamespace(create=self._research)
        self.beta = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(parse=self._expand),
            )
        )

    async def _research(self, **kwargs):
        return SimpleNamespace(
            output_text="""
            {
              "findings": [
                {
                  "label": "Tiling",
                  "summary": "Uses tiles.",
                  "sources": [
                    {"local_id": 1, "title": "Paper", "url": "https://paper.test", "publisher": "arXiv"}
                  ]
                }
              ]
            }
            """
        )

    async def _expand(self, **kwargs):
        parsed = ExpansionOutput.model_validate(
            {
                "child_nodes": [
                    {
                        "id": "tiling",
                        "label": "Tiling",
                        "summary": "Blocks computation.",
                        "sources": [
                            {
                                "local_id": 1,
                                "title": "Paper",
                                "url": "https://paper.test",
                                "publisher": "arXiv",
                            }
                        ],
                        "support_level": "strong",
                        "layer": "L2",
                    }
                ],
                "edges": [],
                "continue_signal": "LEAF",
                "branch_priority": "medium",
                "rationale": "Done.",
            }
        )
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(parsed=parsed),
                )
            ]
        )


@pytest.mark.asyncio
async def test_run_agent_pipeline_maps_live_agent_outputs() -> None:
    result = await run_agent_pipeline(
        _state(),
        client=FakeLiveClient(),
        runtime_settings=load_settings(openai_api_key="test"),
    )

    assert result["result_nodes"][0]["id"] == "tiling"
    assert result["result_nodes"][0]["parent_id"] == "mechanism"
    assert result["result_edges"][0]["type"] == "part_of"
    assert result["result_sources"][0]["url"] == "https://paper.test"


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
