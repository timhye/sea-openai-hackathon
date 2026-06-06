from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.schemas import EdgeType, Familiarity, SupportLevel


@dataclass(frozen=True)
class AnchorSpec:
    id: str
    label: str
    edge_type: EdgeType
    summary_template: str


ANCHORS: tuple[AnchorSpec, ...] = (
    AnchorSpec(
        id="prerequisites",
        label="Prerequisites",
        edge_type=EdgeType.requires,
        summary_template="Concepts and background needed before understanding {concept}.",
    ),
    AnchorSpec(
        id="mechanism",
        label="Mechanism",
        edge_type=EdgeType.explains,
        summary_template="How {concept} works internally and why its parts matter.",
    ),
    AnchorSpec(
        id="failure_modes",
        label="Failure Modes",
        edge_type=EdgeType.limits,
        summary_template="Limitations, caveats, edge cases, and misuse risks for {concept}.",
    ),
    AnchorSpec(
        id="history",
        label="History & Motivation",
        edge_type=EdgeType.motivates,
        summary_template="Problems, constraints, and context that motivated {concept}.",
    ),
    AnchorSpec(
        id="applications",
        label="Applications & Comparisons",
        edge_type=EdgeType.applies_to,
        summary_template="Where {concept} is used and what it should be compared against.",
    ),
)


_ANCHOR_BY_ID = {anchor.id: anchor for anchor in ANCHORS}
_PRIORITY_WEIGHT = {"high": 1.0, "medium": 0.55, "low": 0.15}


def slugify_label(label: str) -> str:
    """Convert a display label into a stable node id fragment."""
    slug = re.sub(r"[^a-z0-9]+", "_", label.strip().lower()).strip("_")
    return slug or "node"


def edge_type_for_anchor(anchor_id: str) -> str:
    """Return the semantic edge type connecting an L1 anchor to the target."""
    anchor = _ANCHOR_BY_ID.get(anchor_id)
    if anchor is None:
        return EdgeType.explains.value
    return anchor.edge_type.value


def build_initial_state(
    concept: str,
    familiarity: str | Familiarity,
    max_depth: int,
) -> dict[str, Any]:
    """Create the deterministic L0/L1 graph state."""
    clean_concept = concept.strip()
    if not clean_concept:
        raise ValueError("concept must not be empty")

    familiarity_value = Familiarity(familiarity).value
    target_id = slugify_label(clean_concept)
    target_node = {
        "id": target_id,
        "label": clean_concept,
        "layer": "L0",
        "summary": f"The central concept being decomposed: {clean_concept}.",
        "sources": [],
        "source_ids": [],
        "support_level": SupportLevel.strong.value,
        "parent_id": None,
        "edge_type": None,
    }

    anchors = [_build_anchor_node(anchor, target_id, clean_concept) for anchor in ANCHORS]
    edges = [_build_anchor_edge(anchor, target_id, clean_concept) for anchor in ANCHORS]

    return {
        "concept": clean_concept,
        "familiarity": familiarity_value,
        "max_depth": max_depth,
        "current_layer": 2,
        "nodes": [target_node, *anchors],
        "edges": edges,
        "sources": [],
        "bfs_candidates": anchors,
        "node_embeddings": {},
        "stage": "building",
        "query": None,
        "query_context": None,
        "query_result": None,
        "query_history": [],
    }


def bfs_score(node: dict[str, Any]) -> float:
    """Score a node for breadth-first deepening."""
    priority_score = _PRIORITY_WEIGHT.get(str(node.get("branch_priority", "low")), 0.15)
    source_count = len(node.get("sources") or node.get("source_ids") or [])
    source_score = min(source_count, 3) / 3 * 0.2
    return priority_score + source_score


def select_bfs_candidates(
    nodes: list[dict[str, Any]],
    layer: str,
    limit: int,
) -> list[dict[str, Any]]:
    """Select expandable nodes in a layer by priority and source support."""
    expandable = [
        node
        for node in nodes
        if node.get("layer") == layer
        and node.get("continue_signal") == "EXPAND_DEEPER"
    ]
    return sorted(expandable, key=bfs_score, reverse=True)[:limit]


def _build_anchor_node(
    anchor: AnchorSpec,
    target_id: str,
    concept: str,
) -> dict[str, Any]:
    return {
        "id": anchor.id,
        "label": anchor.label,
        "layer": "L1",
        "summary": anchor.summary_template.format(concept=concept),
        "sources": [],
        "source_ids": [],
        "support_level": SupportLevel.strong.value,
        "parent_id": target_id,
        "edge_type": anchor.edge_type.value,
        "continue_signal": "EXPAND_DEEPER",
        "branch_priority": "high",
    }


def _build_anchor_edge(
    anchor: AnchorSpec,
    target_id: str,
    concept: str,
) -> dict[str, Any]:
    return {
        "source": anchor.id,
        "target": target_id,
        "type": anchor.edge_type.value,
        "label": anchor.edge_type.value,
        "reason": f"{anchor.label} {anchor.edge_type.value} {concept}.",
        "support_level": SupportLevel.strong.value,
        "source_ids": [],
    }
