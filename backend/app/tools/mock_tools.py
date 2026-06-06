from __future__ import annotations

from typing import Any

from app.task_schemas import ToolDefinition, ToolRiskLevel
from app.tools.base import ToolAdapter
from app.tools.registry import ToolRegistry


def _object_schema(properties: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties or {},
        "additionalProperties": True,
    }


class RepoAnalyzerMockTool:
    definition: ToolDefinition = ToolDefinition(
        id="repo_analyzer_mock",
        name="Repository Analyzer Mock",
        description="Deterministically summarizes repository structure from provided context.",
        capabilities=["repo.read", "repo.summarize"],
        risk_level=ToolRiskLevel.low,
        requires_approval=False,
        input_schema=_object_schema({
            "path": {"type": "string"},
            "files": {"type": "array", "items": {"type": "string"}},
        }),
    )

    async def invoke(self, input: dict, context: dict) -> dict:
        files = input.get("files") or context.get("files") or []
        path = input.get("path", context.get("repo_path", "."))
        return {
            "tool_id": self.definition.id,
            "path": path,
            "file_count": len(files),
            "files": list(files),
            "summary": f"Analyzed {len(files)} files under {path}.",
        }


class WebSearchMockTool:
    definition: ToolDefinition = ToolDefinition(
        id="web_search_mock",
        name="Web Search Mock",
        description="Returns deterministic search results without network access.",
        capabilities=["web.search", "research.collect"],
        risk_level=ToolRiskLevel.low,
        requires_approval=False,
        input_schema=_object_schema({"query": {"type": "string"}}),
    )

    async def invoke(self, input: dict, context: dict) -> dict:
        query = str(input.get("query", "")).strip()
        topic = query or str(context.get("topic", "task"))
        return {
            "tool_id": self.definition.id,
            "query": topic,
            "results": [
                {
                    "title": f"Mock result for {topic}",
                    "url": f"mock://search/{topic.replace(' ', '-').lower()}",
                    "snippet": f"Deterministic background context for {topic}.",
                }
            ],
        }


class ReportWriterMockTool:
    definition: ToolDefinition = ToolDefinition(
        id="report_writer_mock",
        name="Report Writer Mock",
        description="Creates a deterministic report artifact from supplied findings.",
        capabilities=["report.write", "artifact.create"],
        risk_level=ToolRiskLevel.low,
        requires_approval=False,
        input_schema=_object_schema({
            "title": {"type": "string"},
            "findings": {"type": "array", "items": {"type": "string"}},
        }),
    )

    async def invoke(self, input: dict, context: dict) -> dict:
        title = str(input.get("title") or context.get("title") or "Task Report")
        findings = input.get("findings") or context.get("findings") or []
        body = "\n".join(f"- {finding}" for finding in findings) or "- No findings provided."
        return {
            "tool_id": self.definition.id,
            "artifact": {
                "type": "markdown",
                "title": title,
                "data": body,
            },
        }


class FileReaderMockTool:
    definition: ToolDefinition = ToolDefinition(
        id="file_reader_mock",
        name="File Reader Mock",
        description="Reads deterministic in-memory file content from context.",
        capabilities=["file.read"],
        risk_level=ToolRiskLevel.low,
        requires_approval=False,
        input_schema=_object_schema({"path": {"type": "string"}}),
    )

    async def invoke(self, input: dict, context: dict) -> dict:
        path = str(input.get("path", ""))
        files = context.get("file_contents", {})
        return {
            "tool_id": self.definition.id,
            "path": path,
            "content": files.get(path, ""),
            "found": path in files,
        }


class MessageSenderMockTool:
    definition: ToolDefinition = ToolDefinition(
        id="message_sender_mock",
        name="Message Sender Mock",
        description="Queues a deterministic outbound message without sending it.",
        capabilities=["message.send", "notification.create"],
        risk_level=ToolRiskLevel.high,
        requires_approval=True,
        input_schema=_object_schema({
            "recipient": {"type": "string"},
            "message": {"type": "string"},
        }),
    )

    async def invoke(self, input: dict, context: dict) -> dict:
        return {
            "tool_id": self.definition.id,
            "queued": True,
            "sent": False,
            "recipient": input.get("recipient"),
            "message": input.get("message", ""),
            "approval_id": context.get("approval_id"),
        }


def create_mock_tools() -> list[ToolAdapter]:
    return [
        RepoAnalyzerMockTool(),
        WebSearchMockTool(),
        ReportWriterMockTool(),
        FileReaderMockTool(),
        MessageSenderMockTool(),
    ]


def register_mock_tools(registry: ToolRegistry) -> ToolRegistry:
    for adapter in create_mock_tools():
        registry.register_tool(adapter)
    return registry
