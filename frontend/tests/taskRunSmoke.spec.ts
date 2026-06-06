import { expect, test } from "@playwright/test";

import { TaskRunEvent, TaskRunSnapshot } from "../src/types/taskRun";
import { applyTaskRunEvents } from "../src/utils/taskRunAdapter";

function snapshot(
  patch: Partial<TaskRunSnapshot> & Pick<TaskRunSnapshot, "run_id" | "task">,
): TaskRunEvent {
  return {
    type: "snapshot",
    seq: 0,
    run_id: patch.run_id,
    data: {
      status: "executing",
      intent: {
        task: patch.task,
        summary: patch.task,
        required_capabilities: [],
      },
      selected_tools: [],
      plan: { rationale: "smoke", steps: [] },
      approvals: [],
      artifacts: [],
      result: null,
      missing_capabilities: [],
      errors: [],
      follow_up_of: null,
      conversation: [],
      debug: null,
      ...patch,
    },
  };
}

test("smoke: simple read-only task reaches completed result", () => {
  const state = applyTaskRunEvents([
    snapshot({
      run_id: "read_only",
      task: "Summarize this repo structure.",
      selected_tools: [
        {
          tool_id: "repo_analyzer_mock",
          reason: "Provides repo.read for this task.",
          required_capabilities: ["repo.read"],
        },
      ],
      plan: {
        rationale: "smoke",
        steps: [
          {
            id: "repo",
            title: "Inspect repository",
            description: "Inspect repository",
            tool_id: "repo_analyzer_mock",
            input: {},
            depends_on: [],
            status: "pending",
            risk_level: "low",
            requires_approval: false,
          },
        ],
      },
    }),
    {
      type: "step_updated",
      seq: 1,
      run_id: "read_only",
      data: { step_id: "repo", status: "completed" },
    },
    {
      type: "artifact_created",
      seq: 2,
      run_id: "read_only",
      data: {
        id: "artifact_repo",
        type: "tool_log",
        title: "Inspect repository",
        data: { summary: "Analyzed files." },
        step_id: "repo",
      },
    },
    {
      type: "task_completed",
      seq: 3,
      run_id: "read_only",
      data: {
        status: "completed",
        result: {
          summary: "Completed 1 step(s).",
          artifacts: [],
          key_artifact_ids: [],
          next_actions: ["Review generated artifacts."],
        },
      },
    },
  ]);

  expect(state.status).toBe("completed");
  expect(state.selected_tools[0].tool_id).toBe("repo_analyzer_mock");
  expect(state.artifacts).toHaveLength(1);
});

test("smoke: approval request can be rejected without artifact for risky step", () => {
  const state = applyTaskRunEvents([
    snapshot({
      run_id: "approval",
      task: "Draft and send a message to the team.",
      plan: {
        rationale: "smoke",
        steps: [
          {
            id: "send",
            title: "Send message",
            description: "Send message",
            tool_id: "message_sender_mock",
            input: { recipient: "demo@example.com" },
            depends_on: [],
            status: "pending",
            risk_level: "high",
            requires_approval: true,
          },
        ],
      },
    }),
    {
      type: "approval_required",
      seq: 1,
      run_id: "approval",
      data: {
        id: "approval_send",
        step_id: "send",
        tool_id: "message_sender_mock",
        reason: "Requires approval.",
        risk_level: "high",
        status: "pending",
      },
    },
    {
      type: "approval_resolved",
      seq: 2,
      run_id: "approval",
      data: {
        id: "approval_send",
        step_id: "send",
        tool_id: "message_sender_mock",
        reason: "Requires approval.",
        risk_level: "high",
        status: "rejected",
      },
    },
    {
      type: "task_failed",
      seq: 3,
      run_id: "approval",
      data: {
        status: "failed",
        errors: [{ step_id: "send", message: "Approval rejected." }],
      },
    },
  ]);

  expect(state.status).toBe("failed");
  expect(state.approvals[0].status).toBe("rejected");
  expect(state.plan.steps[0].status).toBe("skipped");
});

test("smoke: missing capability and failed tool surface errors", () => {
  const missing = applyTaskRunEvents([
    snapshot({
      run_id: "missing_capability",
      task: "Book a flight.",
      status: "failed",
      missing_capabilities: ["travel.book"],
      errors: [{ message: "Missing required capability." }],
    }),
  ]);
  const failed = applyTaskRunEvents([
    snapshot({
      run_id: "failed_tool",
      task: "Read missing.env and summarize it.",
      status: "failed",
      plan: {
        rationale: "smoke",
        steps: [
          {
            id: "read_missing",
            title: "Read file",
            description: "Read file",
            tool_id: "file_reader_mock",
            input: { path: "missing.env" },
            depends_on: [],
            status: "failed",
            risk_level: "low",
            requires_approval: false,
          },
        ],
      },
      errors: [{ step_id: "read_missing", message: "missing.env was not found." }],
    }),
  ]);

  expect(missing.missing_capabilities).toEqual(["travel.book"]);
  expect(failed.plan.steps[0].status).toBe("failed");
  expect(failed.errors[0].message).toBe("missing.env was not found.");
});
