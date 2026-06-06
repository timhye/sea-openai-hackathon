"use client";

import { FormEvent, useState } from "react";
import { SendHorizontal, X } from "lucide-react";
import { useChatStore } from "@/store/useChatStore";

export function ChatInput() {
  const [value, setValue] = useState("");
  const submitTopic = useChatStore((state) => state.submitTopic);
  const selectedNode = useChatStore((state) => state.selectedNode);
  const activeGraph = useChatStore((state) => state.activeGraph);
  const clearSelectedNode = useChatStore((state) => state.clearSelectedNode);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const cleanValue = value.trim();
    if (!cleanValue) return;

    void submitTopic(cleanValue);
    setValue("");
  }

  return (
    <div className="rounded-[28px] border border-slate-200 bg-white p-2 shadow-2xl shadow-slate-900/10">
      {selectedNode ? (
        <div className="mb-2 flex items-center justify-between gap-3 rounded-2xl bg-indigo-50 px-4 py-2">
          <div className="min-w-0 truncate text-xs font-bold text-indigo-700">
            Focused step: {selectedNode.label}
          </div>
          <button
            type="button"
            onClick={clearSelectedNode}
            className="inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-1 text-xs font-bold text-indigo-700 transition hover:bg-white"
          >
            Clear focus
            <X size={13} strokeWidth={2.5} />
          </button>
        </div>
      ) : null}

      <form onSubmit={onSubmit} className="flex items-center gap-3">
        <input
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder={
            selectedNode
              ? `Ask about this step: ${selectedNode.label}`
              : activeGraph
                ? "Ask a follow-up about the current run"
                : "Describe a task, e.g. Review this repository and write a report"
          }
          className="min-h-12 min-w-0 flex-1 bg-transparent px-4 text-sm text-slate-900 outline-none placeholder:text-slate-400"
        />

        <button
          type="submit"
          disabled={!value.trim()}
          className="inline-flex h-12 shrink-0 items-center gap-2 rounded-2xl bg-indigo-600 px-4 text-sm font-bold text-white shadow-lg shadow-indigo-600/20 transition hover:-translate-y-0.5 hover:bg-indigo-500 disabled:translate-y-0 disabled:bg-slate-300 disabled:shadow-none sm:px-5"
        >
          <span className="hidden sm:inline">{activeGraph ? "Ask" : "Start task"}</span>
          <SendHorizontal size={16} strokeWidth={2.5} />
        </button>
      </form>
    </div>
  );
}
