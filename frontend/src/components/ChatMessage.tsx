"use client";

import { Sparkles } from "lucide-react";
import { ChatMessage as ChatMessageType } from "@/types/conceptGraph";
import { WorkingIndicator } from "@/components/WorkingIndicator";

interface ChatMessageProps {
  message: ChatMessageType;
}

export function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-xl rounded-3xl bg-slate-950 px-5 py-3 text-sm font-medium leading-6 text-white shadow-lg shadow-slate-900/10">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start">
      <div className="w-full max-w-5xl">
        <div className="mb-3 flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-600 text-white shadow-md shadow-indigo-600/20">
            <Sparkles size={16} strokeWidth={2.4} />
          </div>
          <div className="text-sm font-semibold text-slate-700">MA-KDS</div>
        </div>

        {message.isWorking ? (
          <WorkingIndicator />
        ) : (
          <div className="rounded-3xl border border-slate-200 bg-white px-5 py-4 text-sm leading-6 text-slate-700 shadow-sm">
            {message.content}
          </div>
        )}
      </div>
    </div>
  );
}
