from app.evidence_context import (
    build_evidence_context,
    edge_id,
    format_evidence_context_for_prompt,
)


def _nodes():
    return [
        {
            "id": "flashattention",
            "label": "FlashAttention",
            "layer": "L0",
            "summary": "FlashAttention is an efficient attention algorithm.",
            "verbose_detail": "FlashAttention reduces memory traffic with tiling.",
            "source_ids": [1],
        },
        {
            "id": "mechanism",
            "label": "Mechanism",
            "layer": "L1",
            "summary": "Mechanism covers tiling and memory-aware computation.",
            "verbose_detail": "Tiling keeps attention blocks near SRAM.",
            "source_ids": [1, 2],
        },
        {
            "id": "applications",
            "label": "Applications",
            "layer": "L1",
            "summary": "Applications include inference acceleration.",
            "source_ids": [2],
        },
    ]


def _edges():
    return [
        {
            "source": "mechanism",
            "target": "flashattention",
            "type": "part_of",
            "label": "part_of",
            "reason": "Mechanism is part of FlashAttention.",
            "source_ids": [1],
        },
        {
            "source": "applications",
            "target": "flashattention",
            "type": "part_of",
            "label": "part_of",
            "reason": "Applications is part of FlashAttention.",
            "source_ids": [2],
        },
    ]


def _sources():
    return [
        {
            "local_id": 1,
            "title": "FlashAttention paper",
            "url": "https://arxiv.org/abs/2205.14135",
            "publisher": "arXiv",
        },
        {
            "local_id": 2,
            "title": "Implementation note",
            "url": "https://example.com/impl",
            "publisher": "Example",
        },
    ]


def test_edge_id_is_stable_for_evidence_payloads():
    assert edge_id(_edges()[0]) == "mechanism->flashattention:part_of"


def test_follow_up_evidence_context_includes_scores_edges_and_citations():
    evidence = build_evidence_context(
        query="How does SRAM tiling work?",
        answer_mode="follow_up",
        nodes=_nodes(),
        edges=_edges(),
        sources=_sources(),
        node_embeddings={
            "flashattention": [0.3, 0.7],
            "mechanism": [1.0, 0.0],
            "applications": [0.0, 1.0],
        },
        query_embedding=[1.0, 0.0],
        top_k=1,
        )

    assert evidence["answer_mode"] == "follow_up"
    assert evidence["used_node_ids"][:2] == ["mechanism", "flashattention"]
    assert evidence["used_edge_ids"] == ["mechanism->flashattention:part_of"]
    assert evidence["retrieved_nodes"][0]["id"] == "mechanism"
    assert evidence["retrieved_nodes"][0]["bm25_score"] > 0
    assert evidence["retrieved_nodes"][0]["semantic_score"] == 1.0
    assert evidence["retrieved_nodes"][0]["fusion_rank"] == 1
    assert evidence["retrieved_edges"][0]["id"] == "mechanism->flashattention:part_of"
    assert {citation["kind"] for citation in evidence["citations"]} == {
        "node",
        "edge",
        "source",
    }


def test_selected_nodes_can_build_initial_evidence_context_without_embeddings():
    evidence = build_evidence_context(
        query="explain flash attention",
        answer_mode="initial",
        nodes=_nodes(),
        edges=_edges(),
        sources=_sources(),
        selected_node_ids=["flashattention", "mechanism"],
        top_k=2,
        include_neighbors=False,
    )

    assert evidence["answer_mode"] == "initial"
    assert evidence["used_node_ids"] == ["flashattention", "mechanism"]
    assert evidence["retrieved_nodes"][0]["verbose_detail"]
    assert "initial answer" in evidence["retrieved_nodes"][0]["relevance_reason"]
    assert evidence["flow"][0]["used_node_ids"] == ["flashattention", "mechanism"]


def test_selected_follow_up_nodes_are_augmented_with_top_ranked_matches():
    evidence = build_evidence_context(
        query="How does SRAM tiling work?",
        answer_mode="follow_up",
        nodes=_nodes(),
        edges=_edges(),
        sources=_sources(),
        selected_node_ids=["applications"],
        node_embeddings={
            "flashattention": [0.0, 1.0],
            "mechanism": [1.0, 0.0],
            "applications": [0.0, 0.2],
        },
        query_embedding=[1.0, 0.0],
        top_k=2,
        include_neighbors=False,
    )

    assert evidence["used_node_ids"] == ["applications", "mechanism"]
    assert evidence["retrieved_nodes"][0]["relevance_reason"].startswith("Selected from")
    assert evidence["retrieved_nodes"][1]["fusion_rank"] == 1


def test_prompt_formatter_contains_structured_evidence_json():
    evidence = build_evidence_context(
        query="explain flash attention",
        answer_mode="initial",
        nodes=_nodes(),
        edges=_edges(),
        sources=_sources(),
        selected_node_ids=["flashattention"],
        top_k=1,
        include_neighbors=False,
    )

    prompt_context = format_evidence_context_for_prompt(evidence)

    assert '"retrieved_nodes"' in prompt_context
    assert '"used_edge_ids"' in prompt_context
    assert "FlashAttention reduces memory traffic" in prompt_context
