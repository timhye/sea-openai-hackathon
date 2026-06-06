"use client";

import { FormEvent, useState } from "react";
import { SendHorizontal } from "lucide-react";
import { useChatStore } from "@/store/useChatStore";

export function ChatInput() {
  const [value, setValue] = useState("");
  const submitTask = useChatStore((state) => state.submitTask);
  const activeRunId = useChatStore((state) => state.activeRunId);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const cleanValue = value.trim();
    if (!cleanValue) return;

    void submitTask(cleanValue);
    setValue("");
  }

  return (
    <div className="rounded-[28px] border border-slate-200 bg-white p-2 shadow-2xl shadow-slate-900/10">
      <form onSubmit={onSubmit} className="flex items-center gap-3">
        <input
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="Describe a task, e.g. Review this repository and write a report"
          className="min-h-12 min-w-0 flex-1 bg-transparent px-4 text-sm text-slate-900 outline-none placeholder:text-slate-400"
        />

        <button
          type="submit"
          disabled={!value.trim()}
          className="inline-flex h-12 shrink-0 items-center gap-2 rounded-2xl bg-indigo-600 px-4 text-sm font-bold text-white shadow-lg shadow-indigo-600/20 transition hover:-translate-y-0.5 hover:bg-indigo-500 disabled:translate-y-0 disabled:bg-slate-300 disabled:shadow-none sm:px-5"
        >
          <span className="hidden sm:inline">{activeRunId ? "New task" : "Start task"}</span>
          <SendHorizontal size={16} strokeWidth={2.5} />
        </button>
      </form>
    </div>
  );
}
