from __future__ import annotations

from enum import Enum
from typing import Any, Literal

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
    output_schema: dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: int = 30
    error_mapping: dict[str, str] = Field(default_factory=dict)
    secret_handling: str = "No connector secrets are required."


class ToolSelection(BaseModel):
    tool_id: str
    reason: str
    required_capabilities: list[str]


class TaskIntent(BaseModel):
    task: str
    summary: str
    required_capabilities: list[str] = Field(default_factory=list)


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


class ConversationRole(str, Enum):
    user = "user"
    assistant = "assistant"


class ConversationTurn(BaseModel):
    id: str
    run_id: str
    role: ConversationRole
    content: str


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
    artifacts: list[ExecutionArtifact] = Field(default_factory=list)
    key_artifact_ids: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)


class TaskPromptSource(BaseModel):
    type: Literal["inline", "prompt_file"]
    label: str
    path: str | None = None


class TaskStepLog(BaseModel):
    step_id: str | None = None
    span_name: str
    message: str
    status: StepStatus | TaskStatus | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TaskTraceMetadata(BaseModel):
    run_id: str
    selected_tool_ids: list[str]
    approval_count: int
    artifact_count: int
    final_status: TaskStatus


class TaskDebugInfo(BaseModel):
    trace_name: Literal["task_run", "task_message"]
    prompt_source: TaskPromptSource
    planner_rationale: str
    selected_tools: list[ToolSelection] = Field(default_factory=list)
    step_logs: list[TaskStepLog] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    metadata: TaskTraceMetadata


class TaskRunSnapshot(BaseModel):
    run_id: str
    task: str
    status: TaskStatus
    intent: TaskIntent | None = None
    selected_tools: list[ToolSelection] = Field(default_factory=list)
    plan: ExecutionPlan | None = None
    approvals: list[ApprovalRequest] = Field(default_factory=list)
    artifacts: list[ExecutionArtifact] = Field(default_factory=list)
    result: TaskResult | None = None
    missing_capabilities: list[str] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    follow_up_of: str | None = None
    conversation: list[ConversationTurn] = Field(default_factory=list)
    debug: TaskDebugInfo | None = None


class PlannerContext(BaseModel):
    run_id: str
    current_message: str
    prior_turns: list[ConversationTurn]
    artifacts: list[ExecutionArtifact]
    plan: ExecutionPlan | None = None
    result: TaskResult | None = None
    follow_up_of: str | None = None
