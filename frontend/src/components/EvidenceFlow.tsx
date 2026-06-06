"use client";

import { ConceptEvidenceFlowStep } from "@/types/conceptGraph";

interface EvidenceFlowProps {
  flow: ConceptEvidenceFlowStep[];
}

export function EvidenceFlow({ flow }: EvidenceFlowProps) {
  if (flow.length === 0) return null;

  return (
    <ol className="space-y-2">
      {flow.map((step, index) => {
        const label = step.label ?? step.step ?? `Step ${index + 1}`;
        const description = step.description ?? (step.label ? step.step : undefined);

        return (
          <li key={step.id ?? `${label}-${index}`} className="flex gap-3">
            <div className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-slate-900 text-[11px] font-bold text-white">
              {index + 1}
            </div>
            <div>
              <div className="text-xs font-bold text-slate-900">{label}</div>
              {description ? (
                <p className="mt-0.5 text-xs leading-5 text-slate-600">
                  {description}
                </p>
              ) : null}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
