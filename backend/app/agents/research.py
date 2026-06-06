from __future__ import annotations

import json
from typing import Any

from app.agents.base import (
    build_system_prompt,
    get_client,
    strip_json_fences,
    version_for_layer,
)
from app.config import Settings, settings
from app.schemas import ResearchOutput
from app.state import PipelineState


async def research_node(
    state: PipelineState,
    *,
    client: Any | None = None,
    runtime_settings: Settings | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Run web-backed research for a single graph parent node."""
    active_settings = runtime_settings or settings
    active_client = client or get_client(active_settings)
    system_prompt = build_system_prompt(
        "research",
        version_for_layer(state["layer"]),
        shared=("support_levels",),
    )

    findings: list[dict[str, Any]] = []
    next_source_id = 1
    for query in _research_queries(state):
        response = await active_client.responses.create(
            model=active_settings.main_model,
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query},
            ],
            tools=[{"type": "web_search_preview"}],
        )
        parsed = _parse_research_response(_extract_text(response))
        for finding in parsed.findings:
            dumped = finding.model_dump(mode="json")
            for source in dumped["sources"]:
                source["local_id"] = next_source_id
                next_source_id += 1
            findings.append(dumped)

    return {"findings": findings}


def _research_queries(state: PipelineState) -> list[str]:
    base = (
        f"Main concept: {state['concept']}\n"
        f"Node to research: {state['parent_label']}\n"
        f"Known context: {state.get('parent_summary', '')}\n"
        f"Relationship to parent: {state.get('parent_edge_type', '')}\n"
        f"Target child layer: {state['layer']}\n"
    )
    return [
        f"{base}\nFind broad source-backed information for this node.",
        f"{base}\nFind specific technical details, mechanisms, caveats, or lesser-known aspects.",
    ]


def _parse_research_response(text: str) -> ResearchOutput:
    try:
        payload = json.loads(strip_json_fences(text))
    except json.JSONDecodeError:
        payload = {"findings": []}
    if not isinstance(payload, dict):
        payload = {"findings": []}
    return ResearchOutput.model_validate(payload)


def _extract_text(response: Any) -> str:
    output_text = getattr(response, "output_text", None)
    if isinstance(output_text, str) and output_text:
        return output_text

    for item in getattr(response, "output", []) or []:
        if getattr(item, "type", None) != "message":
            continue
        for block in getattr(item, "content", []) or []:
            text = getattr(block, "text", None)
            if isinstance(text, str) and text:
                return text
    return "{}"
