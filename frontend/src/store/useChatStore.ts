"use client";

import { create } from "zustand";
import {
  ChatMessage,
  ConceptGraph,
  ConceptNode,
  GraphViewState,
} from "@/types/conceptGraph";
import {
  ApprovalRequest,
  ExecutionArtifact,
  ExecutionPlan,
  ExecutionStep,
  TaskIntent,
  TaskResult,
  TaskRunEvent,
  TaskRunSnapshot,
  TaskRunState,
  TaskStatus,
  ToolSelection,
} from "@/types/taskRun";
import {
  applyTaskRunEvent,
  emptyTaskRunState,
} from "@/utils/taskRunAdapter";

interface ChatState {
  messages: ChatMessage[];
  activeTaskRun: TaskRunState | null;
  activeRunId: string | null;
  status: TaskStatus;
  intent: TaskIntent | null;
  selectedTools: ToolSelection[];
  plan: ExecutionPlan | null;
  steps: ExecutionStep[];
  approvals: ApprovalRequest[];
  artifacts: ExecutionArtifact[];
  result: TaskResult | null;
  lastSeq: number;
  lifecyclePhase: "idle" | "working" | "awaiting_approval" | "complete" | "failed";
  graphStatus: string;
  activeGraph: ConceptGraph | null;
  graphView: GraphViewState | null;
  selectedNode: ConceptNode | null;
  isDrawerOpen: boolean;
  submitTopic: (task: string) => Promise<void>;
  submitTask: (task: string) => Promise<void>;
  approveRequest: (approvalId: string) => Promise<void>;
  rejectRequest: (approvalId: string) => Promise<void>;
  openNode: (node: ConceptNode) => void;
  closeDrawer: () => void;
  clearSelectedNode: () => void;
  resetGraphView: () => void;
  goBackGraphView: () => void;
  restoreGraphView: (graphView?: GraphViewState, citedNodeIds?: string[]) => void;
  focusNode: (nodeId: string) => void;
  expandNode: (node: ConceptNode) => Promise<void>;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

let activeEventSource: EventSource | null = null;

function makeId() {
  return crypto.randomUUID();
}

function updateAssistantMessage(
  messages: ChatMessage[],
  id: string,
  patch: Partial<Extract<ChatMessage, { role: "assistant" }>>,
): ChatMessage[] {
  return messages.map((message) =>
    message.id === id && message.role === "assistant"
      ? { ...message, ...patch, role: "assistant" }
      : message,
  );
}

function taskFields(run: TaskRunState | null) {
  return {
    activeTaskRun: run,
    activeRunId: run?.run_id ?? null,
    status: run?.status ?? "received",
    intent: run?.intent ?? null,
    selectedTools: run?.selected_tools ?? [],
    plan: run?.plan ?? null,
    steps: run?.plan.steps ?? [],
    approvals: run?.approvals ?? [],
    artifacts: run?.artifacts ?? [],
    result: run?.result ?? null,
    lastSeq: run?.lastSeq ?? -1,
  };
}

function lifecycleForStatus(status: TaskStatus): ChatState["lifecyclePhase"] {
  if (status === "awaiting_approval") return "awaiting_approval";
  if (status === "completed") return "complete";
  if (status === "failed" || status === "cancelled") return "failed";
  if (status === "planning" || status === "executing") return "working";
  return "idle";
}

function statusText(status: TaskStatus) {
  const labels: Record<TaskStatus, string> = {
    received: "Ready",
    planning: "Planning task...",
    awaiting_approval: "Waiting for approval",
    executing: "Executing task...",
    completed: "Task complete",
    failed: "Task failed",
    cancelled: "Task cancelled",
  };
  return labels[status];
}

async function responseJson<T>(response: Response): Promise<T> {
  if (response.ok) return (await response.json()) as T;

  try {
    const data = (await response.json()) as { detail?: unknown };
    if (typeof data.detail === "string") {
      throw new Error(data.detail);
    }
  } catch (error) {
    if (error instanceof Error && error.message) throw error;
  }

  throw new Error(`Request failed (${response.status})`);
}

function closeActiveStream() {
  activeEventSource?.close();
  activeEventSource = null;
}

export const useChatStore = create<ChatState>((set, get) => ({
  messages: [
    {
      id: "welcome",
      role: "assistant",
      content: "Describe a task and I'll plan the tools, run safe steps, and pause for risky approvals.",
    },
  ],
  activeTaskRun: null,
  activeRunId: null,
  status: "received",
  intent: null,
  selectedTools: [],
  plan: null,
  steps: [],
  approvals: [],
  artifacts: [],
  result: null,
  lastSeq: -1,
  lifecyclePhase: "idle",
  graphStatus: "Ready",
  activeGraph: null,
  graphView: null,
  selectedNode: null,
  isDrawerOpen: false,

  submitTopic: async (task: string) => get().submitTask(task),

  submitTask: async (task: string) => {
    const cleanTask = task.trim();
    if (!cleanTask) return;

    closeActiveStream();

    const userMessage: ChatMessage = {
      id: makeId(),
      role: "user",
      content: cleanTask,
    };
    const workingMessage: ChatMessage = {
      id: makeId(),
      role: "assistant",
      isWorking: true,
      content: "Planning task...",
    };

    set((state) => ({
      messages: [...state.messages, userMessage, workingMessage],
      ...taskFields(emptyTaskRunState()),
      lifecyclePhase: "working",
      graphStatus: "Planning task...",
    }));

    try {
      const response = await fetch(`${API_BASE}/tasks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ task: cleanTask }),
      });
      const snapshot = await responseJson<TaskRunSnapshot>(response);
      const initialRun = applyTaskRunEvent(emptyTaskRunState(snapshot.run_id), {
        type: "snapshot",
        seq: 0,
        run_id: snapshot.run_id,
        data: snapshot,
      });

      set({
        ...taskFields(initialRun),
        lifecyclePhase: lifecycleForStatus(initialRun.status),
        graphStatus: statusText(initialRun.status),
      });

      activeEventSource = new EventSource(`${API_BASE}/tasks/${snapshot.run_id}/stream`);
      activeEventSource.onmessage = (message) => {
        const event = JSON.parse(message.data) as TaskRunEvent;

        set((state) => {
          const currentRun =
            state.activeTaskRun ?? emptyTaskRunState(snapshot.run_id);
          const nextRun = applyTaskRunEvent(currentRun, event);
          const updates: Partial<ChatState> = {
            ...taskFields(nextRun),
            lifecyclePhase: lifecycleForStatus(nextRun.status),
            graphStatus: statusText(nextRun.status),
          };

          if (event.type === "task_completed") {
            closeActiveStream();
            updates.messages = updateAssistantMessage(state.messages, workingMessage.id, {
              isWorking: false,
              content: event.data.result?.summary ?? "Task complete.",
            });
          } else if (event.type === "task_failed") {
            closeActiveStream();
            updates.messages = updateAssistantMessage(state.messages, workingMessage.id, {
              isWorking: false,
              content: event.data.errors[0]?.message ?? "Task failed.",
            });
          } else if (event.type === "approval_required") {
            updates.messages = updateAssistantMessage(state.messages, workingMessage.id, {
              isWorking: false,
              content: "Approval required before the next risky step can run.",
            });
          }

          return updates as ChatState;
        });
      };

      activeEventSource.onerror = () => {
        closeActiveStream();
        set((state) => ({
          lifecyclePhase: "failed",
          graphStatus: "Stream disconnected",
          messages: updateAssistantMessage(state.messages, workingMessage.id, {
            isWorking: false,
            content: "The task stream disconnected before completion.",
          }),
        }));
      };
    } catch (error) {
      closeActiveStream();
      set((state) => ({
        lifecyclePhase: "failed",
        graphStatus: "Task failed",
        messages: updateAssistantMessage(state.messages, workingMessage.id, {
          isWorking: false,
          content: error instanceof Error ? error.message : "Unable to start task.",
        }),
      }));
    }
  },

  approveRequest: async (approvalId: string) => {
    await resolveApproval(get().activeRunId, approvalId, "approved", set);
  },

  rejectRequest: async (approvalId: string) => {
    await resolveApproval(get().activeRunId, approvalId, "rejected", set);
  },

  openNode: () => {},
  closeDrawer: () => {},
  clearSelectedNode: () => {},
  resetGraphView: () => {},
  goBackGraphView: () => {},
  restoreGraphView: () => {},
  focusNode: () => {},
  expandNode: async () => {},
}));

async function resolveApproval(
  runId: string | null,
  approvalId: string,
  decision: "approved" | "rejected",
  set: (state: Partial<ChatState>) => void,
) {
  if (!runId) return;

  const response = await fetch(`${API_BASE}/tasks/${runId}/approvals/${approvalId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision }),
  });
  const snapshot = await responseJson<TaskRunSnapshot>(response);
  const nextRun = applyTaskRunEvent(emptyTaskRunState(snapshot.run_id), {
    type: "snapshot",
    seq: 0,
    run_id: snapshot.run_id,
    data: snapshot,
  });

  set({
    ...taskFields(nextRun),
    lifecyclePhase: lifecycleForStatus(nextRun.status),
    graphStatus: statusText(nextRun.status),
  });
}
