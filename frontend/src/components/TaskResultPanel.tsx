"use client";

import { CheckCircle2 } from "lucide-react";
import { TaskResult } from "@/types/taskRun";

export function TaskResultPanel({ result }: { result: TaskResult | null }) {
  if (!result) return null;

  return (
    <section className="border-t border-slate-200/80 px-6 py-5">
      <div className="mb-3 flex items-center gap-2 text-xs font-extrabold uppercase tracking-[0.16em] text-emerald-700">
        <CheckCircle2 size={15} />
        Result
      </div>
      <div className="rounded-lg border border-emerald-100 bg-emerald-50/60 p-4">
        <p className="text-sm leading-6 text-slate-700">{result.summary}</p>
        {result.next_actions.length > 0 ? (
          <div className="mt-3 flex flex-wrap gap-2">
            {result.next_actions.map((action) => (
              <span
                key={action}
                className="rounded-full bg-white px-3 py-1 text-xs font-bold text-emerald-700"
              >
                {action}
              </span>
            ))}
          </div>
        ) : null}
      </div>
    </section>
  );
}
