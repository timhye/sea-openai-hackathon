import { expect, test } from "@playwright/test";

import { BackendEvidenceContext, BackendGraphSnapshot } from "../src/types/backendGraph";
import {
  backendQueryResultToConceptQueryResult,
  backendSnapshotToConceptGraph,
} from "../src/utils/backendGraphAdapter";

const baseSnapshot: BackendGraphSnapshot = {
  nodes: [
    {
      id: "flashattention",
      label: "FlashAttention",
      layer: "L0",
      summary: "Root concept",
      support_level: "strong",
      parent_id: null,
    },
    {
      id: "mechanism",
      label: "Mechanism",
      layer: "L1",
      summary: "How it works",
      support_level: "moderate",
      parent_id: "flashattention",
    },
  ],
  edges: [],
  sources: [],
};

const evidenceContext: BackendEvidenceContext = {
  query: "How does FlashAttention use tiling?",
  answer_mode: "initial",
  retrieved_nodes: [
    {
      id: "mechanism",
      label: "Mechanism",
      summary: "How it works",
      verbose_detail: "FlashAttention tiles attention to reduce HBM traffic.",
      layer: "L1",
      source_ids: [1],
      bm25_score: 0.25,
      semantic_score: 0.91,
      fusion_rank: 1,
      relevance_reason: "Directly explains tiling.",
    },
  ],
  retrieved_edges: [
    {
      id: "mechanism:explains:flashattention",
      source: "mechanism",
      target: "flashattention",
      type: "explains",
      label: "explains",
      reason: "Mechanism explains the root concept.",
      source_ids: [1],
    },
  ],
  citations: [
    {
      id: "citation-1",
      kind: "source",
      source_id: 1,
      node_id: "mechanism",
      label: "Mechanism source",
      snippet: "Tiling evidence.",
    },
  ],
  flow: [
    {
      step: "Retrieved graph nodes using BM25 and semantic search.",
      used_node_ids: ["mechanism"],
      used_edge_ids: [],
    },
  ],
  used_node_ids: ["mechanism"],
  used_edge_ids: ["mechanism:explains:flashattention"],
};

test("adapter implies hierarchy edges from parent_id during streaming", () => {
  const graph = backendSnapshotToConceptGraph("run", "FlashAttention", baseSnapshot);

  expect(graph.title).toBe("Concept Map");
  expect(graph.edges).toEqual([
    expect.objectContaining({
      source: "flashattention",
      target: "mechanism",
      relation: "part_of",
    }),
  ]);
});

test("adapter does not duplicate materialized hierarchy edges", () => {
  const graph = backendSnapshotToConceptGraph("run", "FlashAttention", {
    ...baseSnapshot,
    edges: [
      {
        source: "mechanism",
        target: "flashattention",
        type: "part_of",
        label: "part_of",
        reason: "Mechanism is part of FlashAttention",
        support_level: "strong",
      },
    ],
  });

  expect(graph.edges).toHaveLength(1);
  expect(graph.edges[0]).toEqual(
    expect.objectContaining({
      source: "flashattention",
      target: "mechanism",
      relation: "part_of",
      label: "contains",
    }),
  );
});

test("adapter preserves optional edge source ids", () => {
  const graph = backendSnapshotToConceptGraph("run", "FlashAttention", {
    ...baseSnapshot,
    edges: [
      {
        source: "mechanism",
        target: "flashattention",
        type: "explains",
        label: "explains",
        reason: "Supported by source evidence.",
        support_level: "strong",
        source_ids: [1, 2],
      },
    ],
    sources: [
      { local_id: 1, title: "A", url: "https://a.example", publisher: "P" },
      { local_id: 2, title: "B", url: "https://b.example", publisher: "P" },
    ],
  });

  expect(graph.edges).toContainEqual(
    expect.objectContaining({
      id: "mechanism:explains:flashattention",
      sourceIds: [1, 2],
    }),
  );
});

