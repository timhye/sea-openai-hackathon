"use client";

import { Wrench } from "lucide-react";
import { ToolSelection } from "@/types/taskRun";

export function ToolSelectionList({ tools }: { tools: ToolSelection[] }) {
  if (tools.length === 0) return null;

  return (
    <section className="border-b border-slate-200/80 px-6 py-4">
      <div className="mb-3 text-xs font-extrabold uppercase tracking-[0.16em] text-slate-400">
        Selected tools
      </div>
      <div className="grid gap-2 md:grid-cols-2">
        {tools.map((tool) => (
          <div
            key={tool.tool_id}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2"
          >
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <Wrench size={15} className="text-indigo-600" />
              {tool.tool_id}
            </div>
            <div className="mt-1 text-xs leading-5 text-slate-500">
              {tool.reason}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
