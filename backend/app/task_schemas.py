from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    received = "received"
    planning = "planning"
    awaiting_approval = "awaiting_approval"
    executing = "executing"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class StepStatus(str, Enum):
    pending = "pending"
    running = "running"
    blocked = "blocked"
    awaiting_approval = "awaiting_approval"
    completed = "completed"
    failed = "failed"
    skipped = "skipped"


class ToolRiskLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class ArtifactType(str, Enum):
    text = "text"
    markdown = "markdown"
    json = "json"
    table = "table"
    file = "file"
    link = "link"
    chart = "chart"
    tool_log = "tool_log"


class ToolDefinition(BaseModel):
    id: str
    name: str
    description: str
    capabilities: list[str]
    risk_level: ToolRiskLevel
    requires_approval: bool
    input_schema: dict[str, Any]


class ToolSelection(BaseModel):
    tool_id: str
    reason: str
    required_capabilities: list[str]


class ExecutionStep(BaseModel):
    id: str
    title: str
    description: str
    tool_id: str | None = None
    input: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)
    status: StepStatus = StepStatus.pending
    risk_level: ToolRiskLevel = ToolRiskLevel.low
    requires_approval: bool = False


class ExecutionPlan(BaseModel):
    steps: list[ExecutionStep]
    rationale: str


class ApprovalRequest(BaseModel):
    id: str
    step_id: str
    tool_id: str | None
    reason: str
    risk_level: ToolRiskLevel
    status: str = "pending"


class ExecutionArtifact(BaseModel):
    id: str
    type: ArtifactType
    title: str
    data: dict[str, Any] | list[Any] | str | int | float | bool | None
    step_id: str


class TaskResult(BaseModel):
    summary: str
    artifacts: list[ExecutionArtifact]
    key_artifact_ids: list[str] = Field(default_factory=list)
    next_actions: list[str]
