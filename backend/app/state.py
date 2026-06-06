from __future__ import annotations
from dataclasses import dataclass
from typing import Annotated, NotRequired, TypedDict


@dataclass
class Replace:
    """Channel update that replaces the accumulated list wholesale instead of
    appending. The parallel pipeline fan-out relies on append semantics (every
    Send contributes its own children), but cleanup nodes (reconcile, postprocess)
    emit the full *canonical* list and must overwrite — an append-only reducer
    cannot express the node removals those passes perform.
    """
    items: list


def merge_list(existing: list | None, update):
    """Reducer for accumulating list channels.

    - A plain list is appended (parallel fan-out: each branch adds its slice).
    - A ``Replace(items)`` overwrites the channel with ``items`` (cleanup passes).
    """
    if isinstance(update, Replace):
        return list(update.items)
    return (existing or []) + (update or [])


class MainState(TypedDict):
    concept: str
    familiarity: str
    max_depth: int
    current_layer: int
    nodes: Annotated[list[dict], merge_list]
    edges: Annotated[list[dict], merge_list]
    sources: Annotated[list[dict], merge_list]
    bfs_candidates: list[dict]
    node_embeddings: dict[str, list[float]]
    stage: str
    initial_question: str | None
    initial_answer: dict | None
    query: str | None
    query_context: list[dict] | None
    query_result: dict | None


class PipelineState(TypedDict):
    concept: str
    query: NotRequired[str | None]
    parent_id: str
    parent_label: str
    parent_summary: str
    parent_edge_type: str
    layer: str
    findings: list[dict]
    expansion: dict | None
    result_nodes: list[dict]
    result_edges: list[dict]
    result_sources: list[dict]
