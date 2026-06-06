"use client";

import { GitBranch, Quote, Route } from "lucide-react";

import { EvidenceFlow } from "@/components/EvidenceFlow";
import { EvidenceNodeList } from "@/components/EvidenceNodeList";
import { ConceptEvidenceCitation, ConceptEvidenceContext } from "@/types/conceptGraph";

interface EvidencePanelProps {
  evidence?: ConceptEvidenceContext;
  onFocusNode?: (nodeId: string) => void;
}

export interface EvidencePanelViewModel {
  nodeCount: number;
  edgeCount: number;
  hasUsedEvidence: boolean;
  hasRetrievedNodes: boolean;
  hasRetrievedEdges: boolean;
  hasFlow: boolean;
  hasCitations: boolean;
  usedNodeLabels: string[];
  usedEdgeLabels: string[];
  citationLabels: string[];
}

export function EvidencePanel({ evidence, onFocusNode }: EvidencePanelProps) {
  if (!hasEvidence(evidence)) return null;

  return (
    <section className="mt-3 rounded-2xl border border-slate-200 bg-slate-50/70 p-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="text-xs font-extrabold uppercase tracking-[0.14em] text-slate-500">
          Evidence used
        </div>
        <span className="rounded-full bg-white px-2 py-1 text-[11px] font-bold text-slate-500">
          {evidence.retrievedNodes.length} nodes
        </span>
        <span className="rounded-full bg-white px-2 py-1 text-[11px] font-bold text-slate-500">
          {evidence.retrievedEdges.length} edges
        </span>
      </div>

      {evidence.usedNodeIds.length > 0 || evidence.usedEdgeIds.length > 0 ? (
        <div className="mb-4 flex flex-wrap gap-2">
          {evidence.usedNodeIds.map((nodeId) => (
            <button
              key={nodeId}
              type="button"
              onClick={() => onFocusNode?.(nodeId)}
              className="rounded-full border border-emerald-100 bg-emerald-50 px-3 py-1.5 text-xs font-bold text-emerald-700 transition hover:border-emerald-300 hover:bg-white"
            >
              {labelForUsedNode(nodeId, evidence)}
            </button>
          ))}
          {evidence.usedEdgeIds.map((edgeId) => (
            <span
              key={edgeId}
              className="rounded-full border border-indigo-100 bg-white px-3 py-1.5 text-xs font-bold text-indigo-700"
            >
              Edge {edgeId}
            </span>
          ))}
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
        {evidence.retrievedNodes.length > 0 ? (
          <section>
            <h4 className="mb-2 flex items-center gap-2 text-xs font-bold text-slate-700">
              <GitBranch size={14} />
              Retrieved nodes
            </h4>
            <EvidenceNodeList
              nodes={evidence.retrievedNodes}
              usedNodeIds={evidence.usedNodeIds}
              onFocusNode={onFocusNode}
            />
          </section>
        ) : null}

        <div className="space-y-4">
          {evidence.retrievedEdges.length > 0 ? (
            <section>
              <h4 className="mb-2 text-xs font-bold text-slate-700">
                Retrieved edges
              </h4>
              <div className="space-y-2">
                {evidence.retrievedEdges.map((edge) => (
                  <div
                    key={edge.id}
                    className="rounded-lg border border-slate-200 bg-white px-3 py-2"
                  >
                    <div className="text-xs font-bold text-slate-900">
                      {edge.label ?? edge.type}
                    </div>
                    <div className="mt-1 text-[11px] font-semibold text-slate-500">
                      {edge.source} &gt; {edge.target}
                    </div>
                    {edge.reason ? (
                      <p className="mt-1 text-xs leading-5 text-slate-600">
                        {edge.reason}
                      </p>
                    ) : null}
                  </div>
                ))}
              </div>
            </section>
          ) : null}

          {evidence.flow.length > 0 ? (
            <section>
              <h4 className="mb-2 flex items-center gap-2 text-xs font-bold text-slate-700">
                <Route size={14} />
                Flow
              </h4>
              <EvidenceFlow flow={evidence.flow} />
            </section>
          ) : null}

          {evidence.citations.length > 0 ? (
            <section>
              <h4 className="mb-2 flex items-center gap-2 text-xs font-bold text-slate-700">
                <Quote size={14} />
                Citations
              </h4>
              <div className="flex flex-wrap gap-2">
                {evidence.citations.map((citation, index) => (
                  <span
                    key={citationKey(citation, index)}
                    className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-bold text-slate-600"
                  >
                    {citationLabel(citation, index)}
                  </span>
                ))}
              </div>
            </section>
          ) : null}
        </div>
      </div>
    </section>
  );
}

export function buildEvidencePanelViewModel(
  evidence?: ConceptEvidenceContext,
): EvidencePanelViewModel | null {
  if (!hasEvidence(evidence)) return null;

  return {
    nodeCount: evidence.retrievedNodes.length,
    edgeCount: evidence.retrievedEdges.length,
    hasUsedEvidence: evidence.usedNodeIds.length > 0 || evidence.usedEdgeIds.length > 0,
    hasRetrievedNodes: evidence.retrievedNodes.length > 0,
    hasRetrievedEdges: evidence.retrievedEdges.length > 0,
    hasFlow: evidence.flow.length > 0,
    hasCitations: evidence.citations.length > 0,
    usedNodeLabels: evidence.usedNodeIds.map((nodeId) =>
      labelForUsedNode(nodeId, evidence),
    ),
    usedEdgeLabels: evidence.usedEdgeIds.map((edgeId) => `Edge ${edgeId}`),
    citationLabels: evidence.citations.map(citationLabel),
  };
}

function hasEvidence(
  evidence: ConceptEvidenceContext | undefined,
): evidence is ConceptEvidenceContext {
  if (!evidence) return false;

  return (
    evidence.retrievedNodes.length > 0 ||
    evidence.retrievedEdges.length > 0 ||
    evidence.citations.length > 0 ||
    evidence.flow.length > 0 ||
    evidence.usedNodeIds.length > 0 ||
    evidence.usedEdgeIds.length > 0
  );
}

function labelForUsedNode(nodeId: string, evidence: ConceptEvidenceContext): string {
  return evidence.retrievedNodes.find((node) => node.id === nodeId)?.label ?? nodeId;
}

function citationKey(citation: ConceptEvidenceCitation, index: number): string {
  return (
    citation.id ??
    citation.nodeId ??
    citation.edgeId ??
    citation.title ??
    `citation-${index}`
  );
}

function citationLabel(citation: ConceptEvidenceCitation, index: number): string {
  return (
    citation.label ??
    citation.title ??
    citation.nodeId ??
    citation.edgeId ??
    `Source ${citation.sourceId ?? index + 1}`
  );
}
