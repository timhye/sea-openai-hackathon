import { expect, test } from "@playwright/test";

import { BackendGraphSnapshot } from "../src/types/backendGraph";
import { backendSnapshotToConceptGraph } from "../src/utils/backendGraphAdapter";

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

test("adapter implies hierarchy edges from parent_id during streaming", () => {
  const graph = backendSnapshotToConceptGraph("run", "FlashAttention", baseSnapshot);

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
