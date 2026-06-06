from __future__ import annotations

from typing import Any

from app.task_schemas import ArtifactType, ExecutionArtifact


def artifacts_from_tool_output(
    *,
    step_id: str,
    tool_id: str,
    output: dict[str, Any],
) -> list[ExecutionArtifact]:
    artifacts: list[ExecutionArtifact] = []
    declared_artifact = output.get("artifact")

    if isinstance(declared_artifact, dict):
        artifact_type = ArtifactType(declared_artifact.get("type", ArtifactType.json.value))
        artifacts.append(
            ExecutionArtifact(
                id=f"{step_id}_{artifact_type.value}",
                type=artifact_type,
                title=str(declared_artifact.get("title") or f"{tool_id} artifact"),
                data=declared_artifact.get("data"),
                step_id=step_id,
            )
        )

    artifacts.append(
        ExecutionArtifact(
            id=f"{step_id}_tool_log",
            type=ArtifactType.tool_log,
            title=f"{tool_id} output",
            data=output,
            step_id=step_id,
        )
    )
    return artifacts
