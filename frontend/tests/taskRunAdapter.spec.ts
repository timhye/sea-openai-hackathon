import { expect, test } from "@playwright/test";

import { TaskRunEvent, TaskRunSnapshot } from "../src/types/taskRun";
import {
  applyTaskRunEvent,
  applyTaskRunEvents,
  emptyTaskRunState,
  getRunnableSteps,
} from "../src/utils/taskRunAdapter";

const baseSnapshot: TaskRunSnapshot = {
  run_id: "run_multi_tool",
  task: "Inspect the repo and write a report.",
  status: "executing",
  intent: {
    task: "Inspect the repo and write a report.",
    summary: "Inspect the repo and write a report.",
    required_capabilities: ["repo.read", "report.write"],
  },
  selected_tools: [
    {
      tool_id: "repo_analyzer_mock",
      reason: "Provides repo.read for this task.",
      required_capabilities: ["repo.read"],
    },
    {
      tool_id: "report_writer_mock",
      reason: "Provides report.write for this task.",
      required_capabilities: ["report.write"],
    },
  ],
  plan: {
    rationale: "Analyze before writing.",
    steps: [
      {
        id: "inspect_repo",
        title: "Inspect repository",
        description: "Summarize source tree shape.",
        tool_id: "repo_analyzer_mock",
        input: { path: "backend" },
        depends_on: [],
        status: "completed",
        risk_level: "low",
        requires_approval: false,
      },
      {
        id: "write_report",
        title: "Write report",
        description: "Create a concise report.",
        tool_id: "report_writer_mock",
        input: { title: "Task Agent Report" },
        depends_on: ["inspect_repo"],
        status: "pending",
        risk_level: "low",
        requires_approval: false,
      },
    ],
  },
  approvals: [],
  artifacts: [],
  result: null,
  missing_capabilities: [],
  errors: [],
  follow_up_of: null,
  conversation: [
    {
      id: "turn_1",
      run_id: "run_multi_tool",
      role: "user",
      content: "Inspect the repo and write a report.",
    },
  ],
};

const snapshotEvent: TaskRunEvent = {
  type: "snapshot",
  seq: 0,
  run_id: "run_multi_tool",
  data: baseSnapshot,
};

test("snapshot initializes task run state", () => {
  const state = applyTaskRunEvent(emptyTaskRunState(), snapshotEvent);

  expect(state.run_id).toBe("run_multi_tool");
  expect(state.status).toBe("executing");
  expect(state.plan.steps.map((step) => step.id)).toEqual([
    "inspect_repo",
    "write_report",
  ]);
  expect(state.lastSeq).toBe(0);
});

test("step updates preserve plan order and unlock runnable work", () => {
  const state = applyTaskRunEvents([
    snapshotEvent,
    {
      type: "step_updated",
      seq: 1,
      run_id: "run_multi_tool",
      data: { step_id: "write_report", status: "running" },
    },
  ]);

  expect(state.plan.steps.map((step) => step.id)).toEqual([
    "inspect_repo",
    "write_report",
  ]);
  expect(state.plan.steps[1].status).toBe("running");
  expect(getRunnableSteps(applyTaskRunEvent(emptyTaskRunState(), snapshotEvent))).toEqual([
    expect.objectContaining({ id: "write_report" }),
  ]);
});

test("approval event records pending approval and blocks the step", () => {
  const state = applyTaskRunEvents([
    snapshotEvent,
    {
      type: "approval_required",
      seq: 1,
      run_id: "run_multi_tool",
      data: {
        id: "approval_send_update",
        step_id: "write_report",
        tool_id: "message_sender_mock",
        reason: "Outbound messages require user approval.",
        risk_level: "high",
        status: "pending",
      },
    },
  ]);

  expect(state.status).toBe("awaiting_approval");
  expect(state.approvals).toHaveLength(1);
  expect(state.plan.steps[1]).toEqual(
    expect.objectContaining({
      status: "awaiting_approval",
      requires_approval: true,
      risk_level: "high",
    }),
  );
  expect(getRunnableSteps(state)).toEqual([]);
});

test("approval resolution updates approval state and rejected step status", () => {
  const state = applyTaskRunEvents([
    snapshotEvent,
    {
      type: "approval_required",
      seq: 1,
      run_id: "run_multi_tool",
      data: {
        id: "approval_send_update",
        step_id: "write_report",
        tool_id: "message_sender_mock",
        reason: "Outbound messages require user approval.",
        risk_level: "high",
        status: "pending",
      },
    },
    {
      type: "approval_resolved",
      seq: 2,
      run_id: "run_multi_tool",
      data: {
        id: "approval_send_update",
        step_id: "write_report",
        tool_id: "message_sender_mock",
        reason: "Outbound messages require user approval.",
        risk_level: "high",
        status: "rejected",
      },
    },
  ]);

  expect(state.approvals[0].status).toBe("rejected");
  expect(state.plan.steps[1].status).toBe("skipped");
});

test("artifact events upsert deterministic artifacts", () => {
  const artifactEvent: TaskRunEvent = {
    type: "artifact_created",
    seq: 1,
    run_id: "run_multi_tool",
    data: {
      id: "artifact_report",
      type: "markdown",
      title: "Task Agent Report",
      data: "- Schemas exist",
      step_id: "write_report",
    },
  };

  const state = applyTaskRunEvents([snapshotEvent, artifactEvent, artifactEvent]);

  expect(state.artifacts).toEqual([
    expect.objectContaining({ id: "artifact_report", title: "Task Agent Report" }),
  ]);
});

test("conversation events append follow-up turns separately from artifacts", () => {
  const state = applyTaskRunEvents([
    snapshotEvent,
    {
      type: "conversation_appended",
      seq: 1,
      run_id: "run_multi_tool",
      data: {
        id: "turn_2",
        run_id: "run_multi_tool",
        role: "user",
        content: "Revise that report to focus on approval risks.",
      },
    },
    {
      type: "artifact_created",
      seq: 2,
      run_id: "run_multi_tool",
      data: {
        id: "artifact_refined_report",
        type: "report",
        title: "Refined Task Agent Report",
        data: "- Approval risk",
        step_id: "write_report",
      },
    },
  ]);

  expect(state.conversation.map((turn) => turn.content)).toEqual([
    "Inspect the repo and write a report.",
    "Revise that report to focus on approval risks.",
  ]);
  expect(state.artifacts).toEqual([
    expect.objectContaining({ id: "artifact_refined_report" }),
  ]);
});

test("older events are ignored after reconnect snapshot", () => {
  const state = applyTaskRunEvents([
    { ...snapshotEvent, seq: 5 },
    {
      type: "step_updated",
      seq: 3,
      run_id: "run_multi_tool",
      data: { step_id: "write_report", status: "completed" },
    },
  ]);

  expect(state.lastSeq).toBe(5);
  expect(state.plan.steps[1].status).toBe("pending");
});

test("failed event records terminal status and errors", () => {
  const state = applyTaskRunEvents([
    snapshotEvent,
    {
      type: "step_failed",
      seq: 1,
      run_id: "run_multi_tool",
      data: { step_id: "write_report", message: "Tool failed." },
    },
    {
      type: "task_failed",
      seq: 2,
      run_id: "run_multi_tool",
      data: {
        status: "failed",
        errors: [{ step_id: "write_report", message: "Tool failed." }],
      },
    },
  ]);

  expect(state.status).toBe("failed");
  expect(state.plan.steps[1].status).toBe("failed");
  expect(state.errors).toEqual([
    { step_id: "write_report", message: "Tool failed." },
  ]);
});
