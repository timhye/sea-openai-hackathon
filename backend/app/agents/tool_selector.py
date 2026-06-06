from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Tool:
    tool_id: str
    name: str
    capabilities: list[str]
    rationale: str


_TOOL_REGISTRY = [
    Tool(
        tool_id="repo_analyzer_mock",
        name="Repository Analyzer",
        capabilities=["repo_read", "analysis"],
        rationale="Inspect repository structure and key artifacts.",
    ),
    Tool(
        tool_id="repo_reporter_mock",
        name="Report Writer",
        capabilities=["report_writing", "analysis"],
        rationale="Compose structured markdown summaries from collected evidence.",
    ),
    Tool(
        tool_id="risk_assessor_mock",
        name="Risk Assessor",
        capabilities=["risk_assessment", "repo_read"],
        rationale="Assess impact and provide suggested safeguards.",
    ),
]


def list_tools() -> list[dict[str, str | list[str]]]:
    return [asdict(tool) for tool in _TOOL_REGISTRY]


def _reason_for_tool(tool: Tool, capability: str) -> str:
    return f"Needed for {capability}: {tool.rationale}"


def select_tools(
    required_capabilities: list[str],
) -> tuple[list[dict], list[str]]:
    """Return matching tool descriptors and capabilities that cannot be satisfied."""
    required = list(dict.fromkeys(required_capabilities))
    selected: list[dict] = []
    selected_tool_ids: set[str] = set()
    satisfied = set[str]()

    for capability in required:
        if any(capability in tool.capabilities for tool in _TOOL_REGISTRY if tool.tool_id in selected_tool_ids):
            satisfied.add(capability)
            continue

        candidates = [
            tool for tool in _TOOL_REGISTRY if capability in tool.capabilities and tool.tool_id not in selected_tool_ids
        ]
        if not candidates:
            continue
        tool = candidates[0]
        selected.append(
            {
                "tool_id": tool.tool_id,
                "reason": _reason_for_tool(tool, capability),
            },
        )
        selected_tool_ids.add(tool.tool_id)
        satisfied.add(capability)

    missing = [capability for capability in required if capability not in satisfied]
    return selected, missing
