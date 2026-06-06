"use client";

import { Sparkles } from "lucide-react";
import { ChatMessage as ChatMessageType } from "@/types/conceptGraph";
import { ArtifactRenderer } from "@/components/ArtifactRenderer";
import { EvidencePanel } from "@/components/EvidencePanel";
import { WorkingIndicator } from "@/components/WorkingIndicator";
import { useChatStore } from "@/store/useChatStore";
import { uniqueCitedNodes } from "@/utils/chatCitations";

interface ChatMessageProps {
  message: ChatMessageType;
}

export function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === "user";
  const activeGraph = useChatStore((state) => state.activeGraph);
  const restoreGraphView = useChatStore((state) => state.restoreGraphView);
  const focusNode = useChatStore((state) => state.focusNode);

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-xl rounded-3xl bg-slate-950 px-5 py-3 text-sm font-medium leading-6 text-white shadow-lg shadow-slate-900/10">
          {message.content}
        </div>
      </div>
    );
  }

  const citedNodes = uniqueCitedNodes(message.citedNodeIds, activeGraph?.nodes ?? []);
  const canRestoreGraphView = Boolean(message.graphView || message.citedNodeIds?.length);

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
          <>
            {canRestoreGraphView ? (
              <button
                type="button"
                onClick={() =>
                  restoreGraphView(message.graphView, message.citedNodeIds ?? [])
                }
                className="w-full rounded-3xl border border-slate-200 bg-white px-5 py-4 text-left text-sm leading-6 text-slate-700 shadow-sm transition hover:border-indigo-200 hover:shadow-md"
              >
                {message.content}
              </button>
            ) : (
              <div className="rounded-3xl border border-slate-200 bg-white px-5 py-4 text-sm leading-6 text-slate-700 shadow-sm">
                {message.content}
              </div>
            )}

            <ArtifactRenderer artifacts={message.artifacts ?? []} />

            <EvidencePanel
              evidence={message.evidenceContext}
              onFocusNode={focusNode}
            />

            {citedNodes.length > 0 ? (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <span className="text-xs font-bold uppercase tracking-[0.14em] text-slate-400">
                  Based on
                </span>
                {citedNodes.map((node) => (
                  <button
                    key={node.id}
                    type="button"
                    aria-label={`Focus node: ${node.label}`}
                    onClick={() => focusNode(node.id)}
                    className="rounded-full border border-indigo-100 bg-indigo-50 px-3 py-1.5 text-xs font-bold text-indigo-700 transition hover:border-indigo-300 hover:bg-white"
                  >
                    {node.label}
                  </button>
                ))}
              </div>
            ) : null}
          </>
        )}
      </div>
    </div>
  );
}
