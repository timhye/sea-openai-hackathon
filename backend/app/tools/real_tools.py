from __future__ import annotations

import asyncio
import html
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

from app.task_schemas import ToolDefinition, ToolRiskLevel
from app.tools.base import ToolAdapter
from app.tools.registry import ToolRegistry


DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[3]
SECRET_PATTERN = re.compile(
    r"(?i)(api[_-]?key|token|secret|password|authorization)(\s*[:=]\s*)([^\s\"']+)"
)


def _object_schema(
    properties: dict[str, Any] | None = None,
    required: list[str] | None = None,
    additional_properties: bool = False,
) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "type": "object",
        "properties": properties or {},
        "additionalProperties": additional_properties,
    }
    if required:
        schema["required"] = required
    return schema


def _resolve_repo_path(raw_path: str | None, context: dict) -> Path:
    repo_root = Path(context.get("repo_root") or DEFAULT_REPO_ROOT).resolve()
    candidate = (repo_root / (raw_path or ".")).resolve()
    if candidate != repo_root and repo_root not in candidate.parents:
        raise ValueError("Path escapes repository root.")
    return candidate


def _redact_secrets(value: str) -> str:
    return SECRET_PATTERN.sub(r"\1\2[REDACTED]", value)


def _connector_error(exc: Exception) -> dict[str, str]:
    if isinstance(exc, TimeoutError):
        code = "timeout"
    elif isinstance(exc, FileNotFoundError):
        code = "not_found"
    elif isinstance(exc, PermissionError):
        code = "permission_denied"
    elif isinstance(exc, ValueError):
        code = "invalid_input"
    else:
        code = "execution_error"
    return {"code": code, "message": str(exc)}


class RepoFileAnalysisTool:
    definition: ToolDefinition = ToolDefinition(
        id="repo_file_analysis",
        name="Repository/File Analysis",
        description="Reads repository files and summarizes the local source tree.",
        capabilities=["repo.read", "repo.summarize", "file.read"],
        risk_level=ToolRiskLevel.low,
        requires_approval=False,
        input_schema=_object_schema(
            {
                "path": {"type": "string", "description": "Repository-relative file or directory."},
                "max_files": {"type": "integer", "minimum": 1, "maximum": 500},
                "include_content": {"type": "boolean"},
                "max_bytes": {"type": "integer", "minimum": 1, "maximum": 65536},
            }
        ),
        output_schema=_object_schema({
            "tool_id": {"type": "string"},
            "path": {"type": "string"},
            "kind": {"type": "string", "enum": ["file", "directory"]},
            "files": {"type": "array", "items": {"type": "object"}},
            "content": {"type": "string"},
            "summary": {"type": "string"},
            "error": {"type": "object"},
        }),
        timeout_seconds=10,
        error_mapping={
            "not_found": "The requested repository path does not exist.",
            "invalid_input": "The requested path is outside the repository root.",
            "permission_denied": "The file cannot be read by the backend process.",
            "timeout": "Repository analysis exceeded its timeout.",
        },
        secret_handling=(
            "No connector secrets are required. File excerpts are redacted for common "
            "secret/token/password assignments before returning output."
        ),
    )

    async def invoke(self, input: dict, context: dict) -> dict:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._invoke_sync, input, context),
                timeout=self.definition.timeout_seconds,
            )
        except Exception as exc:
            return {
                "tool_id": self.definition.id,
                "error": _connector_error(exc),
            }

    def _invoke_sync(self, input: dict, context: dict) -> dict:
        target = _resolve_repo_path(input.get("path"), context)
        if not target.exists():
            raise FileNotFoundError(f"{input.get('path') or '.'} was not found.")

        repo_root = Path(context.get("repo_root") or DEFAULT_REPO_ROOT).resolve()
        if target.is_file():
            max_bytes = int(input.get("max_bytes") or 8192)
            content = _redact_secrets(target.read_text(encoding="utf-8", errors="replace")[:max_bytes])
            return {
                "tool_id": self.definition.id,
                "path": str(target.relative_to(repo_root)),
                "kind": "file",
                "files": [],
                "content": content,
                "summary": f"Read {len(content)} characters from {target.name}.",
            }

        max_files = int(input.get("max_files") or 100)
        files = []
        for path in sorted(item for item in target.rglob("*") if item.is_file()):
            rel_path = path.relative_to(repo_root).as_posix()
            if ".git/" in rel_path or rel_path.startswith(".git/"):
                continue
            files.append({
                "path": rel_path,
                "size_bytes": path.stat().st_size,
                "suffix": path.suffix,
            })
            if len(files) >= max_files:
                break

        output = {
            "tool_id": self.definition.id,
            "path": str(target.relative_to(repo_root)) or ".",
            "kind": "directory",
            "files": files,
            "summary": f"Found {len(files)} files under {target.relative_to(repo_root) or '.'}.",
        }
        if input.get("include_content") and files:
            first_file = repo_root / files[0]["path"]
            max_bytes = int(input.get("max_bytes") or 4096)
            output["content"] = _redact_secrets(
                first_file.read_text(encoding="utf-8", errors="replace")[:max_bytes]
            )
        return output


