from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable
from typing import Literal

from app.schemas import (
    EvidenceCitation,
    EvidenceContext,
    EvidenceFlowStep,
    EvidenceRetrievedEdge,
    EvidenceRetrievedNode,
)


AnswerMode = Literal["initial", "follow_up"]


def edge_id(edge: dict) -> str:
    return f"{edge.get('source')}->{edge.get('target')}:{edge.get('type')}"


def build_evidence_context(
    *,
    query: str,
    answer_mode: AnswerMode,
    nodes: list[dict],
    edges: list[dict],
    sources: list[dict],
    node_embeddings: dict[str, list[float]] | None = None,
    query_embedding: list[float] | None = None,
    top_k: int = 5,
    neighbor_limit: int = 5,
    selected_node_ids: list[str] | None = None,
    include_neighbors: bool = True,
) -> dict:
    node_by_id = {node["id"]: node for node in nodes if node.get("id")}
    source_by_id = _source_lookup(sources, nodes)
    bm25_scores = _bm25_scores(query, nodes)
    semantic_scores = _semantic_scores(
        nodes,
        node_embeddings or {},
        query_embedding,
    )
    bm25_ranking = _rank_nodes(nodes, bm25_scores)
    semantic_ranking = _rank_nodes(nodes, semantic_scores)
    fused_ranking = _rrf_fuse(bm25_ranking, semantic_ranking)
    fusion_rank_by_id = {
        node_id: rank for rank, node_id in enumerate(fused_ranking, start=1)
    }

    selected_ids = _unique_ids(
        node_id for node_id in selected_node_ids or [] if node_id in node_by_id
    )
    selected_id_set = set(selected_ids)
    if selected_node_ids is not None:
        top_ids = _unique_ids(
            [
                *selected_ids,
                *(node_id for node_id in fused_ranking if node_id in node_by_id),
            ]
        )[:top_k]
    else:
        top_ids = [node_id for node_id in fused_ranking if node_id in node_by_id][:top_k]
    if not top_ids and nodes:
        top_ids = [node["id"] for node in nodes if node.get("id")][:top_k]

    top_id_set = set(top_ids)
    neighbor_ids = _neighbor_ids(
        edges,
        node_by_id,
        top_id_set,
        limit=neighbor_limit,
    ) if include_neighbors else []
    used_node_ids = _unique_ids([*top_ids, *neighbor_ids])
    used_node_id_set = set(used_node_ids)
    retrieved_edges = _connecting_edges(edges, used_node_id_set, top_id_set)
    used_edge_ids = [edge_id(edge) for edge in retrieved_edges]

    evidence = EvidenceContext(
        query=query,
        answer_mode=answer_mode,
        retrieved_nodes=[
            _retrieved_node(
                node_by_id[node_id],
                answer_mode=answer_mode,
                bm25_score=bm25_scores.get(node_id, 0.0),
                semantic_score=semantic_scores.get(node_id, 0.0),
                fusion_rank=fusion_rank_by_id.get(node_id),
                is_neighbor=node_id not in top_id_set,
                is_selected=node_id in selected_id_set,
            )
            for node_id in used_node_ids
            if node_id in node_by_id
        ],
        retrieved_edges=[_retrieved_edge(edge) for edge in retrieved_edges],
        citations=_citations(
            used_node_ids=used_node_ids,
            retrieved_edges=retrieved_edges,
            node_by_id=node_by_id,
            source_by_id=source_by_id,
        ),
        flow=_flow_steps(
            answer_mode=answer_mode,
            top_ids=top_ids,
            neighbor_ids=neighbor_ids,
            used_node_ids=used_node_ids,
            used_edge_ids=used_edge_ids,
        ),
        used_node_ids=used_node_ids,
        used_edge_ids=used_edge_ids,
    )
    return evidence.model_dump(mode="json")


def format_evidence_context_for_prompt(evidence_context: dict) -> str:
    return json.dumps(evidence_context, indent=2, sort_keys=True)


def nodes_from_evidence(nodes: list[dict], evidence_context: dict) -> list[dict]:
    node_by_id = {node.get("id"): node for node in nodes}
    return [
        node_by_id[node_id]
        for node_id in evidence_context.get("used_node_ids", [])
        if node_id in node_by_id
    ]


def _tokenize(text: str) -> list[str]:
    return [
        token
        for token in re.split(r"[^a-z0-9]+", text.lower())
        if len(token) > 1
    ]


def _node_text(node: dict) -> str:
    return " ".join(
        str(part or "")
        for part in (
            node.get("label"),
            node.get("summary"),
            node.get("verbose_detail"),
        )
    )


