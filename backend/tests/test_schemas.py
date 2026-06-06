from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import (
    BranchPriority,
    ContinueSignal,
    EdgeType,
    ExpansionOutput,
    Familiarity,
    QueryAction,
    QueryAgentOutput,
    ResearchOutput,
)


def test_enum_contracts() -> None:
    assert {item.value for item in Familiarity} == {
        "never_heard",
        "know_name",
        "use_it",
        "fairly_deep",
    }
    assert {item.value for item in EdgeType} >= {
        "requires",
        "motivates",
        "explains",
        "limits",
        "applies_to",
        "compares_with",
        "part_of",
    }
    assert {item.value for item in QueryAction} == {"answered", "expand", "clarify"}


def test_research_output_validates_sources() -> None:
    output = ResearchOutput.model_validate(
        {
            "findings": [
                {
                    "label": "Blockwise tiling",
                    "summary": "The algorithm tiles attention computation.",
                    "sources": [
                        {
                            "local_id": 1,
                            "title": "FlashAttention",
                            "url": "https://arxiv.org/abs/2205.14135",
                            "publisher": "arXiv",
                        }
                    ],
                }
            ]
        }
    )

    assert output.findings[0].sources[0].local_id == 1


def test_expansion_output_rejects_duplicate_child_ids() -> None:
    payload = {
        "child_nodes": [
            {
                "id": "online_softmax",
                "label": "Online softmax",
                "summary": "A streaming softmax update.",
                "sources": [],
                "support_level": "strong",
                "layer": "L2",
            },
            {
                "id": "online_softmax",
                "label": "Online softmax duplicate",
                "summary": "Duplicate id.",
                "sources": [],
                "support_level": "weak",
                "layer": "L2",
            },
        ],
        "edges": [],
        "continue_signal": "EXPAND_DEEPER",
        "branch_priority": "high",
        "rationale": "Rich area.",
    }

    with pytest.raises(ValidationError):
        ExpansionOutput.model_validate(payload)


def test_expansion_output_contract() -> None:
    output = ExpansionOutput.model_validate(
        {
            "child_nodes": [],
            "edges": [],
            "continue_signal": "LEAF",
            "branch_priority": "low",
            "rationale": "No useful expansion remains.",
        }
    )

    assert output.continue_signal == ContinueSignal.LEAF
    assert output.branch_priority == BranchPriority.low


def test_query_agent_output_contract() -> None:
    output = QueryAgentOutput.model_validate(
        {
            "action": "answered",
            "target_node_id": None,
            "rationale": "The graph contains enough context.",
        }
    )

    assert output.action == QueryAction.answered
