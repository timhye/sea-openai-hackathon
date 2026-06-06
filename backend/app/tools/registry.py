from __future__ import annotations

from app.tools.base import ToolAdapter


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolAdapter] = {}

    def register_tool(self, adapter: ToolAdapter) -> None:
        tool_id = adapter.definition.id
        if tool_id in self._tools:
            raise ValueError(f"Tool already registered: {tool_id}")
        self._tools[tool_id] = adapter

    def get_tool(self, tool_id: str) -> ToolAdapter:
        try:
            return self._tools[tool_id]
        except KeyError as exc:
            raise KeyError(f"Unknown tool: {tool_id}") from exc

    def list_tools(self) -> list[ToolAdapter]:
        return list(self._tools.values())

    def find_tools_by_capability(self, capability_id: str) -> list[ToolAdapter]:
        return [
            adapter
            for adapter in self._tools.values()
            if capability_id in adapter.definition.capabilities
        ]
