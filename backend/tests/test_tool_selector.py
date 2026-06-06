from __future__ import annotations

from app.agents.task_classifier import classify_task
from app.agents.tool_selector import list_tools, select_tools


def test_classify_task_returns_intent_and_capabilities():
    result = classify_task("Please analyze this repository and suggest changes.")
    assert result["intent"]["category"] in {"repo_analysis", "investigation", "reporting", "maintenance"}
    assert "repo_read" in result["required_capabilities"]
    assert "analysis" in result["required_capabilities"]


def test_select_tools_returns_available_tools_only():
    selected, missing = select_tools(["repo_read", "analysis", "report_writing"])
    tool_ids = {tool["tool_id"] for tool in selected}
    assert {"repo_analyzer_mock", "repo_reporter_mock"} <= tool_ids
    assert missing == []


def test_select_tools_tracks_missing_capabilities():
    selected, missing = select_tools(["repo_read", "unavailable_capability"])
    assert any(tool["tool_id"] == "repo_analyzer_mock" for tool in selected)
    assert missing == ["unavailable_capability"]


def test_task_tools_endpoint_contract():
    tools = list_tools()
    assert len(tools) >= 2
    assert all({"tool_id", "name", "capabilities", "rationale"} <= set(tool.keys()) for tool in tools)
