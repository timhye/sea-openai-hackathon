"use client";

import { ExecutionStep } from "@/types/taskRun";
import { ExecutionStepCard } from "@/components/ExecutionStepCard";

export function ExecutionTimeline({ steps }: { steps: ExecutionStep[] }) {
  return (
    <section className="space-y-3 px-6 py-5">
      <div className="text-xs font-extrabold uppercase tracking-[0.16em] text-slate-400">
        Execution timeline
      </div>
      {steps.length > 0 ? (
        <div className="space-y-3">
          {steps.map((step) => (
            <ExecutionStepCard key={step.id} step={step} />
          ))}
        </div>
      ) : (
        <div className="rounded-lg border border-dashed border-slate-300 bg-white px-4 py-5 text-sm font-semibold text-slate-500">
          No steps planned yet.
        </div>
      )}
    </section>
  );
}