def _bm25_scores(query: str, nodes: list[dict]) -> dict[str, float]:
    node_ids = [node["id"] for node in nodes if node.get("id")]
    if not node_ids:
        return {}

    corpus = [_tokenize(_node_text(node)) for node in nodes if node.get("id")]
    query_tokens = _tokenize(query)
    if not query_tokens or not any(corpus):
        return {node_id: 0.0 for node_id in node_ids}

    from rank_bm25 import BM25Okapi

    bm25 = BM25Okapi(corpus)
    raw_scores = bm25.get_scores(query_tokens)
    return {
        node_id: round(float(raw_scores[index]), 6)
        for index, node_id in enumerate(node_ids)
    }


def _semantic_scores(
    nodes: list[dict],
    node_embeddings: dict[str, list[float]],
    query_embedding: list[float] | None,
) -> dict[str, float]:
    if not query_embedding:
        return {node["id"]: 0.0 for node in nodes if node.get("id")}
    return {
        node["id"]: round(_cosine_sim(query_embedding, node_embeddings.get(node["id"], [])), 6)
        for node in nodes
        if node.get("id")
    }


def _cosine_sim(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _rank_nodes(nodes: list[dict], scores: dict[str, float]) -> list[str]:
    return [
        node["id"]
        for node in sorted(
            (node for node in nodes if node.get("id")),
            key=lambda node: scores.get(node["id"], 0.0),
            reverse=True,
        )
    ]


def _rrf_fuse(ranking_a: list[str], ranking_b: list[str], k: int = 60) -> list[str]:
    scores: dict[str, float] = {}
    for rank, node_id in enumerate(ranking_a):
        scores[node_id] = scores.get(node_id, 0.0) + 1.0 / (k + rank + 1)
    for rank, node_id in enumerate(ranking_b):
        scores[node_id] = scores.get(node_id, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.keys(), key=lambda node_id: scores[node_id], reverse=True)


def _neighbor_ids(
    edges: list[dict],
    node_by_id: dict[str, dict],
    top_id_set: set[str],
    *,
    limit: int,
) -> list[str]:
    neighbors: list[str] = []
    for edge in edges:
        source = edge.get("source")
        target = edge.get("target")
        if source in top_id_set and target in node_by_id and target not in top_id_set:
            neighbors.append(target)
        elif target in top_id_set and source in node_by_id and source not in top_id_set:
            neighbors.append(source)
        if len(_unique_ids(neighbors)) >= limit:
            break
    return _unique_ids(neighbors)[:limit]


def _connecting_edges(
    edges: list[dict],
    used_node_id_set: set[str],
    top_id_set: set[str],
) -> list[dict]:
    result: list[dict] = []
    seen_edge_ids: set[str] = set()
    for edge in edges:
        source = edge.get("source")
        target = edge.get("target")
        if source not in used_node_id_set or target not in used_node_id_set:
            continue
        if source not in top_id_set and target not in top_id_set:
            continue
        identifier = edge_id(edge)
        if identifier in seen_edge_ids:
            continue
        seen_edge_ids.add(identifier)
        result.append(edge)
    return result


def _retrieved_node(
    node: dict,
    *,
    answer_mode: AnswerMode,
    bm25_score: float,
    semantic_score: float,
    fusion_rank: int | None,
    is_neighbor: bool,
    is_selected: bool,
) -> EvidenceRetrievedNode:
    if is_neighbor:
        relevance_reason = "Included as a one-hop neighbor connected to retrieved graph evidence."
    elif answer_mode == "initial":
        relevance_reason = "Selected as graph evidence for the initial answer after graph generation."
    elif is_selected:
        relevance_reason = "Selected from the current graph focus and kept alongside top BM25 and semantic matches."
    else:
        relevance_reason = "Ranked by BM25 and semantic similarity for this follow-up query."

    return EvidenceRetrievedNode(
        id=node["id"],
        label=str(node.get("label") or node["id"]),
        summary=str(node.get("summary") or ""),
        verbose_detail=str(node.get("verbose_detail") or node.get("summary") or ""),
        layer=str(node.get("layer") or ""),
        source_ids=_source_ids_from_node(node),
        bm25_score=bm25_score,
        semantic_score=semantic_score,
        fusion_rank=fusion_rank,
        relevance_reason=relevance_reason,
    )


def _retrieved_edge(edge: dict) -> EvidenceRetrievedEdge:
    return EvidenceRetrievedEdge(
        id=edge_id(edge),
        source=str(edge.get("source") or ""),
        target=str(edge.get("target") or ""),
        type=str(edge.get("type") or ""),
        label=edge.get("label"),
        reason=edge.get("reason"),
        source_ids=_int_ids(edge.get("source_ids", [])),
    )


def _citations(
    *,
    used_node_ids: list[str],
    retrieved_edges: list[dict],
    node_by_id: dict[str, dict],
    source_by_id: dict[int, dict],
) -> list[EvidenceCitation]:
    citations: list[EvidenceCitation] = []
    for index, node_id in enumerate(used_node_ids, start=1):
        node = node_by_id[node_id]
        citations.append(
            EvidenceCitation(
                id=f"node_{index}",
                kind="node",
                node_id=node_id,
                label=str(node.get("label") or node_id),
                snippet=_snippet(node.get("verbose_detail") or node.get("summary") or ""),
            )
        )

    for index, edge in enumerate(retrieved_edges, start=1):
        identifier = edge_id(edge)
        citations.append(
            EvidenceCitation(
                id=f"edge_{index}",
                kind="edge",
                edge_id=identifier,
                label=f"{edge.get('source')} -> {edge.get('target')} ({edge.get('type')})",
                snippet=_snippet(edge.get("reason") or edge.get("label") or ""),
            )
        )

    source_ids = _source_ids_for_used_evidence(used_node_ids, retrieved_edges, node_by_id)
    for index, source_id in enumerate(source_ids, start=1):
        source = source_by_id.get(source_id)
        if not source:
            continue
        citations.append(
            EvidenceCitation(
                id=f"source_{index}",
                kind="source",
                source_id=source_id,
                label=str(source.get("title") or f"Source {source_id}"),
                snippet=_snippet(
                    " ".join(
                        str(part or "")
                        for part in (source.get("publisher"), source.get("url"))
                    )
                ),
            )
        )
    return citations


def _flow_steps(
    *,
    answer_mode: AnswerMode,
    top_ids: list[str],
    neighbor_ids: list[str],
    used_node_ids: list[str],
    used_edge_ids: list[str],
) -> list[EvidenceFlowStep]:
    first_step = (
        "Selected graph evidence after the initial graph was generated."
        if answer_mode == "initial"
        else "Retrieved graph nodes using BM25 and semantic search."
    )
    return [
        EvidenceFlowStep(step=first_step, used_node_ids=top_ids, used_edge_ids=[]),
        EvidenceFlowStep(
            step="Included one-hop neighbors and connecting graph edges.",
            used_node_ids=neighbor_ids,
            used_edge_ids=used_edge_ids,
        ),
        EvidenceFlowStep(
            step="Built citations from retrieved nodes, edges, and source metadata.",
            used_node_ids=used_node_ids,
            used_edge_ids=used_edge_ids,
        ),
    ]


def _source_lookup(sources: list[dict], nodes: list[dict]) -> dict[int, dict]:
    result: dict[int, dict] = {}
    for source in sources:
        source_id = source.get("local_id")
        if isinstance(source_id, int):
            result[source_id] = source
    for node in nodes:
        for source in node.get("sources", []):
            source_id = source.get("local_id")
            if isinstance(source_id, int) and source_id not in result:
                result[source_id] = source
    return result


def _source_ids_for_used_evidence(
    used_node_ids: list[str],
    retrieved_edges: list[dict],
    node_by_id: dict[str, dict],
) -> list[int]:
    source_ids: list[int] = []
    for node_id in used_node_ids:
        source_ids.extend(_source_ids_from_node(node_by_id[node_id]))
    for edge in retrieved_edges:
        source_ids.extend(_int_ids(edge.get("source_ids", [])))
    return _unique_ints(source_ids)


def _source_ids_from_node(node: dict) -> list[int]:
    source_ids = _int_ids(node.get("source_ids", []))
    source_ids.extend(
        source.get("local_id")
        for source in node.get("sources", [])
        if isinstance(source.get("local_id"), int)
    )
    return _unique_ints(source_ids)


def _int_ids(values: Iterable[object]) -> list[int]:
    return [value for value in values if isinstance(value, int)]


def _unique_ids(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def _unique_ints(values: Iterable[int]) -> list[int]:
    seen: set[int] = set()
    result: list[int] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def _snippet(text: object, limit: int = 220) -> str:
    normalized = " ".join(str(text or "").split())
    if len(normalized) <= limit:
        return normalized
    return f"{normalized[: limit - 3].rstrip()}..."
