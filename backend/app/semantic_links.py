from __future__ import annotations

import math
import logging
from dataclasses import dataclass

from app.agents.base import get_client, load_prompt
from app.config import settings
from app.schemas import EdgeType, SemanticLinkOutput
from app.state import MainState


_SEMANTIC_EDGE_TYPES = {
    EdgeType.requires.value,
    EdgeType.motivates.value,
    EdgeType.explains.value,
    EdgeType.limits.value,
    EdgeType.applies_to.value,
    EdgeType.compares_with.value,
}

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SemanticLinkCandidate:
    source_id: str
    target_id: str
    similarity: float


def _cosine_sim(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _unordered_pair(a: str, b: str) -> frozenset[str]:
    return frozenset((a, b))


def _is_cross_context(left: dict, right: dict) -> bool:
    if left.get("layer") != right.get("layer"):
        return True
    left_parent = left.get("parent_id")
    right_parent = right.get("parent_id")
    return bool(left_parent and right_parent and left_parent != right_parent)


def select_semantic_link_candidates(
    nodes: list[dict],
    embeddings: dict[str, list[float]],
    existing_edges: list[dict],
    *,
    max_candidates: int,
    per_node_limit: int,
    min_similarity: float,
) -> list[SemanticLinkCandidate]:
    node_by_id = {node["id"]: node for node in nodes if node.get("id") in embeddings}
    existing_pairs = {
        _unordered_pair(edge.get("source"), edge.get("target"))
        for edge in existing_edges
        if edge.get("source") and edge.get("target")
    }

    scored: list[SemanticLinkCandidate] = []
    ids = sorted(node_by_id)
    for index, source_id in enumerate(ids):
        for target_id in ids[index + 1:]:
            if _unordered_pair(source_id, target_id) in existing_pairs:
                continue
            source = node_by_id[source_id]
            target = node_by_id[target_id]
            if not _is_cross_context(source, target):
                continue
            similarity = _cosine_sim(embeddings[source_id], embeddings[target_id])
            if similarity < min_similarity:
                continue
            scored.append(SemanticLinkCandidate(source_id, target_id, similarity))

    scored.sort(key=lambda candidate: candidate.similarity, reverse=True)
    result: list[SemanticLinkCandidate] = []
    node_counts: dict[str, int] = {}
    for candidate in scored:
        if len(result) >= max_candidates:
            break
        if node_counts.get(candidate.source_id, 0) >= per_node_limit:
            continue
        if node_counts.get(candidate.target_id, 0) >= per_node_limit:
            continue
        result.append(candidate)
        node_counts[candidate.source_id] = node_counts.get(candidate.source_id, 0) + 1
        node_counts[candidate.target_id] = node_counts.get(candidate.target_id, 0) + 1
    return result


def _node_source_ids(node: dict) -> set[int]:
    ids = {source_id for source_id in node.get("source_ids", []) if isinstance(source_id, int)}
    for source in node.get("sources", []):
        source_id = source.get("local_id")
        if isinstance(source_id, int):
            ids.add(source_id)
    return ids


def _fallback_source_ids(source: dict, target: dict) -> list[int]:
    shared = _node_source_ids(source) & _node_source_ids(target)
    if shared:
        return sorted(shared)
    return sorted(_node_source_ids(source) | _node_source_ids(target))[:3]


def _candidate_context(candidates: list[SemanticLinkCandidate], node_by_id: dict[str, dict]) -> str:
    lines = []
    for candidate in candidates:
        source = node_by_id[candidate.source_id]
        target = node_by_id[candidate.target_id]
        lines.append(
            "\n".join([
                f"Candidate: {candidate.source_id} -> {candidate.target_id}",
                f"Similarity: {candidate.similarity:.3f}",
                f"Source node: {source.get('label', candidate.source_id)} ({source.get('layer')})",
                f"Source summary: {source.get('summary', '')}",
                f"Target node: {target.get('label', candidate.target_id)} ({target.get('layer')})",
                f"Target summary: {target.get('summary', '')}",
            ])
        )
    return "\n\n".join(lines)


async def semantic_link_node(state: MainState) -> dict:
    nodes = state.get("nodes", [])
    embeddings = state.get("node_embeddings", {})
    candidates = select_semantic_link_candidates(
        nodes,
        embeddings,
        state.get("edges", []),
        max_candidates=settings.semantic_link_max_candidates,
        per_node_limit=settings.semantic_link_per_node_limit,
        min_similarity=settings.semantic_link_min_similarity,
    )
    if not candidates:
        return {}

    node_by_id = {node["id"]: node for node in nodes}
    client = get_client()
    try:
        resp = await client.beta.chat.completions.parse(
            model=settings.cheap_model,
            messages=[
                {"role": "system", "content": load_prompt("semantic_links", "v1")},
                {"role": "user", "content": _candidate_context(candidates, node_by_id)},
            ],
            response_format=SemanticLinkOutput,
        )
    except Exception as exc:
        _logger.error("semantic_link_node LLM call failed (model=%s): %s", settings.cheap_model, exc)
        return {}
    if not resp.choices or not isinstance(resp.choices[0].message.parsed, SemanticLinkOutput):
        return {}

    candidate_pairs = {_unordered_pair(c.source_id, c.target_id) for c in candidates}
    existing_pairs = {
        _unordered_pair(edge.get("source"), edge.get("target"))
        for edge in state.get("edges", [])
        if edge.get("source") and edge.get("target")
    }
    edges: list[dict] = []
    for decision in resp.choices[0].message.parsed.links:
        edge_type = decision.type.value if isinstance(decision.type, EdgeType) else decision.type
        if edge_type == "none" or edge_type not in _SEMANTIC_EDGE_TYPES:
            continue
        if decision.support_level.value == "weak":
            continue
        if decision.source not in node_by_id or decision.target not in node_by_id:
            continue
        pair = _unordered_pair(decision.source, decision.target)
        if pair not in candidate_pairs or pair in existing_pairs:
            continue
        source_ids = [
            source_id for source_id in decision.source_ids
            if isinstance(source_id, int)
        ] or _fallback_source_ids(node_by_id[decision.source], node_by_id[decision.target])
        edges.append({
            "source": decision.source,
            "target": decision.target,
            "type": edge_type,
            "label": edge_type,
            "reason": decision.reason,
            "support_level": decision.support_level.value,
            "source_ids": source_ids,
        })
        existing_pairs.add(pair)
        if len(edges) >= settings.semantic_link_max_edges:
            break

    return {"edges": edges} if edges else {}
