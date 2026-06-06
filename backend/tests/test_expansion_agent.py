from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.agents.expansion import expansion_node
from app.config import load_settings
from app.schemas import ExpansionOutput


class FakeCompletions:
    def __init__(self, parsed: ExpansionOutput) -> None:
        self.parsed = parsed
        self.calls = []

    async def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(parsed=self.parsed),
                )
            ]
        )


class FakeExpansionClient:
    def __init__(self, parsed: ExpansionOutput) -> None:
        self.beta = SimpleNamespace(
            chat=SimpleNamespace(
                completions=FakeCompletions(parsed),
            )
        )


@pytest.mark.asyncio
async def test_expansion_node_trims_children_and_filters_parent_edges() -> None:
    output = ExpansionOutput.model_validate(
        {
            "child_nodes": [
                _node("a", "A"),
                _node("b", "B"),
                _node("c", "C"),
            ],
            "edges": [
                {
                    "source": "a",
                    "target": "b",
                    "type": "compares_with",
                    "reason": "Sibling relation.",
                    "support_level": "moderate",
                },
                {
                    "source": "a",
                    "target": "mechanism",
                    "type": "explains",
                    "reason": "Parent relation should be filtered.",
                    "support_level": "weak",
                },
            ],
            "continue_signal": "EXPAND_DEEPER",
            "branch_priority": "high",
            "rationale": "Rich branch.",
        }
    )
    settings = load_settings(openai_api_key="test", max_children_l2=2)

    result = await expansion_node(
        _state(),
        client=FakeExpansionClient(output),
        runtime_settings=settings,
    )

    expansion = result["expansion"]
    assert [node["id"] for node in expansion["child_nodes"]] == ["a", "b"]
    assert len(expansion["edges"]) == 1
    assert expansion["edges"][0]["type"] == "compares_with"


def _node(node_id: str, label: str) -> dict:
    return {
        "id": node_id,
        "label": label,
        "summary": f"{label} summary.",
        "sources": [],
        "support_level": "moderate",
        "layer": "L2",
    }


def _state() -> dict:
    return {
        "concept": "FlashAttention",
        "parent_id": "mechanism",
        "parent_label": "Mechanism",
        "parent_summary": "How it works.",
        "parent_edge_type": "explains",
        "layer": "L2",
        "findings": [
            {
                "label": "Finding",
                "summary": "Useful finding.",
                "sources": [],
            }
        ],
        "expansion": None,
        "result_nodes": [],
        "result_edges": [],
        "result_sources": [],
    }