test("adapter propagates backend verbose detail to concept nodes", () => {
  const graph = backendSnapshotToConceptGraph("run", "FlashAttention", {
    ...baseSnapshot,
    nodes: baseSnapshot.nodes.map((node) =>
      node.id === "mechanism"
        ? {
            ...node,
            verbose_detail: "Tiling keeps SRAM blocks small and reusable.",
            bm25_score: 0.2,
            semantic_score: 0.9,
            fusion_rank: 1,
            relevance_reason: "Relevant to memory access.",
          }
        : node,
    ),
  });

  expect(graph.nodes).toContainEqual(
    expect.objectContaining({
      id: "mechanism",
      verboseDetail: "Tiling keeps SRAM blocks small and reusable.",
      bm25Score: 0.2,
      semanticScore: 0.9,
      fusionRank: 1,
      relevanceReason: "Relevant to memory access.",
    }),
  );
});

test("adapter parses initial answer evidence context", () => {
  const graph = backendSnapshotToConceptGraph("run", "FlashAttention", {
    ...baseSnapshot,
    initial_answer: {
      question: "How does FlashAttention work?",
      synthesis: "It uses tiling.",
      supporting_nodes: [{ id: "mechanism", label: "Mechanism" }],
      evidence_context: evidenceContext,
    },
  });

  expect(graph.initialAnswer).toEqual(
    expect.objectContaining({
      question: "How does FlashAttention work?",
      supportingNodes: [{ id: "mechanism", label: "Mechanism", summary: undefined }],
      evidenceContext: expect.objectContaining({
        query: "How does FlashAttention use tiling?",
        answerMode: "initial",
        usedNodeIds: ["mechanism"],
        usedEdgeIds: ["mechanism:explains:flashattention"],
      }),
    }),
  );
  expect(graph.initialAnswer?.evidenceContext?.retrievedNodes[0]).toEqual(
    expect.objectContaining({
      id: "mechanism",
      verboseDetail: "FlashAttention tiles attention to reduce HBM traffic.",
      sourceIds: [1],
      relevanceReason: "Directly explains tiling.",
    }),
  );
  expect(graph.initialAnswer?.evidenceContext?.retrievedEdges[0]).toEqual(
    expect.objectContaining({
      id: "mechanism:explains:flashattention",
      sourceIds: [1],
      reason: "Mechanism explains the root concept.",
    }),
  );
});

test("adapter parses query result evidence context", () => {
  const result = backendQueryResultToConceptQueryResult({
    action: "answered",
    target_node_id: "mechanism",
    synthesis: "Tiling is the key mechanism.",
    supporting_nodes: [{ id: "mechanism", label: "Mechanism" }],
    new_node_ids: ["mechanism"],
    evidence_context: {
      ...evidenceContext,
      answer_mode: "follow_up",
    },
  });

  expect(result).toEqual(
    expect.objectContaining({
      action: "answered",
      targetNodeId: "mechanism",
      supportingNodes: [{ id: "mechanism", label: "Mechanism", summary: undefined }],
      newNodeIds: ["mechanism"],
      evidenceContext: expect.objectContaining({
        answerMode: "follow_up",
        retrievedNodes: [
          expect.objectContaining({
            id: "mechanism",
            verboseDetail: "FlashAttention tiles attention to reduce HBM traffic.",
          }),
        ],
      }),
    }),
  );
});

test("adapter makes duplicate backend node ids unique for React Flow", () => {
  const graph = backendSnapshotToConceptGraph("run", "KV cache", {
    nodes: [
      {
        id: "kv_cache",
        label: "KV cache",
        layer: "L0",
        summary: "Root",
        support_level: "strong",
        parent_id: null,
      },
      {
        id: "kv_cache_compression_techniques",
        label: "Compression techniques",
        layer: "L1",
        summary: "First duplicate",
        support_level: "strong",
        parent_id: "kv_cache",
      },
      {
        id: "kv_cache_compression_techniques",
        label: "Compression techniques",
        layer: "L1",
        summary: "Second duplicate",
        support_level: "moderate",
        parent_id: "kv_cache",
      },
    ],
    edges: [],
    sources: [],
  });

  const nodeIds = graph.nodes.map((node) => node.id);
  const edgeIds = graph.edges.map((edge) => edge.id);

  expect(new Set(nodeIds).size).toBe(nodeIds.length);
  expect(nodeIds).toContain("kv_cache_compression_techniques__2");
  expect(new Set(edgeIds).size).toBe(edgeIds.length);
});
