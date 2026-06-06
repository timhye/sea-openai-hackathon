from __future__ import annotations

import re
from pathlib import Path

from openai import AsyncOpenAI

from app.config import Settings, settings


PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


class LiveAgentUnavailable(ValueError):
    """Raised when live OpenAI-backed agents cannot run."""


def strip_json_fences(text: str) -> str:
    """Remove common fenced-code wrappers around JSON."""
    stripped = text.strip()
    stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
    stripped = re.sub(r"\s*```$", "", stripped)
    return stripped.strip()


def load_prompt(agent: str, version: str) -> str:
    """Load a prompt from backend/prompts/<agent>/<version>."""
    prompt_base = PROMPTS_DIR / agent / version
    for suffix in (".txt", ".md"):
        path = prompt_base.with_suffix(suffix)
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
    raise FileNotFoundError(f"Prompt not found: {prompt_base}.[txt|md]")


def build_system_prompt(
    agent: str,
    version: str,
    shared: tuple[str, ...] = (),
) -> str:
    """Compose shared prompt preambles with an agent task prompt."""
    parts = [load_prompt("_shared", name) for name in shared]
    parts.append(load_prompt(agent, version))
    return "\n\n".join(part for part in parts if part)


def version_for_layer(layer: str) -> str:
    """Select the deepest defined prompt when the graph goes beyond L3."""
    return "v1_l2" if layer == "L2" else "v1_l3"


def get_client(runtime_settings: Settings | None = None) -> AsyncOpenAI:
    """Create an OpenAI async client for live agents."""
    active_settings = runtime_settings or settings
    if not active_settings.openai_api_key:
        raise LiveAgentUnavailable("MAKDS_OPENAI_API_KEY is required for openai agent mode.")
    return AsyncOpenAI(api_key=active_settings.openai_api_key)
