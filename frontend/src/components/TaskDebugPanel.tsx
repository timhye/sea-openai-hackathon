"use client";

import { AlertTriangle, Bug, FileText, ListChecks, Wrench } from "lucide-react";
import { TaskDebugInfo } from "@/types/taskRun";

interface TaskDebugPanelProps {
  debug: TaskDebugInfo | null;
}

export function TaskDebugPanel({ debug }: TaskDebugPanelProps) {
  if (!debug) return null;

  const promptSource =
    debug.prompt_source.type === "prompt_file"
      ? debug.prompt_source.path ?? debug.prompt_source.label
      : debug.prompt_source.label;

  return (
    <details className="rounded-lg border border-slate-200 bg-white text-sm text-slate-700 shadow-sm">
      <summary className="flex cursor-pointer items-center gap-2 px-4 py-3 font-semibold text-slate-900">
        <Bug size={16} aria-hidden="true" />
        Debug
      </summary>
      <div className="space-y-4 border-t border-slate-100 px-4 py-4">
        <section>
          <div className="mb-1 flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em] text-slate-400">
            <FileText size={14} aria-hidden="true" />
            Prompt
          </div>
          <p className="break-words text-slate-800">
            {debug.prompt_source.type}: {promptSource}
          </p>
        </section>

        <section>
          <div className="mb-1 flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em] text-slate-400">
            <ListChecks size={14} aria-hidden="true" />
            Planner rationale
          </div>
          <p className="whitespace-pre-wrap text-slate-800">
            {debug.planner_rationale || "No planner rationale recorded."}
          </p>
        </section>

        <section>
          <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em] text-slate-400">
            <Wrench size={14} aria-hidden="true" />
            Selected tools
          </div>
          <div className="space-y-2">
            {debug.selected_tools.length > 0 ? (
              debug.selected_tools.map((tool) => (
                <div key={tool.tool_id} className="rounded-md bg-slate-50 px-3 py-2">
                  <div className="font-semibold text-slate-900">{tool.tool_id}</div>
                  <div className="mt-1 text-slate-600">{tool.reason}</div>
                </div>
              ))
            ) : (
              <p className="text-slate-500">No tools selected.</p>
            )}
          </div>
        </section>

        <section>
          <div className="mb-2 text-xs font-bold uppercase tracking-[0.14em] text-slate-400">
            Step logs
          </div>
          <div className="space-y-2">
            {debug.step_logs.map((log, index) => (
              <div
                key={`${log.span_name}-${log.step_id ?? index}`}
                className="rounded-md bg-slate-50 px-3 py-2"
              >
                <div className="font-semibold text-slate-900">
                  {log.span_name}
                  {log.step_id ? ` / ${log.step_id}` : ""}
                </div>
                <div className="mt-1 text-slate-600">{log.message}</div>
              </div>
            ))}
          </div>
        </section>

        {debug.errors.length > 0 ? (
          <section>
            <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em] text-red-500">
              <AlertTriangle size={14} aria-hidden="true" />
              Errors
            </div>
            <div className="space-y-2">
              {debug.errors.map((error, index) => (
                <div
                  key={`${error.step_id ?? "task"}-${index}`}
                  className="rounded-md bg-red-50 px-3 py-2 text-red-700"
                >
                  {error.step_id ? `${error.step_id}: ` : ""}
                  {error.message}
                </div>
              ))}
            </div>
          </section>
        ) : null}

        <section className="grid gap-2 text-xs text-slate-500 sm:grid-cols-2">
          <div>Trace: {debug.trace_name}</div>
          <div>Run: {debug.metadata.run_id}</div>
          <div>Approvals: {debug.metadata.approval_count}</div>
          <div>Artifacts: {debug.metadata.artifact_count}</div>
          <div>Status: {debug.metadata.final_status}</div>
        </section>
      </div>
    </details>
  );
}
