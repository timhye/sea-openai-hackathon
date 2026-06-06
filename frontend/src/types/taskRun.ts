export type TaskStatus =
  | "received"
  | "planning"
  | "awaiting_approval"
  | "executing"
  | "completed"
  | "failed"
  | "cancelled";

export type StepStatus =
  | "pending"
  | "running"
  | "blocked"
  | "awaiting_approval"
  | "completed"
  | "failed"
  | "skipped";

export type ToolRiskLevel = "low" | "medium" | "high";

export type ArtifactType =
  | "text"
  | "markdown"
  | "json"
  | "table"
  | "file"
  | "link"
  | "chart"
  | "tool_log";

export interface ToolSelection {
  tool_id: string;
  reason: string;
  required_capabilities: string[];
}

export interface TaskIntent {
  task: string;
  summary: string;
  required_capabilities: string[];
}

export interface ExecutionStep {
  id: string;
  title: string;
  description: string;
  tool_id?: string | null;
  input: Record<string, unknown>;
  depends_on: string[];
  status: StepStatus;
  risk_level: ToolRiskLevel;
  requires_approval: boolean;
}

export interface ExecutionPlan {
  steps: ExecutionStep[];
  rationale: string;
}

export interface ApprovalRequest {
  id: string;
  step_id: string;
  tool_id?: string | null;
  reason: string;
  risk_level: ToolRiskLevel;
  status: string;
}

export interface ExecutionArtifact {
  id: string;
  type: ArtifactType;
  title: string;
  data: Record<string, unknown> | unknown[] | string | number | boolean | null;
  step_id: string;
}

export interface TaskResult {
  summary: string;
  artifacts: ExecutionArtifact[];
  key_artifact_ids: string[];
  next_actions: string[];
}

export interface ConversationTurn {
  id: string;
  run_id: string;
  role: "user" | "assistant";
  content: string;
}

export interface TaskPromptSource {
  type: "inline" | "prompt_file";
  label: string;
  path?: string | null;
}

export interface TaskStepLog {
  step_id?: string | null;
  span_name: string;
  message: string;
  status?: StepStatus | TaskStatus | null;
  metadata: Record<string, unknown>;
}

export interface TaskTraceMetadata {
  run_id: string;
  selected_tool_ids: string[];
  approval_count: number;
  artifact_count: number;
  final_status: TaskStatus;
}

export interface TaskDebugInfo {
  trace_name: "task_run" | "task_message";
  prompt_source: TaskPromptSource;
  planner_rationale: string;
  selected_tools: ToolSelection[];
  step_logs: TaskStepLog[];
  errors: Array<{ step_id?: string; message: string }>;
  metadata: TaskTraceMetadata;
}

export interface TaskRunSnapshot {
  run_id: string;
  task: string;
  status: TaskStatus;
  intent: TaskIntent | null;
  selected_tools: ToolSelection[];
  plan: ExecutionPlan;
  approvals: ApprovalRequest[];
  artifacts: ExecutionArtifact[];
  result: TaskResult | null;
  missing_capabilities: string[];
  errors: Array<{ step_id?: string; message: string }>;
  follow_up_of?: string | null;
  conversation: ConversationTurn[];
  debug: TaskDebugInfo | null;
}

export type TaskRunEvent =
  | {
      type: "snapshot";
      seq: number;
      run_id: string;
      data: TaskRunSnapshot;
    }
  | {
      type: "step_updated";
      seq: number;
      run_id: string;
      data: { step_id: string; status?: StepStatus };
    }
  | {
      type: "step_failed";
      seq: number;
      run_id: string;
      data: { step_id: string; message: string };
    }
  | {
      type: "approval_required";
      seq: number;
      run_id: string;
      data: ApprovalRequest;
    }
  | {
      type: "approval_resolved";
      seq: number;
      run_id: string;
      data: ApprovalRequest;
    }
  | {
      type: "artifact_created";
      seq: number;
      run_id: string;
      data: ExecutionArtifact;
    }
  | {
      type: "conversation_appended";
      seq: number;
      run_id: string;
      data: ConversationTurn;
    }
  | {
      type: "debug_updated";
      seq: number;
      run_id: string;
      data: Partial<TaskDebugInfo>;
    }
  | {
      type: "task_status";
      seq: number;
      run_id: string;
      data: { status: TaskStatus };
    }
  | {
      type: "task_completed";
      seq: number;
      run_id: string;
      data: { status: "completed"; result: TaskResult | null };
    }
  | {
      type: "task_failed";
      seq: number;
      run_id: string;
      data: { status: "failed"; errors: Array<{ step_id?: string; message: string }> };
    };

export type TaskRunState = TaskRunSnapshot & {
  lastSeq: number;
};
