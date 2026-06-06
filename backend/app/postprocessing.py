from __future__ import annotations

import re
from typing import Any

from app.graph_builder import edge_type_for_anchor
from app.schemas import EdgeType, SupportLevel


_SUPPORT_RANK = {
    SupportLevel.strong.value: 3,
    SupportLevel.moderate.value: 2,
    SupportLevel.weak.value: 1,
}


def normalize_label(label: str) -> str:
    """Normalize a label for conservative exact deduplication."""
    return re.sub(r"[^a-z0-9]+", " ", label.lower()).strip()


def collapse_citations(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate citations by URL and renumber from one."""
    by_url: dict[str, dict[str, Any]] = {}
    for source in sources:
        url = _normalize_url(source.get("url", ""))
        if not url or url in by_url:
            continue
        by_url[url] = {**source, "url": source.get("url", "")}

    collapsed = list(by_url.values())
    for index, source in enumerate(collapsed, start=1):
        source["local_id"] = index
    return collapsed


def dedup_nodes(
    nodes: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Merge exact normalized-label duplicates and return removed id mapping."""
    kept_by_label: dict[str, dict[str, Any]] = {}
    result: list[dict[str, Any]] = []
    id_map: dict[str, str] = {}

    for raw_node in nodes:
        node = _copy_node(raw_node)
        key = normalize_label(node.get("label", ""))
        if not key or key not in kept_by_label:
            kept_by_label[key] = node
            result.append(node)
            continue

        kept = kept_by_label[key]
        id_map[node["id"]] = kept["id"]
        kept["sources"] = _merge_sources(kept.get("sources", []), node.get("sources", []))
        kept["source_ids"] = sorted(
            set(kept.get("source_ids", [])) | set(node.get("source_ids", []))
        )
        kept["support_level"] = _stronger_support(
            kept.get("support_level", SupportLevel.weak.value),
            node.get("support_level", SupportLevel.weak.value),
        )

    return result, id_map


def insert_target_edges(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Ensure each L1 anchor has a direct semantic edge to the L0 target."""
    target = next((node for node in nodes if node.get("layer") == "L0"), None)
    if target is None:
        return list(edges)

    result = [dict(edge) for edge in edges]
    existing = {
        (edge.get("source"), edge.get("target"))
        for edge in result
    }
    for node in nodes:
        if node.get("layer") != "L1":
            continue
        pair = (node["id"], target["id"])
        if pair in existing:
            continue
        edge_type = str(node.get("edge_type") or edge_type_for_anchor(node["id"]))
        result.append(
            {
                "source": node["id"],
                "target": target["id"],
                "type": edge_type,
                "label": edge_type,
                "reason": f"{node['label']} {edge_type} {target['label']}.",
                "support_level": SupportLevel.strong.value,
                "source_ids": [],
            }
        )
        existing.add(pair)
    return result


def postprocess_graph(state: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Return canonical nodes, edges, and sources for a graph state."""
    raw_nodes = [_copy_node(node) for node in state.get("nodes", [])]
    raw_edges = [dict(edge) for edge in state.get("edges", [])]
    all_sources = _collect_all_sources(state.get("sources", []), raw_nodes, raw_edges)
    sources = collapse_citations(all_sources)
    url_to_id = {_normalize_url(source["url"]): source["local_id"] for source in sources}

    nodes, id_map = dedup_nodes(raw_nodes)
    nodes = [_renumber_node_sources(node, url_to_id) for node in nodes]
    kept_ids = {node["id"] for node in nodes}
    remapped_edges = _remap_edges(raw_edges, id_map, kept_ids, url_to_id)
    edges = insert_target_edges(nodes, remapped_edges)

    return {
        "nodes": nodes,
        "edges": edges,
        "sources": sources,
    }


def _copy_node(node: dict[str, Any]) -> dict[str, Any]:
    copied = dict(node)
    copied["sources"] = [dict(source) for source in copied.get("sources", [])]
    copied["source_ids"] = list(copied.get("source_ids", []))
    return copied


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def _merge_sources(
    first: list[dict[str, Any]],
    second: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for source in [*first, *second]:
        url = _normalize_url(source.get("url", ""))
        if not url or url in seen:
            continue
        seen.add(url)
        merged.append(dict(source))
    return merged


def _stronger_support(first: str, second: str) -> str:
    if _SUPPORT_RANK.get(second, 0) > _SUPPORT_RANK.get(first, 0):
        return second
    return first


def _collect_all_sources(
    state_sources: list[dict[str, Any]],
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    sources = [dict(source) for source in state_sources]
    for node in nodes:
        sources.extend(dict(source) for source in node.get("sources", []))
    for edge in edges:
        sources.extend(dict(source) for source in edge.get("sources", []))
    return sources


def _renumber_node_sources(
    node: dict[str, Any],
    url_to_id: dict[str, int],
) -> dict[str, Any]:
    sources: list[dict[str, Any]] = []
    ids: set[int] = set()
    for source in node.get("sources", []):
        source_id = url_to_id.get(_normalize_url(source.get("url", "")))
        if source_id is None:
            continue
        ids.add(source_id)
        sources.append({**source, "local_id": source_id})

    return {
        **node,
        "sources": _merge_sources(sources, []),
        "source_ids": sorted(ids),
    }


def _remap_edges(
    edges: list[dict[str, Any]],
    id_map: dict[str, str],
    kept_ids: set[str],
    url_to_id: dict[str, int],
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for edge in edges:
        source = id_map.get(edge.get("source"), edge.get("source"))
        target = id_map.get(edge.get("target"), edge.get("target"))
        edge_type = edge.get("type", EdgeType.compares_with.value)
        if source not in kept_ids or target not in kept_ids or source == target:
            continue

        key = (source, target, edge_type)
        if key in seen:
            continue
        seen.add(key)
        result.append(
            {
                **edge,
                "source": source,
                "target": target,
                "type": edge_type,
                "label": edge.get("label", edge_type),
                "source_ids": _renumber_edge_source_ids(edge, url_to_id),
            }
        )
    return result


def _renumber_edge_source_ids(
    edge: dict[str, Any],
    url_to_id: dict[str, int],
) -> list[int]:
    ids = {
        url_to_id[_normalize_url(source.get("url", ""))]
        for source in edge.get("sources", [])
        if _normalize_url(source.get("url", "")) in url_to_id
    }
    if ids:
        return sorted(ids)
    return list(edge.get("source_ids", []))
