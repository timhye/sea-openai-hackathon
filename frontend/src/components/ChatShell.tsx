"use client";

import { useEffect, useRef } from "react";
import { Network } from "lucide-react";
import { ChatInput } from "@/components/ChatInput";
import { ChatMessage } from "@/components/ChatMessage";
import { ConceptGraphCard } from "@/components/ConceptGraphCard";
import { ExecutionRunPanel } from "@/components/ExecutionRunPanel";
import { NodeDetailDrawer } from "@/components/NodeDetailDrawer";
import { useChatStore } from "@/store/useChatStore";

export function ChatShell() {
  const messages = useChatStore((state) => state.messages);
  const activeTaskRun = useChatStore((state) => state.activeTaskRun);
  const activeGraph = useChatStore((state) => state.activeGraph);
  const graphView = useChatStore((state) => state.graphView);
  const graphStatus = useChatStore((state) => state.graphStatus);
  const lifecyclePhase = useChatStore((state) => state.lifecyclePhase);
  const endOfMessagesRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endOfMessagesRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  return (
    <main className="h-screen overflow-hidden bg-slate-50">
      <div className="mx-auto flex h-full w-full max-w-[1600px] flex-col px-4">
        <header className="shrink-0 border-b border-slate-200/70 bg-slate-50/85 py-5 backdrop-blur">
          <div className="flex items-center justify-between gap-4">
            <div>
              <div className="text-sm font-bold uppercase tracking-[0.18em] text-indigo-600">
                MA-KDS
              </div>
              <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">
                Concept Map Chat
              </h1>
            </div>

            <div className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-500 shadow-sm">
              Graph + Task MVP
            </div>
          </div>
        </header>

        <div className="grid min-h-0 flex-1 gap-5 py-5 lg:grid-cols-[minmax(360px,0.82fr)_minmax(620px,1.18fr)]">
          <section className="order-2 flex min-h-0 flex-col overflow-hidden rounded-[28px] border border-slate-200 bg-white/70 shadow-xl shadow-slate-900/5 lg:order-1">
            <div className="min-h-0 flex-1 space-y-6 overflow-y-auto px-4 py-5">
              {messages.map((message) => (
                <ChatMessage key={message.id} message={message} />
              ))}
              <div ref={endOfMessagesRef} />
            </div>

            <div className="shrink-0 border-t border-slate-200 bg-white/90 p-3">
              <ChatInput />
            </div>
          </section>

          <aside className="order-1 min-h-0 lg:order-2">
            <div className="h-full min-h-[360px] overflow-hidden lg:sticky lg:top-5">
              {activeGraph ? (
                <ConceptGraphCard
                  graph={activeGraph}
                  graphView={graphView}
                  status={graphStatus}
                />
              ) : activeTaskRun ? (
                <ExecutionRunPanel run={activeTaskRun} />
              ) : (
                <EmptyGraphPanel
                  status={graphStatus}
                  lifecyclePhase={lifecyclePhase}
                />
              )}
            </div>
          </aside>
        </div>
      </div>

      <NodeDetailDrawer />
    </main>
  );
}

function EmptyGraphPanel({
  status,
  lifecyclePhase,
}: {
  status: string;
  lifecyclePhase: string;
}) {
  const isWorking = lifecyclePhase !== "idle";

  return (
    <article className="flex h-full min-h-[360px] flex-col overflow-hidden rounded-[32px] border border-slate-200/90 bg-gradient-to-b from-white to-slate-50 shadow-2xl shadow-slate-900/10">
      <div className="border-b border-slate-200/80 px-6 py-5">
        <div className="mb-2 text-xs font-extrabold uppercase tracking-[0.18em] text-indigo-600">
          Persistent Graph
        </div>
        <h2 className="text-xl font-semibold tracking-tight text-slate-950">
          Full concept tree
        </h2>
        <p className="mt-2 text-sm leading-6 text-slate-500">
          Enter the first topic to build the concept map. Follow-up queries
          will focus this panel instead of creating separate graph cards.
        </p>
      </div>

      <div className="flex flex-1 items-center justify-center p-8">
        <div className="max-w-sm text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
            <Network size={22} strokeWidth={2.4} />
          </div>
          <div className="text-sm font-bold text-slate-800">
            {isWorking ? status : "No graph yet"}
          </div>
          <p className="mt-2 text-sm leading-6 text-slate-500">
            The graph will stay here while the chat scrolls independently.
          </p>
        </div>
      </div>
    </article>
  );
}
