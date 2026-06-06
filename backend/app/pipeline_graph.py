from langgraph.graph import StateGraph, START, END
from app.agents.research import research_node
from app.agents.expansion import expansion_node
from app.state import PipelineState


_HIERARCHY_EDGE_TYPE = "part_of"


def _edge_key(edge: dict) -> tuple[str | None, str | None, str | None]:
    return (edge.get("source"), edge.get("target"), edge.get("type"))


def _normalize_edge(edge: dict) -> dict:
    edge_type = edge.get("type")
    return {
        **edge,
        "label": edge.get("label") or edge_type,
        "reason": edge.get("reason", ""),
        "support_level": edge.get("support_level", "moderate"),
    }


def _dedupe_edges(edges: list[dict]) -> list[dict]:
    result = []
    seen: set[tuple[str | None, str | None, str | None]] = set()
    for edge in edges:
        key = _edge_key(edge)
        if key in seen:
            continue
        seen.add(key)
        result.append(edge)
    return result


def _hierarchy_edge(child: dict, state: PipelineState) -> dict:
    child_label = child.get("label", child["id"])
    parent_label = state.get("parent_label") or state["parent_id"]
    return {
        "source": child["id"],
        "target": state["parent_id"],
        "type": _HIERARCHY_EDGE_TYPE,
        "label": _HIERARCHY_EDGE_TYPE,
        "reason": f"{child_label} is part of {parent_label}",
        "support_level": "strong",
    }


def map_results_node(state: PipelineState) -> dict:
    exp = state.get("expansion")
    if not exp or not exp.get("child_nodes"):
        return {"result_nodes": [], "result_edges": [], "result_sources": []}

    nodes = [
        {
            **node,
            "layer": state["layer"],
            "parent_id": state["parent_id"],
            "verbose_detail": node.get("verbose_detail") or node.get("summary", ""),
            "branch_priority": exp.get("branch_priority", "low"),
            "continue_signal": exp.get("continue_signal", "LEAF"),
        }
        for node in exp["child_nodes"]
    ]
    sources = [s for node in exp["child_nodes"] for s in node.get("sources", [])]
    hierarchy_edges = [_hierarchy_edge(node, state) for node in nodes]
    expansion_edges = [_normalize_edge(edge) for edge in exp.get("edges", [])]

    return {
        "result_nodes": nodes,
        "result_edges": _dedupe_edges(hierarchy_edges + expansion_edges),
        "result_sources": sources,
    }


_builder = StateGraph(PipelineState)
_builder.add_node("research", research_node)
_builder.add_node("expansion", expansion_node)
_builder.add_node("map_results", map_results_node)
_builder.add_edge(START, "research")
_builder.add_edge("research", "expansion")
_builder.add_edge("expansion", "map_results")
_builder.add_edge("map_results", END)

pipeline_graph = _builder.compile()
