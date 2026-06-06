from app.agents.base import get_client, load_prompt, traced_node
from app.config import settings
from app.schemas import LinkerOutput
from app.state import PipelineState


@traced_node("linker")
async def linker_node(state: PipelineState) -> dict:
    client = get_client()
    expansion = state["expansion"] or {
        "child_nodes": [],
        "edges": [],
        "continue_signal": "LEAF",
        "branch_priority": "low",
        "rationale": "",
    }

    child_summary = "\n".join(
        f"- {node['id']}: {node['label']} - {node['summary']}"
        for node in expansion["child_nodes"]
    ) or "No child nodes."

    edges_summary = "\n".join(
        f"- {edge['source']} --[{edge['type']}]--> {edge['target']}: {edge['reason']}"
        for edge in expansion["edges"]
    ) or "No edges."

    messages = [
        {"role": "system", "content": load_prompt("linker", "v1")},
        {
            "role": "user",
            "content": (
                f"Concept: {state['concept']}\n"
                f"Parent node: {state['parent_label']}\n"
                f"Parent description: {state['parent_summary']}\n"
                f"Parent's relationship to its own parent: {state['parent_edge_type']}\n"
                f"New child nodes:\n{child_summary}\n\n"
                f"Proposed edges:\n{edges_summary}"
            ),
        },
    ]

    resp = await client.beta.chat.completions.parse(
        model=settings.cheap_model,
        messages=messages,
        response_format=LinkerOutput,
    )
    if not resp.choices or not isinstance(resp.choices[0].message.parsed, LinkerOutput):
        return {"expansion": {**expansion, "merges": [], "additional_parents": []}}
    result: LinkerOutput = resp.choices[0].message.parsed

    updated_expansion = {
        **expansion,
        "merges": [merge.model_dump() for merge in result.merges],
        "additional_parents": [
            additional_parent.model_dump() for additional_parent in result.additional_parents
        ],
    }

    return {"expansion": updated_expansion}
