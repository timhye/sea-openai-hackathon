from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any, TypedDict


@dataclass(frozen=True)
class Replace:
    """Reducer update that replaces a list channel."""

    items: list[dict[str, Any]]


def merge_list(
    existing: list[dict[str, Any]] | None,
    update: list[dict[str, Any]] | Replace | None,
) -> list[dict[str, Any]]:
    """Merge LangGraph list channel updates."""
    if isinstance(update, Replace):
        return list(update.items)
    return [*(existing or []), *(update or [])]


class MainState(TypedDict, total=False):
    concept: str
    familiarity: str
    max_depth: int
    current_layer: int
    nodes: Annotated[list[dict[str, Any]], merge_list]
    edges: Annotated[list[dict[str, Any]], merge_list]
    sources: Annotated[list[dict[str, Any]], merge_list]
    bfs_candidates: list[dict[str, Any]]
    node_embeddings: dict[str, list[float]]
    stage: str
    query: str | None
    query_context: list[dict[str, Any]] | None
    query_result: dict[str, Any] | None
    query_history: Annotated[list[dict[str, Any]], merge_list]


class PipelineState(TypedDict, total=False):
    concept: str
    parent_id: str
    parent_label: str
    parent_summary: str
    parent_edge_type: str
    layer: str
    findings: list[dict[str, Any]]
    expansion: dict[str, Any] | None
    result_nodes: list[dict[str, Any]]
    result_edges: list[dict[str, Any]]
    result_sources: list[dict[str, Any]]
