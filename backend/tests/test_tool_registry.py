import pytest

from app.task_schemas import ToolRiskLevel
from app.tools.mock_tools import (
    MessageSenderMockTool,
    RepoAnalyzerMockTool,
    create_mock_tools,
    register_mock_tools,
)
from app.tools.registry import ToolRegistry


def test_registry_registers_and_gets_tool():
    registry = ToolRegistry()
    adapter = RepoAnalyzerMockTool()

    registry.register_tool(adapter)

    assert registry.get_tool("repo_analyzer_mock") is adapter


def test_registry_rejects_duplicate_ids():
    registry = ToolRegistry()
    registry.register_tool(RepoAnalyzerMockTool())

    with pytest.raises(ValueError, match="repo_analyzer_mock"):
        registry.register_tool(RepoAnalyzerMockTool())


def test_registry_lists_available_tools():
    registry = register_mock_tools(ToolRegistry())

    tool_ids = [adapter.definition.id for adapter in registry.list_tools()]

    assert tool_ids == [
        "repo_analyzer_mock",
        "web_search_mock",
        "report_writer_mock",
        "file_reader_mock",
        "message_sender_mock",
    ]


def test_find_tools_by_capability_uses_definition_metadata():
    registry = register_mock_tools(ToolRegistry())

    report_tools = registry.find_tools_by_capability("artifact.create")
    missing_tools = registry.find_tools_by_capability("calendar.write")

    assert [tool.definition.id for tool in report_tools] == ["report_writer_mock"]
    assert missing_tools == []


def test_unknown_tool_raises_key_error():
    registry = ToolRegistry()

    with pytest.raises(KeyError, match="missing"):
        registry.get_tool("missing")


@pytest.mark.asyncio
async def test_mock_tools_are_deterministic_without_external_services():
    registry = register_mock_tools(ToolRegistry())

    repo_result = await registry.get_tool("repo_analyzer_mock").invoke(
        {"path": "backend", "files": ["app/main.py", "app/config.py"]},
        {},
    )
    search_result = await registry.get_tool("web_search_mock").invoke(
        {"query": "task agents"},
        {},
    )
    report_result = await registry.get_tool("report_writer_mock").invoke(
        {"title": "Demo Report", "findings": ["A", "B"]},
        {},
    )
    file_result = await registry.get_tool("file_reader_mock").invoke(
        {"path": "README.md"},
        {"file_contents": {"README.md": "hello"}},
    )

    assert repo_result["summary"] == "Analyzed 2 files under backend."
    assert search_result["results"][0]["url"] == "mock://search/task-agents"
    assert report_result["artifact"]["data"] == "- A\n- B"
    assert file_result == {
        "tool_id": "file_reader_mock",
        "path": "README.md",
        "content": "hello",
        "found": True,
    }


@pytest.mark.asyncio
async def test_message_sender_mock_is_high_risk_and_approval_required():
    adapter = MessageSenderMockTool()

    result = await adapter.invoke(
        {"recipient": "demo@example.com", "message": "Ready"},
        {"approval_id": "approval_1"},
    )

    assert adapter.definition.risk_level == ToolRiskLevel.high
    assert adapter.definition.requires_approval is True
    assert result["queued"] is True
    assert result["sent"] is False
    assert result["approval_id"] == "approval_1"


def test_create_mock_tools_returns_unique_ids():
    adapters = create_mock_tools()
    ids = [adapter.definition.id for adapter in adapters]

    assert len(ids) == len(set(ids))
