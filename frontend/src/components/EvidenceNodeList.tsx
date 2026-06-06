"use client";

import { ConceptEvidenceNode } from "@/types/conceptGraph";

interface EvidenceNodeListProps {
  nodes: ConceptEvidenceNode[];
  usedNodeIds?: string[];
  onFocusNode?: (nodeId: string) => void;
}

export function EvidenceNodeList({
  nodes,
  usedNodeIds = [],
  onFocusNode,
}: EvidenceNodeListProps) {
  if (nodes.length === 0) return null;

  const usedIds = new Set(usedNodeIds);

  return (
    <div className="space-y-2">
      {nodes.map((node) => (
        <button
          key={node.id}
          type="button"
          onClick={() => onFocusNode?.(node.id)}
          className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-left transition hover:border-indigo-200 hover:bg-indigo-50/40"
        >
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0 text-xs font-bold text-slate-900">
              {node.label}
            </div>
            {usedIds.has(node.id) ? (
              <div className="shrink-0 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-bold text-emerald-700">
                used
              </div>
            ) : null}
            {node.fusionRank ? (
              <div className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-bold text-slate-500">
                rank {node.fusionRank}
              </div>
            ) : null}
          </div>
          {node.summary ? (
            <p className="mt-1 text-xs leading-5 text-slate-600">{node.summary}</p>
          ) : null}
          {node.relevanceReason ? (
            <p className="mt-1 text-xs leading-5 text-indigo-700">
              {node.relevanceReason}
            </p>
          ) : null}
        </button>
      ))}
    </div>
  );
}
