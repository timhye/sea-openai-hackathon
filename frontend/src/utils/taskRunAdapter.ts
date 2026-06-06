import {
  ApprovalRequest,
  ExecutionArtifact,
  ExecutionStep,
  StepStatus,
  TaskRunEvent,
  TaskRunState,
} from "@/types/taskRun";

export function emptyTaskRunState(runId = ""): TaskRunState {
  return {
    run_id: runId,
    task: "",
    status: "received",
    intent: null,
    selected_tools: [],
    plan: { steps: [], rationale: "" },
    approvals: [],
    artifacts: [],
    result: null,
    missing_capabilities: [],
    errors: [],
    follow_up_of: null,
    conversation: [],
    debug: null,
    lastSeq: -1,
  };
}

export function applyTaskRunEvent(
  state: TaskRunState,
  event: TaskRunEvent,
): TaskRunState {
  if (event.seq <= state.lastSeq) return state;

  switch (event.type) {
    case "snapshot":
      return {
        ...event.data,
        lastSeq: event.seq,
      };

    case "step_updated":
      return withSeq(
        {
          ...state,
          plan: {
            ...state.plan,
            steps: updateStep(state.plan.steps, event.data.step_id, {
              status: event.data.status,
            }),
          },
        },
        event.seq,
      );

    case "step_failed":
      return withSeq(
        {
          ...state,
          plan: {
            ...state.plan,
            steps: updateStep(state.plan.steps, event.data.step_id, {
              status: "failed",
            }),
          },
          errors: upsertError(state.errors, event.data),
        },
        event.seq,
      );

    case "approval_required":
      return withSeq(
        {
          ...state,
          status: "awaiting_approval",
          approvals: upsertApproval(state.approvals, event.data),
          plan: {
            ...state.plan,
            steps: updateStep(state.plan.steps, event.data.step_id, {
              status: "awaiting_approval",
              requires_approval: true,
              risk_level: event.data.risk_level,
            }),
          },
        },
        event.seq,
      );

    case "approval_resolved":
      return withSeq(
        {
          ...state,
          approvals: upsertApproval(state.approvals, event.data),
          plan: {
            ...state.plan,
            steps: updateStep(state.plan.steps, event.data.step_id, {
              status: event.data.status === "rejected" ? "skipped" : "pending",
            }),
          },
        },
        event.seq,
      );

    case "artifact_created":
      return withSeq(
        {
          ...state,
          artifacts: upsertArtifact(state.artifacts, event.data),
        },
        event.seq,
      );

    case "conversation_appended":
      return withSeq(
        {
          ...state,
          conversation: [...state.conversation, event.data],
        },
        event.seq,
      );

    case "debug_updated":
      return withSeq(
        {
          ...state,
          debug: mergeDebugInfo(state.debug, event.data),
        },
        event.seq,
      );

    case "task_status":
      return withSeq({ ...state, status: event.data.status }, event.seq);

    case "task_completed":
      return withSeq(
        {
          ...state,
          status: event.data.status,
          result: event.data.result,
          artifacts: event.data.result
            ? mergeArtifacts(state.artifacts, event.data.result.artifacts)
            : state.artifacts,
        },
        event.seq,
      );

    case "task_failed":
      return withSeq(
        {
          ...state,
          status: event.data.status,
          errors: event.data.errors,
        },
        event.seq,
      );
  }
}

function mergeDebugInfo(
  current: TaskRunState["debug"],
  patch: Partial<NonNullable<TaskRunState["debug"]>>,
): TaskRunState["debug"] {
  if (!current) {
    return {
      trace_name: patch.trace_name ?? "task_run",
      prompt_source: patch.prompt_source ?? { type: "inline", label: "inline prompt" },
      planner_rationale: patch.planner_rationale ?? "",
      selected_tools: patch.selected_tools ?? [],
      step_logs: patch.step_logs ?? [],
      errors: patch.errors ?? [],
      metadata: patch.metadata ?? {
        run_id: "",
        selected_tool_ids: [],
        approval_count: 0,
        artifact_count: 0,
        final_status: "received",
      },
    };
  }

  return {
    ...current,
    ...patch,
    selected_tools: patch.selected_tools ?? current.selected_tools,
    step_logs: patch.step_logs
      ? [...current.step_logs, ...patch.step_logs]
      : current.step_logs,
    errors: patch.errors ?? current.errors,
    metadata: patch.metadata ? { ...current.metadata, ...patch.metadata } : current.metadata,
  };
}

export function applyTaskRunEvents(events: TaskRunEvent[]): TaskRunState {
  return events.reduce(applyTaskRunEvent, emptyTaskRunState());
}

export function getRunnableSteps(state: TaskRunState): ExecutionStep[] {
  const completedStepIds = new Set(
    state.plan.steps
      .filter((step) => step.status === "completed")
      .map((step) => step.id),
  );

  return state.plan.steps.filter((step) => {
    if (step.status !== "pending") return false;
    if (step.requires_approval) return false;
    return step.depends_on.every((dependency) => completedStepIds.has(dependency));
  });
}

function withSeq(state: TaskRunState, seq: number): TaskRunState {
  return { ...state, lastSeq: seq };
}

function updateStep(
  steps: ExecutionStep[],
  stepId: string,
  patch: Partial<Pick<ExecutionStep, "status" | "requires_approval" | "risk_level">>,
): ExecutionStep[] {
  return steps.map((step) =>
    step.id === stepId
      ? {
          ...step,
          ...definedValues(patch),
        }
      : step,
  );
}

function definedValues<T extends Record<string, unknown>>(value: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(value).filter(([, item]) => item !== undefined),
  ) as Partial<T>;
}

function upsertApproval(
  approvals: ApprovalRequest[],
  approval: ApprovalRequest,
): ApprovalRequest[] {
  if (!approvals.some((item) => item.id === approval.id)) {
    return [...approvals, approval];
  }

  return approvals.map((item) => (item.id === approval.id ? approval : item));
}

function upsertArtifact(
  artifacts: ExecutionArtifact[],
  artifact: ExecutionArtifact,
): ExecutionArtifact[] {
  if (!artifacts.some((item) => item.id === artifact.id)) {
    return [...artifacts, artifact];
  }

  return artifacts.map((item) => (item.id === artifact.id ? artifact : item));
}

function mergeArtifacts(
  existing: ExecutionArtifact[],
  incoming: ExecutionArtifact[],
): ExecutionArtifact[] {
  return incoming.reduce(upsertArtifact, existing);
}

function upsertError(
  errors: Array<{ step_id?: string; message: string }>,
  error: { step_id?: string; message: string },
): Array<{ step_id?: string; message: string }> {
  if (!error.step_id) return [...errors, error];
  if (!errors.some((item) => item.step_id === error.step_id)) {
    return [...errors, error];
  }

  return errors.map((item) => (item.step_id === error.step_id ? error : item));
}
