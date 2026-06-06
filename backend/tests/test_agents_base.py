from __future__ import annotations

import pytest

from app.agents.base import (
    LiveAgentUnavailable,
    build_system_prompt,
    get_client,
    load_prompt,
    strip_json_fences,
)
from app.config import load_settings


def test_strip_json_fences() -> None:
    assert strip_json_fences("```json\n{\"ok\": true}\n```") == "{\"ok\": true}"


def test_load_prompt_from_txt_assets() -> None:
    prompt = load_prompt("research", "v1_l2")

    assert "research agent" in prompt.lower()


def test_build_system_prompt_includes_shared_sections() -> None:
    prompt = build_system_prompt(
        "expansion",
        "v1_l2",
        shared=("edge_types", "support_levels"),
    )

    assert "Edge types" in prompt
    assert "Support levels" in prompt
    assert "expansion agent" in prompt


def test_get_client_requires_openai_key() -> None:
    with pytest.raises(LiveAgentUnavailable):
        get_client(load_settings(openai_api_key=""))
