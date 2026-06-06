"use client";

import { useMemo, useRef } from "react";
import { BookOpen, ExternalLink, GitBranchPlus, MessageCircle, Quote, X } from "lucide-react";
import { useChatStore } from "@/store/useChatStore";
import { SupportBadge } from "@/components/SupportBadge";
import { getChildNodeIds, getNodePath, getSiblingNodeIds } from "@/utils/graphView";
import { getSourceLinkAttributes } from "@/utils/sourceLinks";

export function NodeDetailDrawer() {
  const selectedNode = useChatStore((state) => state.selectedNode);
  const isDrawerOpen = useChatStore((state) => state.isDrawerOpen);
  const activeGraph = useChatStore((state) => state.activeGraph);
  const closeDrawer = useChatStore((state) => state.closeDrawer);
  const submitTopic = useChatStore((state) => state.submitTopic);
  const focusNode = useChatStore((state) => state.focusNode);
  const citationsRef = useRef<HTMLElement | null>(null);
  const path = useMemo(() => {
    if (!selectedNode || !activeGraph) return selectedNode ? [selectedNode] : [];

    return getNodePath(selectedNode.id, activeGraph.nodes, activeGraph.edges);
  }, [activeGraph, selectedNode]);
  const childNodes = useMemo(() => {
    if (!selectedNode || !activeGraph) return [];

    const childNodeIds = getChildNodeIds(selectedNode.id, activeGraph.edges);
    return activeGraph.nodes.filter((node) => childNodeIds.includes(node.id));
  }, [activeGraph, selectedNode]);
  const siblingNodes = useMemo(() => {
    if (!selectedNode || !activeGraph) return [];

    const siblingNodeIds = getSiblingNodeIds(
      selectedNode.id,
      activeGraph.nodes,
      activeGraph.edges,
    );
    return activeGraph.nodes.filter((node) => siblingNodeIds.includes(node.id));
  }, [activeGraph, selectedNode]);

  if (!selectedNode) return null;

  return (
    <div
      className={[
        "fixed inset-0 z-50 transition",
        isDrawerOpen ? "pointer-events-auto" : "pointer-events-none",
      ].join(" ")}
    >
      <button
        type="button"
        aria-label="Close drawer"
        onClick={closeDrawer}
        className={[
          "absolute inset-0 bg-slate-950/20 backdrop-blur-sm transition-opacity",
          isDrawerOpen ? "opacity-100" : "opacity-0",
        ].join(" ")}
      />

      <aside
        className={[
          "absolute right-0 top-0 h-full w-full max-w-md border-l border-slate-200 bg-white shadow-2xl transition-transform duration-300",
          isDrawerOpen ? "translate-x-0" : "translate-x-full",
        ].join(" ")}
      >
        <div className="flex h-full flex-col">
          <div className="border-b border-slate-200 px-6 py-5">
            <div className="mb-4 flex items-center justify-between">
              <div className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-extrabold uppercase tracking-[0.16em] text-indigo-600">
                Concept detail
              </div>

              <button
                type="button"
                aria-label="Close drawer"
                onClick={closeDrawer}
                className="rounded-full p-2 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
              >
                <X size={18} />
              </button>
            </div>

            <h3 className="text-2xl font-semibold tracking-tight text-slate-950">
              {selectedNode.label}
            </h3>

            <div className="mt-3">
              <SupportBadge level={selectedNode.support} />
            </div>
          </div>

          <div className="flex-1 space-y-6 overflow-y-auto px-6 py-6">
            <section>
              <h4 className="mb-2 text-sm font-extrabold text-slate-800">
                Root path
              </h4>
              <div className="rounded-2xl bg-slate-50 p-4 text-sm font-semibold leading-6 text-slate-600">
                {path.map((node) => node.label).join(" / ")}
              </div>
            </section>

            <section>
              <h4 className="mb-2 text-sm font-extrabold text-slate-800">
                Summary
              </h4>
              <p className="text-sm leading-6 text-slate-600">
                {selectedNode.summary}
              </p>
            </section>

            <section>
              <h4 className="mb-2 text-sm font-extrabold text-slate-800">
                Relation to parent
              </h4>
              <p className="rounded-2xl bg-slate-50 p-4 text-sm leading-6 text-slate-600">
                {selectedNode.relationToParent ??
                  "This is the root concept for the current map."}
              </p>
            </section>

            <section>
              <h4 className="mb-3 text-sm font-extrabold text-slate-800">
                Child concepts
              </h4>
              {childNodes.length > 0 ? (
                <div className="flex flex-wrap gap-2">
                  {childNodes.map((node) => (
                    <button
                      key={node.id}
                      type="button"
                      onClick={() => focusNode(node.id)}
                      className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-bold text-slate-600 transition hover:border-indigo-200 hover:text-indigo-600"
                    >
                      {node.label}
                    </button>
                  ))}
                </div>
              ) : (
                <p className="rounded-2xl bg-slate-50 p-4 text-sm leading-6 text-slate-500">
                  No child concepts in this branch yet.
                </p>
              )}
            </section>

            {siblingNodes.length > 0 ? (
              <section>
                <h4 className="mb-3 text-sm font-extrabold text-slate-800">
                  Nearby concepts
                </h4>
                <div className="flex flex-wrap gap-2">
                  {siblingNodes.map((node) => (
                    <button
                      key={node.id}
                      type="button"
                      onClick={() => focusNode(node.id)}
                      className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-bold text-slate-600 transition hover:border-indigo-200 hover:text-indigo-600"
                    >
                      {node.label}
                    </button>
                  ))}
                </div>
              </section>
            ) : null}

            <section ref={citationsRef}>
              <h4 className="mb-3 text-sm font-extrabold text-slate-800">
                Sources
              </h4>

              {selectedNode.sources && selectedNode.sources.length > 0 ? (
                <div className="space-y-2">
                  {selectedNode.sources.map((source, index) => {
                    const linkAttributes = getSourceLinkAttributes(source);

                    return (
                      <div
                        key={`${source.title}-${index}`}
                        className="rounded-2xl border border-slate-200 bg-white p-4"
                      >
                        <div className="flex items-start gap-3">
                          <div className="mt-0.5 rounded-xl bg-indigo-50 p-2 text-indigo-600">
                            <BookOpen size={16} />
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="text-sm font-bold text-slate-900">
                              {source.title}
                            </div>
                            <div className="mt-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
                              {source.type}
                            </div>
                          </div>
                          {linkAttributes ? (
                            <a
                              href={linkAttributes.href}
                              target={linkAttributes.target}
                              rel={linkAttributes.rel}
                              aria-label={linkAttributes.ariaLabel}
                              className="text-slate-300 transition hover:text-indigo-600"
                            >
                              <ExternalLink size={15} />
                            </a>
                          ) : null}
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="rounded-2xl border border-slate-200 bg-white p-4">
                  <div className="flex items-start gap-3">
                    <div className="mt-0.5 rounded-xl bg-slate-100 p-2 text-slate-500">
                      <BookOpen size={16} />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-bold text-slate-900">
                        No source details available
                      </div>
                      <div className="mt-1 text-sm leading-5 text-slate-500">
                        This node did not include citation metadata.
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </section>
          </div>

          <div className="border-t border-slate-200 p-5">
            <div className="grid grid-cols-3 gap-2">
              <button
                type="button"
                onClick={() => void submitTopic(`Explain ${selectedNode.label}`)}
                className="inline-flex items-center justify-center gap-1.5 rounded-2xl border border-slate-200 bg-white px-3 py-3 text-xs font-bold text-slate-700 transition hover:border-indigo-200 hover:text-indigo-600"
              >
                <MessageCircle size={15} strokeWidth={2.5} />
                Explain
              </button>
              <button
                type="button"
                onClick={() => void submitTopic(`Go deeper on ${selectedNode.label}`)}
                className="inline-flex items-center justify-center gap-1.5 rounded-2xl bg-indigo-600 px-3 py-3 text-xs font-bold text-white shadow-lg shadow-indigo-600/20 transition hover:-translate-y-0.5 hover:bg-indigo-500"
              >
                <GitBranchPlus size={15} strokeWidth={2.5} />
                Go deeper
              </button>
              <button
                type="button"
                onClick={() =>
                  citationsRef.current?.scrollIntoView({
                    behavior: "smooth",
                    block: "start",
                  })
                }
                className="inline-flex items-center justify-center gap-1.5 rounded-2xl border border-slate-200 bg-white px-3 py-3 text-xs font-bold text-slate-700 transition hover:border-indigo-200 hover:text-indigo-600"
              >
                <Quote size={15} strokeWidth={2.5} />
                Citations
              </button>
            </div>
          </div>
        </div>
      </aside>
    </div>
  );
}
