from app.agents.base import get_client, load_prompt, traced_node
from app.config import settings
from app.schemas import ExpansionOutput
from app.state import PipelineState


def _get_prompt(layer: str) -> str:
    version = "v1_l2" if layer == "L2" else "v1_l3"
    return load_prompt("expansion", version)


@traced_node("expansion")
async def expansion_node(state: PipelineState) -> dict:
    client = get_client()
    layer = state["layer"]
    max_children = settings.max_children_l2 if layer == "L2" else settings.max_children_l3
    follow_up_query = str(state.get("query") or "").strip()

    findings_parts = []
    for finding in state.get("findings", []):
        if not isinstance(finding, dict):
            continue
        label = str(finding.get("label", "<missing>"))
        summary = str(finding.get("summary", ""))
        findings_parts.append(f"- {label}: {summary}")
    findings_text = "\n".join(findings_parts) or "No findings available."

    messages = [
        {"role": "system", "content": _get_prompt(layer)},
        {
            "role": "user",
            "content": (
                f"Main concept: {state['concept']}\n"
                f"Node being expanded: {state['parent_label']}\n"
                f"What we already know: {state['parent_summary']}\n"
                f"This node's relationship to its parent: {state['parent_edge_type']}\n"
                f"Follow-up question to satisfy: {follow_up_query or 'none'}\n"
                f"Research findings:\n{findings_text}\n\n"
                f"Produce at most {max_children} child nodes."
            ),
        },
    ]

    resp = await client.beta.chat.completions.parse(
        model=settings.main_model,
        messages=messages,
        response_format=ExpansionOutput,
    )
    if not resp.choices or not isinstance(resp.choices[0].message.parsed, ExpansionOutput):
        raise ValueError(f"Expansion agent returned unparseable response: {resp}")
    result: ExpansionOutput = resp.choices[0].message.parsed

    return {
        "expansion": {
            "child_nodes": [node.model_dump() for node in result.child_nodes],
            "edges": [edge.model_dump() for edge in result.edges],
            "continue_signal": result.continue_signal.value,
            "branch_priority": result.branch_priority.value,
            "rationale": result.rationale,
        }
    }
