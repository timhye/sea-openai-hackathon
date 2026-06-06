"use client";

import { ShieldAlert } from "lucide-react";
import { ApprovalRequest, ExecutionStep } from "@/types/taskRun";
import { useChatStore } from "@/store/useChatStore";

export function ApprovalPanel({
  approvals,
  steps,
}: {
  approvals: ApprovalRequest[];
  steps: ExecutionStep[];
}) {
  const approveRequest = useChatStore((state) => state.approveRequest);
  const rejectRequest = useChatStore((state) => state.rejectRequest);
  const visibleApprovals = approvals.filter((approval) => approval.status === "pending");

  if (visibleApprovals.length === 0) return null;

  return (
    <section className="border-t border-slate-200/80 px-6 py-5">
      <div className="mb-3 flex items-center gap-2 text-xs font-extrabold uppercase tracking-[0.16em] text-amber-700">
        <ShieldAlert size={15} />
        Approval required
      </div>
      <div className="space-y-3">
        {visibleApprovals.map((approval) => {
          const step = steps.find((item) => item.id === approval.step_id);

          return (
            <div
              key={approval.id}
              className="rounded-lg border border-amber-200 bg-amber-50/70 p-4"
            >
              <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
                <div className="min-w-0">
                  <h3 className="text-sm font-bold text-slate-950">
                    {step?.title ?? approval.step_id}
                  </h3>
                  <div className="mt-2 grid gap-1 text-xs leading-5 text-slate-700">
                    <div>
                      <span className="font-bold">Tool:</span>{" "}
                      {approval.tool_id ?? step?.tool_id ?? "unknown"}
                    </div>
                    <div>
                      <span className="font-bold">Risk:</span>{" "}
                      {approval.risk_level}
                    </div>
                    <div>
                      <span className="font-bold">Reason:</span>{" "}
                      {approval.reason}
                    </div>
                  </div>
                  {step ? (
                    <pre className="mt-3 max-h-28 overflow-auto rounded-md bg-white/80 p-3 text-xs leading-5 text-slate-600">
                      {JSON.stringify(step.input, null, 2)}
                    </pre>
                  ) : null}
                </div>

                <div className="flex shrink-0 gap-2">
                  <button
                    type="button"
                    onClick={() => void approveRequest(approval.id)}
                    className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-bold text-white transition hover:bg-emerald-500"
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => void rejectRequest(approval.id)}
                    className="rounded-lg border border-rose-200 bg-white px-3 py-2 text-xs font-bold text-rose-700 transition hover:border-rose-300"
                  >
                    Reject
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
