from __future__ import annotations

from typing import Any

from app.agents.base import build_system_prompt, get_client, version_for_layer
from app.config import Settings, settings
from app.schemas import ExpansionOutput
from app.state import PipelineState


async def expansion_node(
    state: PipelineState,
    *,
    client: Any | None = None,
    runtime_settings: Settings | None = None,
) -> dict[str, dict[str, Any]]:
    """Turn research findings into structured graph children."""
    active_settings = runtime_settings or settings
    active_client = client or get_client(active_settings)
    max_children = _max_children_for_layer(state["layer"], active_settings)
    response = await active_client.beta.chat.completions.parse(
        model=active_settings.main_model,
        messages=[
            {
                "role": "system",
                "content": build_system_prompt(
                    "expansion",
                    version_for_layer(state["layer"]),
                    shared=("edge_types", "support_levels"),
                ),
            },
            {
                "role": "user",
                "content": _user_message(state, max_children),
            },
        ],
        response_format=ExpansionOutput,
    )
    parsed = response.choices[0].message.parsed
    if not isinstance(parsed, ExpansionOutput):
        parsed = ExpansionOutput.model_validate(parsed)

    child_nodes = parsed.child_nodes[:max_children]
    child_ids = {node.id for node in child_nodes}
    edges = [
        edge
        for edge in parsed.edges
        if edge.source in child_ids and edge.target in child_ids
    ]

    return {
        "expansion": {
            "child_nodes": [node.model_dump(mode="json") for node in child_nodes],
            "edges": [edge.model_dump(mode="json") for edge in edges],
            "continue_signal": parsed.continue_signal.value,
            "branch_priority": parsed.branch_priority.value,
            "rationale": parsed.rationale,
        }
    }


def _max_children_for_layer(layer: str, runtime_settings: Settings) -> int:
    if layer == "L2":
        return runtime_settings.max_children_l2
    return runtime_settings.max_children_l3


def _user_message(state: PipelineState, max_children: int) -> str:
    findings = "\n".join(
        f"- {finding.get('label', '<missing>')}: {finding.get('summary', '')}"
        for finding in state.get("findings", [])
        if isinstance(finding, dict)
    )
    if not findings:
        findings = "No findings available."

    return (
        f"Main concept: {state['concept']}\n"
        f"Parent node: {state['parent_label']}\n"
        f"Parent summary: {state.get('parent_summary', '')}\n"
        f"Relationship to parent: {state.get('parent_edge_type', '')}\n"
        f"Child layer to produce: {state['layer']}\n"
        f"Maximum child nodes: {max_children}\n\n"
        f"Research findings:\n{findings}"
    )