class WebSearchTool:
    definition: ToolDefinition = ToolDefinition(
        id="web_search",
        name="Web Search",
        description="Runs a read-only web search and returns titles, URLs, and snippets.",
        capabilities=["web.search", "research.collect"],
        risk_level=ToolRiskLevel.low,
        requires_approval=False,
        input_schema=_object_schema(
            {
                "query": {"type": "string"},
                "max_results": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            required=["query"],
        ),
        output_schema=_object_schema({
            "tool_id": {"type": "string"},
            "query": {"type": "string"},
            "results": {"type": "array", "items": {"type": "object"}},
            "error": {"type": "object"},
        }),
        timeout_seconds=15,
        error_mapping={
            "invalid_input": "A non-empty query is required.",
            "timeout": "Web search exceeded its timeout.",
            "execution_error": "The search provider request failed.",
        },
        secret_handling="No connector secrets are required; search uses public web endpoints only.",
    )

    async def invoke(self, input: dict, context: dict) -> dict:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._invoke_sync, input),
                timeout=self.definition.timeout_seconds,
            )
        except Exception as exc:
            return {
                "tool_id": self.definition.id,
                "query": str(input.get("query", "")),
                "results": [],
                "error": _connector_error(exc),
            }

    def _invoke_sync(self, input: dict) -> dict:
        query = str(input.get("query", "")).strip()
        if not query:
            raise ValueError("query is required.")
        max_results = min(max(int(input.get("max_results") or 5), 1), 10)
        url = f"https://duckduckgo.com/html/?q={quote_plus(query)}"
        request = Request(url, headers={"User-Agent": "cyterns-tool-registry/1.0"})
        with urlopen(request, timeout=self.definition.timeout_seconds) as response:
            body = response.read().decode("utf-8", errors="replace")

        results = []
        pattern = re.compile(
            r'<a[^>]+class="result__a"[^>]+href="(?P<url>[^"]+)"[^>]*>(?P<title>.*?)</a>',
            re.DOTALL,
        )
        for match in pattern.finditer(body):
            title = re.sub(r"<[^>]+>", "", match.group("title"))
            results.append({
                "title": html.unescape(title).strip(),
                "url": html.unescape(match.group("url")),
                "snippet": "",
            })
            if len(results) >= max_results:
                break
        return {"tool_id": self.definition.id, "query": query, "results": results}


class DocumentReportWriterTool:
    definition: ToolDefinition = ToolDefinition(
        id="document_report_writer",
        name="Document/Report Writer",
        description="Creates a report artifact from supplied findings after approval.",
        capabilities=["report.write", "artifact.create"],
        risk_level=ToolRiskLevel.medium,
        requires_approval=True,
        input_schema=_object_schema(
            {
                "title": {"type": "string"},
                "findings": {"type": "array", "items": {"type": "string"}},
                "format": {"type": "string", "enum": ["markdown", "text"]},
            }
        ),
        output_schema=_object_schema({
            "tool_id": {"type": "string"},
            "artifact": {"type": "object"},
            "approval_id": {"type": "string"},
        }),
        timeout_seconds=5,
        error_mapping={"invalid_input": "Report inputs were invalid."},
        secret_handling="No connector secrets are required; supplied content is not persisted to disk.",
    )

    async def invoke(self, input: dict, context: dict) -> dict:
        title = str(input.get("title") or "Task Report")
        findings = [str(item) for item in (input.get("findings") or [])]
        body = "\n".join(f"- {finding}" for finding in findings) or "- No findings provided."
        if input.get("format") == "markdown":
            body = f"## {title}\n\n{body}"
        return {
            "tool_id": self.definition.id,
            "artifact": {
                "type": input.get("format") or "report",
                "title": title,
                "data": body,
            },
            "approval_id": context.get("approval_id"),
        }


def create_real_tools() -> list[ToolAdapter]:
    return [
        RepoFileAnalysisTool(),
        WebSearchTool(),
        DocumentReportWriterTool(),
    ]


def register_real_tools(registry: ToolRegistry) -> ToolRegistry:
    for adapter in create_real_tools():
        registry.register_tool(adapter)
    return registry
