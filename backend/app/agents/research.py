import json

from app.agents.base import get_client, load_prompt, strip_json_fences, traced_node
from app.config import settings
from app.state import PipelineState


def _get_prompt(layer: str) -> str:
    version = "v1_l2" if layer == "L2" else "v1_l3"
    return load_prompt("research", version)


def _extract_text(response) -> str:
    if not hasattr(response, "output") or not response.output:
        return "{}"
    for item in response.output:
        if getattr(item, "type", None) == "message":
            content = getattr(item, "content", None)
            if not isinstance(content, list):
                continue
            for block in content:
                text = getattr(block, "text", None)
                if text and isinstance(text, str):
                    return text
    return "{}"


@traced_node("research")
async def research_node(state: PipelineState) -> dict:
    client = get_client()
    system_prompt = _get_prompt(state["layer"])
    follow_up_query = str(state.get("query") or "").strip()
    query_focus = (
        f"\nFollow-up question to satisfy: {follow_up_query}"
        if follow_up_query
        else ""
    )

    queries = [
        (
            f"Research the following knowledge node in the context of {state['concept']}:\n"
            f"Node: {state['parent_label']}\n"
            f"Known about this node: {state['parent_summary']}\n"
            f"This node's relationship to its parent: {state['parent_edge_type']}\n"
            f"{query_focus}\n"
            f"Find broad, high-level information about this topic."
        ),
        (
            f"Research the following knowledge node in the context of {state['concept']}:\n"
            f"Node: {state['parent_label']}\n"
            f"Known about this node: {state['parent_summary']}\n"
            f"This node's relationship to its parent: {state['parent_edge_type']}\n"
            f"{query_focus}\n"
            f"Find specific technical details, mechanisms, or lesser-known aspects."
        ),
    ]

    all_findings = []
    source_counter = 1

    for query in queries:
        resp = await client.responses.create(
            model=settings.main_model,
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query},
            ],
            tools=[{"type": "web_search_preview"}],
        )
        raw = _extract_text(resp)
        try:
            data = json.loads(strip_json_fences(raw))
            if not isinstance(data, dict):
                continue
            findings = data.get("findings")
            if not isinstance(findings, list):
                continue
            for finding in findings:
                if not isinstance(finding, dict):
                    continue
                sources = finding.get("sources", [])
                if not isinstance(sources, list):
                    sources = []
                for src in sources:
                    if not isinstance(src, dict):
                        continue
                    src["local_id"] = source_counter
                    source_counter += 1
                all_findings.append(finding)
        except (json.JSONDecodeError, TypeError):
            pass

    return {"findings": all_findings}
