from __future__ import annotations

from typing import Protocol

from app.task_schemas import ToolDefinition


class ToolAdapter(Protocol):
    definition: ToolDefinition

    async def invoke(self, input: dict, context: dict) -> dict:
        """Run the tool with caller-provided input and task context."""
        ...
