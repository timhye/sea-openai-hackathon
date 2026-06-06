"use client";

import { FileText } from "lucide-react";
import { ExecutionArtifact } from "@/types/taskRun";

export function ArtifactPanel({ artifacts }: { artifacts: ExecutionArtifact[] }) {
  if (artifacts.length === 0) return null;

  return (
    <section className="border-t border-slate-200/80 px-6 py-5">
      <div className="mb-3 text-xs font-extrabold uppercase tracking-[0.16em] text-slate-400">
        Artifacts
      </div>
      <div className="grid gap-3">
        {artifacts.map((artifact) => (
          <div
            key={artifact.id}
            className="rounded-lg border border-slate-200 bg-white p-4"
          >
            <div className="flex items-center gap-2 text-sm font-bold text-slate-950">
              <FileText size={16} className="text-indigo-600" />
              {artifact.title}
            </div>
            <div className="mt-1 text-xs font-semibold uppercase text-slate-400">
              {artifact.type}
            </div>
            <pre className="mt-3 max-h-36 overflow-auto whitespace-pre-wrap rounded-md bg-slate-50 p-3 text-xs leading-5 text-slate-600">
              {typeof artifact.data === "string"
                ? artifact.data
                : JSON.stringify(artifact.data, null, 2)}
            </pre>
          </div>
        ))}
      </div>
    </section>
  );
}
