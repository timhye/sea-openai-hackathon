"use client";

import { CheckCircle2, Circle, Clock3, PauseCircle, XCircle } from "lucide-react";
import { ExecutionStep } from "@/types/taskRun";

export function ExecutionStepCard({ step }: { step: ExecutionStep }) {
  const status = statusMeta(step.status);

  return (
    <div className="relative rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-start gap-3">
        <div className={`mt-0.5 rounded-full p-1.5 ${status.bg}`}>
          <status.icon size={16} className={status.fg} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-bold text-slate-950">{step.title}</h3>
            <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${status.badge}`}>
              {step.status.replace(/_/g, " ")}
            </span>
            {step.requires_approval ? (
              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-bold text-amber-700">
                approval
              </span>
            ) : null}
          </div>
          <p className="mt-1 text-sm leading-5 text-slate-600">{step.description}</p>
          <div className="mt-3 grid gap-2 text-xs text-slate-500 sm:grid-cols-2">
            <div>
              <span className="font-bold text-slate-700">Tool:</span>{" "}
              {step.tool_id ?? "reasoning"}
            </div>
            <div>
              <span className="font-bold text-slate-700">Risk:</span>{" "}
              {step.risk_level}
            </div>
            <div className="sm:col-span-2">
              <span className="font-bold text-slate-700">Dependencies:</span>{" "}
              {step.depends_on.length > 0 ? step.depends_on.join(", ") : "none"}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function statusMeta(status: ExecutionStep["status"]) {
  switch (status) {
    case "completed":
      return {
        icon: CheckCircle2,
        bg: "bg-emerald-50",
        fg: "text-emerald-700",
        badge: "bg-emerald-50 text-emerald-700",
      };
    case "running":
      return {
        icon: Clock3,
        bg: "bg-indigo-50",
        fg: "text-indigo-700",
        badge: "bg-indigo-50 text-indigo-700",
      };
    case "awaiting_approval":
    case "blocked":
      return {
        icon: PauseCircle,
        bg: "bg-amber-50",
        fg: "text-amber-700",
        badge: "bg-amber-50 text-amber-700",
      };
    case "failed":
    case "skipped":
      return {
        icon: XCircle,
        bg: "bg-rose-50",
        fg: "text-rose-700",
        badge: "bg-rose-50 text-rose-700",
      };
    default:
      return {
        icon: Circle,
        bg: "bg-slate-100",
        fg: "text-slate-500",
        badge: "bg-slate-100 text-slate-600",
      };
  }
}
