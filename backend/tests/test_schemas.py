import pytest
from pydantic import ValidationError
from app.schemas import (
    Familiarity, SupportLevel, EdgeType, NodeLayer,
    Source, GraphNode, ResearchFinding, ResearchOutput,
    ContinueSignal, BranchPriority, ExpansionNode, ExpansionEdge, ExpansionOutput,
    LinkerMerge, LinkerAdditionalParent, LinkerOutput, GraphEdge,
    QueryAction, QueryAgentOutput, EvidenceContext,
)


def test_node_layer_values():
    assert {l.value for l in NodeLayer} == {"L0", "L1", "L2", "L3"}


def test_edge_type_values():
    assert {e.value for e in EdgeType} == {
        "part_of",
        "requires",
        "motivates",
        "explains",
        "limits",
        "applies_to",
        "compares_with",
    }


def test_continue_signal_values():
    assert {s.value for s in ContinueSignal} == {
        "EXPAND_DEEPER", "LEAF", "INSUFFICIENT_SOURCES"
    }


def test_familiarity_values():
    assert {f.value for f in Familiarity} == {
        "never_heard", "know_name", "use_it", "fairly_deep"
    }


def test_research_output_valid():
    data = {
        "findings": [
            {
                "label": "Blockwise SRAM tiling",
                "summary": "FlashAttention tiles the attention matrix to fit in SRAM.",
                "sources": [
                    {"local_id": 1, "title": "FlashAttention", "url": "https://arxiv.org/abs/2205.14135", "publisher": "arXiv"}
                ],
            }
        ]
    }
    out = ResearchOutput.model_validate(data)
    assert len(out.findings) == 1
    assert out.findings[0].label == "Blockwise SRAM tiling"


def test_branch_priority_values():
    assert {p.value for p in BranchPriority} == {"high", "medium", "low"}


def test_expansion_output_branch_priority_enum():
    data = {
        "child_nodes": [],
        "edges": [],
        "continue_signal": "LEAF",
        "branch_priority": "high",
        "rationale": "done",
    }
    out = ExpansionOutput.model_validate(data)
    assert out.branch_priority == BranchPriority.high


def test_expansion_output_invalid_branch_priority():
    with pytest.raises(ValidationError):
        ExpansionOutput.model_validate({
            "child_nodes": [],
            "edges": [],
            "continue_signal": "LEAF",
            "branch_priority": 0.9,
            "rationale": "done",
        })


def test_expansion_output_valid():
    data = {
        "child_nodes": [
            {
                "id": "sram_tiling",
                "label": "SRAM Tiling",
                "summary": "Tiles computation into SRAM blocks.",
                "sources": [],
                "support_level": "strong",
                "layer": "L2",
            }
        ],
        "edges": [
            {
                "source": "mechanism",
                "target": "sram_tiling",
                "type": "explains",
                "reason": "Core mechanism.",
                "support_level": "strong",
            }
        ],
        "continue_signal": "EXPAND_DEEPER",
        "branch_priority": "high",
        "rationale": "Rich subtopic.",
    }
    out = ExpansionOutput.model_validate(data)
    assert out.continue_signal == ContinueSignal.EXPAND_DEEPER
    assert out.branch_priority == BranchPriority.high


def test_expansion_node_accepts_verbose_detail():
    node = ExpansionNode.model_validate({
        "id": "sram_tiling",
        "label": "SRAM Tiling",
        "summary": "Tiles computation into SRAM blocks.",
        "verbose_detail": "Detailed explanation of the SRAM tiling mechanism.",
        "sources": [],
        "support_level": "strong",
        "layer": "L2",
    })

    assert node.verbose_detail == "Detailed explanation of the SRAM tiling mechanism."


def test_graph_node_accepts_verbose_detail():
    node = GraphNode.model_validate({
        "id": "mechanism",
        "label": "Mechanism",
        "layer": "L1",
        "summary": "How it works.",
        "verbose_detail": "Detailed mechanism explanation.",
        "source_ids": [],
        "support_level": "strong",
    })

    assert node.verbose_detail == "Detailed mechanism explanation."


def test_expansion_edge_accepts_source_ids():
    edge = ExpansionEdge.model_validate({
        "source": "tiling",
        "target": "online_softmax",
        "type": "explains",
        "reason": "The research findings cite this relationship.",
        "support_level": "strong",
        "source_ids": [1],
    })

    assert edge.source_ids == [1]


def test_graph_edge_accepts_source_ids():
    edge = GraphEdge.model_validate({
        "source": "tiling",
        "target": "online_softmax",
        "type": "explains",
        "label": "explains",
        "reason": "The paper connects tiled SRAM blocks to online softmax.",
        "support_level": "strong",
        "source_ids": [2, 3],
    })

    assert edge.source_ids == [2, 3]


def test_graph_edge_defaults_source_ids_to_empty_list():
    edge = GraphEdge.model_validate({
        "source": "tiling",
        "target": "online_softmax",
        "type": "explains",
        "label": "explains",
        "reason": "The relationship is generated without direct evidence.",
        "support_level": "moderate",
    })

    assert edge.source_ids == []


def test_linker_output_valid():
    out = LinkerOutput.model_validate({"merges": [], "additional_parents": []})
    assert out.merges == []


def test_query_agent_output_action_values():
    assert {a.value for a in QueryAction} == {"answered", "expand", "clarify"}


def test_query_agent_output_valid():
    out = QueryAgentOutput.model_validate({
        "action": "answered",
        "target_node_id": None,
        "rationale": "Found in Mechanism node.",
    })
    assert out.action == QueryAction.answered


def test_evidence_context_schema_accepts_full_contract():
    context = EvidenceContext.model_validate({
        "query": "How does tiling work?",
        "answer_mode": "follow_up",
        "retrieved_nodes": [
            {
                "id": "mechanism",
                "label": "Mechanism",
                "summary": "Uses tiling.",
                "verbose_detail": "Tiling keeps blocks near SRAM.",
                "layer": "L1",
                "source_ids": [1],
                "bm25_score": 0.42,
                "semantic_score": 0.88,
                "fusion_rank": 1,
                "relevance_reason": "Ranked by graph retrieval.",
            }
        ],
        "retrieved_edges": [
            {
                "id": "mechanism->flashattention:part_of",
                "source": "mechanism",
                "target": "flashattention",
                "type": "part_of",
                "label": "part_of",
                "reason": "Mechanism is part of FlashAttention.",
                "source_ids": [1],
            }
        ],
        "citations": [
            {
                "id": "node_1",
                "kind": "node",
                "node_id": "mechanism",
                "label": "Mechanism",
                "snippet": "Uses tiling.",
            }
        ],
        "flow": [
            {
                "step": "Retrieved graph nodes using BM25 and semantic search.",
                "used_node_ids": ["mechanism"],
                "used_edge_ids": [],
            }
        ],
        "used_node_ids": ["mechanism"],
        "used_edge_ids": ["mechanism->flashattention:part_of"],
    })

    assert context.answer_mode == "follow_up"
    assert context.retrieved_nodes[0].fusion_rank == 1


def test_flat_schemas_removed():
    import app.schemas as s
    assert not hasattr(s, "AgentOutput")
    assert not hasattr(s, "AgentNode")
    assert not hasattr(s, "AgentName")
    assert not hasattr(s, "AgentStatus")
    assert not hasattr(s, "NodeType")
