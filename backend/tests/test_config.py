from __future__ import annotations

from app.config import load_settings


def test_settings_import_without_openai_key() -> None:
    settings = load_settings(openai_api_key="")

    assert settings.openai_api_key == ""
    assert settings.max_depth == 3
    assert settings.query_history_turns == 3
    assert settings.agent_mode == "deterministic"


def test_settings_accept_safe_overrides() -> None:
    settings = load_settings(max_depth=4, bfs_k=3, query_top_k=2, agent_mode="openai")

    assert settings.max_depth == 4
    assert settings.bfs_k == 3
    assert settings.query_top_k == 2
    assert settings.agent_mode == "openai"
