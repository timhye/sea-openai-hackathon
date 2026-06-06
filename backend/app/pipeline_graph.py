from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.schemas import EdgeType, SupportLevel
from app.state import PipelineState


def map_results_node(state: PipelineState) -> dict[str, list[dict[str, Any]]]:
    """Map one expansion result into graph nodes, edges, and sources."""
    expansion = state.get("expansion")
    if not expansion or not expansion.get("child_nodes"):
        return {"result_nodes": [], "result_edges": [], "result_sources": []}

    parent_id = state["parent_id"]
    parent_label = state.get("parent_label", parent_id)
    layer = state["layer"]
    child_nodes = [deepcopy(node) for node in expansion.get("child_nodes", [])]
    known_ids = {parent_id, *(node["id"] for node in child_nodes)}

    result_nodes = [
        _stamp_child_node(node, state, expansion)
        for node in child_nodes
    ]
    result_sources = _collect_sources(result_nodes)
    hierarchy_edges = [
        _build_hierarchy_edge(node, parent_id, parent_label)
        for node in result_nodes
    ]
    semantic_edges = [
        edge
        for edge in (
            _normalize_semantic_edge(edge, known_ids)
            for edge in expansion.get("edges", [])
        )
        if edge is not None
    ]

    return {
        "result_nodes": result_nodes,
        "result_edges": _dedupe_edges([*hierarchy_edges, *semantic_edges]),
        "result_sources": result_sources,
    }


def _stamp_child_node(
    node: dict[str, Any],
    state: PipelineState,
    expansion: dict[str, Any],
) -> dict[str, Any]:
    sources = [dict(source) for source in node.get("sources", [])]
    return {
        **node,
        "layer": state["layer"],
        "parent_id": state["parent_id"],
        "edge_type": state.get("parent_edge_type", EdgeType.part_of.value),
        "branch_priority": expansion.get("branch_priority", "low"),
        "continue_signal": expansion.get("continue_signal", "LEAF"),
        "sources": sources,
        "source_ids": _source_ids_from_sources(sources),
    }


def _build_hierarchy_edge(
    node: dict[str, Any],
    parent_id: str,
    parent_label: str,
) -> dict[str, Any]:
    label = node.get("label", node["id"])
    return {
        "source": node["id"],
        "target": parent_id,
        "type": EdgeType.part_of.value,
        "label": EdgeType.part_of.value,
        "reason": f"{label} is part of {parent_label}.",
        "support_level": node.get("support_level", SupportLevel.moderate.value),
        "source_ids": list(node.get("source_ids", [])),
    }


def _normalize_semantic_edge(
    edge: dict[str, Any],
    known_ids: set[str],
) -> dict[str, Any] | None:
    source = edge.get("source")
    target = edge.get("target")
    edge_type = edge.get("type")
    if not source or not target or not edge_type:
        return None
    if source == target or source not in known_ids or target not in known_ids:
        return None

    source_ids = list(edge.get("source_ids", []))
    if not source_ids:
        source_ids = _source_ids_from_sources(edge.get("sources", []))

    return {
        "source": source,
        "target": target,
        "type": edge_type,
        "label": edge.get("label", edge_type),
        "reason": edge.get("reason", ""),
        "support_level": edge.get("support_level", SupportLevel.moderate.value),
        "source_ids": source_ids,
    }


def _collect_sources(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for node in nodes:
        for source in node.get("sources", []):
            key = (int(source.get("local_id", 0)), str(source.get("url", "")))
            if key in seen:
                continue
            seen.add(key)
            sources.append(dict(source))
    return sources


def _source_ids_from_sources(sources: list[dict[str, Any]]) -> list[int]:
    ids = {
        int(source["local_id"])
        for source in sources
        if source.get("local_id") is not None
    }
    return sorted(ids)


def _dedupe_edges(edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for edge in edges:
        key = (edge["source"], edge["target"], edge["type"])
        if key in seen:
            continue
        seen.add(key)
        result.append(edge)
    return result
