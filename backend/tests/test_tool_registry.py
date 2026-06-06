import pytest

from app.task_schemas import ToolRiskLevel
from app.tools.mock_tools import (
    MessageSenderMockTool,
    RepoAnalyzerMockTool,
    create_mock_tools,
    register_mock_tools,
)
from app.tools.real_tools import (
    DocumentReportWriterTool,
    RepoFileAnalysisTool,
    WebSearchTool,
    create_real_tools,
    register_real_tools,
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


def test_registry_lists_real_tools():
    registry = register_real_tools(ToolRegistry())

    tool_ids = [adapter.definition.id for adapter in registry.list_tools()]

    assert tool_ids == [
        "repo_file_analysis",
        "web_search",
        "document_report_writer",
    ]


def test_find_tools_by_capability_uses_definition_metadata():
    registry = register_mock_tools(ToolRegistry())

    report_tools = registry.find_tools_by_capability("artifact.create")
    missing_tools = registry.find_tools_by_capability("calendar.write")

    assert [tool.definition.id for tool in report_tools] == ["report_writer_mock"]
    assert missing_tools == []


def test_real_tools_expose_connector_contract_metadata():
    adapters = create_real_tools()

    for adapter in adapters:
        definition = adapter.definition
        assert definition.input_schema["type"] == "object"
        assert definition.output_schema["type"] == "object"
        assert definition.timeout_seconds > 0
        assert definition.error_mapping
        assert "secret" in definition.secret_handling.lower()

    write_tools = [
        adapter for adapter in adapters if any(".write" in cap for cap in adapter.definition.capabilities)
    ]
    assert write_tools
    assert all(adapter.definition.requires_approval for adapter in write_tools)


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


@pytest.mark.asyncio
async def test_repo_file_analysis_reads_repository_file_end_to_end(tmp_path):
    repo_root = tmp_path
    (repo_root / "README.md").write_text(
        "API_KEY=super-secret\nPublic setup notes.",
        encoding="utf-8",
    )
    adapter = RepoFileAnalysisTool()

    result = await adapter.invoke(
        {"path": "README.md"},
        {"repo_root": str(repo_root)},
    )

    assert result["tool_id"] == "repo_file_analysis"
    assert result["kind"] == "file"
    assert result["path"] == "README.md"
    assert "super-secret" not in result["content"]
    assert "API_KEY=[REDACTED]" in result["content"]


@pytest.mark.asyncio
async def test_repo_file_analysis_summarizes_repository_directory_end_to_end(tmp_path):
    repo_root = tmp_path
    (repo_root / "backend" / "app").mkdir(parents=True)
    (repo_root / "backend" / "app" / "main.py").write_text("print('hello')", encoding="utf-8")
    (repo_root / "backend" / "config.yaml").write_text("debug: false", encoding="utf-8")
    adapter = RepoFileAnalysisTool()

    result = await adapter.invoke(
        {"path": "backend", "max_files": 10},
        {"repo_root": str(repo_root)},
    )

    assert result["kind"] == "directory"
    assert result["summary"] == "Found 2 files under backend."
    assert [item["path"] for item in result["files"]] == [
        "backend/app/main.py",
        "backend/config.yaml",
    ]


@pytest.mark.asyncio
async def test_repo_file_analysis_blocks_paths_outside_repo(tmp_path):
    adapter = RepoFileAnalysisTool()

    result = await adapter.invoke(
        {"path": "../outside.txt"},
        {"repo_root": str(tmp_path)},
    )

    assert result["error"]["code"] == "invalid_input"


@pytest.mark.asyncio
async def test_web_search_parses_provider_results(monkeypatch):
    html = b'''
    <a rel="nofollow" class="result__a" href="https://example.com/one">First Result</a>
    <a rel="nofollow" class="result__a" href="https://example.com/two">Second Result</a>
    '''

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return None

        def read(self):
            return html

    def fake_urlopen(request, timeout):
        return Response()

    monkeypatch.setattr("app.tools.real_tools.urlopen", fake_urlopen)
    adapter = WebSearchTool()

    result = await adapter.invoke({"query": "task agents", "max_results": 1}, {})

    assert result["tool_id"] == "web_search"
    assert result["results"] == [
        {
            "title": "First Result",
            "url": "https://example.com/one",
            "snippet": "",
        }
    ]


@pytest.mark.asyncio
async def test_document_report_writer_requires_approval_and_returns_artifact():
    adapter = DocumentReportWriterTool()

    result = await adapter.invoke(
        {"title": "Review", "findings": ["Repo analyzed"], "format": "markdown"},
        {"approval_id": "approval_1"},
    )

    assert adapter.definition.risk_level == ToolRiskLevel.medium
    assert adapter.definition.requires_approval is True
    assert result["approval_id"] == "approval_1"
    assert result["artifact"]["data"] == "## Review\n\n- Repo analyzed"


def test_create_mock_tools_returns_unique_ids():
    adapters = create_mock_tools()
    ids = [adapter.definition.id for adapter in adapters]

    assert len(ids) == len(set(ids))


def test_create_real_tools_returns_unique_ids():
    adapters = create_real_tools()
    ids = [adapter.definition.id for adapter in adapters]

    assert len(ids) == len(set(ids))
