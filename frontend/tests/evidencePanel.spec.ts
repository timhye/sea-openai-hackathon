import { expect, test } from "@playwright/test";

import { buildEvidencePanelViewModel } from "../src/components/EvidencePanel";
import { ConceptEvidenceContext } from "../src/types/conceptGraph";

const evidence: ConceptEvidenceContext = {
  query: "How does GraphRAG ground answers?",
  answerMode: "follow_up",
  retrievedNodes: [
    {
      id: "node-1",
      label: "Retrieval Augmented Generation",
      summary: "Grounds answers in retrieved graph evidence.",
      layer: "L1",
      fusionRank: 1,
      relevanceReason: "Directly answers the follow-up.",
    },
  ],
  retrievedEdges: [
    {
      id: "node-1:explains:node-2",
      source: "node-1",
      target: "node-2",
      type: "explains",
      label: "explains",
      reason: "Connects retrieval to synthesis.",
    },
  ],
  citations: [
    {
      id: "citation-1",
      kind: "source",
      sourceId: 1,
      label: "System docs",
      snippet: "Relevant citation detail.",
    },
  ],
  flow: [
    {
      step: "Retrieved graph nodes using BM25 and semantic search.",
      usedNodeIds: ["node-1"],
      usedEdgeIds: [],
    },
  ],
  usedNodeIds: ["node-1"],
  usedEdgeIds: ["node-1:explains:node-2"],
};

test("evidence panel renders compact evidence sections", () => {
  const viewModel = buildEvidencePanelViewModel(evidence);

  expect(viewModel).toEqual({
    nodeCount: 1,
    edgeCount: 1,
    hasUsedEvidence: true,
    hasRetrievedNodes: true,
    hasRetrievedEdges: true,
    hasFlow: true,
    hasCitations: true,
    usedNodeLabels: ["Retrieval Augmented Generation"],
    usedEdgeLabels: ["Edge node-1:explains:node-2"],
    citationLabels: ["System docs"],
  });
});

test("evidence panel renders nothing when evidence is missing", () => {
  expect(buildEvidencePanelViewModel()).toBeNull();
  expect(buildEvidencePanelViewModel({
    query: "",
    answerMode: "initial",
    retrievedNodes: [],
    retrievedEdges: [],
    citations: [],
    flow: [],
    usedNodeIds: [],
    usedEdgeIds: [],
  })).toBeNull();
});

test("evidence panel shows used node and edge labels", () => {
  const viewModel = buildEvidencePanelViewModel(evidence);

  expect(viewModel?.usedNodeLabels).toEqual(["Retrieval Augmented Generation"]);
  expect(viewModel?.usedEdgeLabels).toEqual(["Edge node-1:explains:node-2"]);
});
