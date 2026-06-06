"use client";

import { Activity } from "lucide-react";
import { TaskRunState } from "@/types/taskRun";
import { ApprovalPanel } from "@/components/ApprovalPanel";
import { ArtifactPanel } from "@/components/ArtifactPanel";
import { ExecutionTimeline } from "@/components/ExecutionTimeline";
import { TaskResultPanel } from "@/components/TaskResultPanel";
import { ToolSelectionList } from "@/components/ToolSelectionList";

export function ExecutionRunPanel({ run }: { run: TaskRunState }) {
  return (
    <article className="flex h-full min-h-0 flex-col overflow-hidden rounded-[32px] border border-slate-200/90 bg-gradient-to-b from-white to-slate-50 shadow-2xl shadow-slate-900/10">
      <header className="border-b border-slate-200/80 px-6 py-5">
        <div className="mb-2 flex items-center gap-2 text-xs font-extrabold uppercase tracking-[0.18em] text-indigo-600">
          <Activity size={15} />
          Run progress
        </div>
        <h2 className="text-xl font-semibold tracking-tight text-slate-950">
          {run.intent?.summary || run.task}
        </h2>
        <div className="mt-3 flex flex-wrap gap-2">
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-700">
            {run.status.replace(/_/g, " ")}
          </span>
          <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-700">
            {run.plan.steps.length} steps
          </span>
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-700">
            seq {run.lastSeq}
          </span>
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto">
        <ToolSelectionList tools={run.selected_tools} />
        <ExecutionTimeline steps={run.plan.steps} />
        <ApprovalPanel approvals={run.approvals} steps={run.plan.steps} />
        <ArtifactPanel artifacts={run.artifacts} />
        <TaskResultPanel result={run.result} />
      </div>
    </article>
  );
}
