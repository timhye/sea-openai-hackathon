from __future__ import annotations

from typing import Any

from app.agents.expansion import expansion_node
from app.agents.research import research_node
from app.config import Settings, settings
from app.pipeline_graph import map_results_node
from app.state import PipelineState


async def run_agent_pipeline(
    state: PipelineState,
    *,
    runtime_settings: Settings | None = None,
    client: Any | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Run research, expansion, and deterministic result mapping."""
    active_settings = runtime_settings or settings
    research_update = await research_node(
        state,
        client=client,
        runtime_settings=active_settings,
    )
    expansion_update = await expansion_node(
        {**state, **research_update},
        client=client,
        runtime_settings=active_settings,
    )
    return map_results_node({**state, **research_update, **expansion_update})
