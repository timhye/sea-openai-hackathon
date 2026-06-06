import { expect, test } from "@playwright/test";

import { flashAttentionGraph } from "../src/data/mockConceptGraphs";
import {
  buildFocusSubgraph,
  createInitialFullGraph,
  createOverviewGraphView,
  getDescendantNodeIds,
  getNodePath,
  routeQueryToGraph,
  shouldShowEdgeLabel,
} from "../src/utils/graphView";

test("query focus keeps context while dimming unrelated branches", () => {
  const focus = buildFocusSubgraph({
    matchedNodeIds: ["sram-tiling"],
    nodes: flashAttentionGraph.nodes,
    edges: flashAttentionGraph.edges,
    traversalMode: "direct_neighbors",
  });

  expect(focus.highlightedNodeIds).toEqual(["sram-tiling"]);
  expect(focus.focusedNodeIds).toContain("flashattention");
  expect(focus.focusedNodeIds).toContain("sram-tiling");
  expect(focus.focusedNodeIds).toContain("online-softmax");
  expect(focus.dimmedNodeIds).toContain("hbm-bottleneck");
  expect(focus.dimmedNodeIds).toContain("gpu-memory");
});

test("initial full graph adds mock depth before the user asks follow-ups", () => {
  const graph = createInitialFullGraph(flashAttentionGraph);
  const sramDescendants = getDescendantNodeIds("sram-tiling", graph.edges);

  expect(graph.nodes.length).toBeGreaterThan(flashAttentionGraph.nodes.length);
  expect(sramDescendants.length).toBeGreaterThanOrEqual(2);
  expect(graph.edges.every((edge) => edge.source !== edge.target)).toBe(true);
});

test("overview includes the complete tree without dimming initial descendants", () => {
  const graph = createInitialFullGraph(flashAttentionGraph);
  const view = createOverviewGraphView(graph);

  expect(view.mode).toBe("overview");
  expect(view.focusedNodeIds).toHaveLength(graph.nodes.length);
  expect(view.dimmedNodeIds).toEqual([]);
});

test("in-depth queries route downward and can branch from the existing graph", () => {
  const graph = createInitialFullGraph(flashAttentionGraph);
  const route = routeQueryToGraph({
    query: "Go deeper into SRAM tiling",
    nodes: graph.nodes,
    edges: graph.edges,
  });

  expect(route.intent).toBe("in_depth");
  expect(route.traversalMode).toBe("descendants");
  expect(route.matchedNodeIds).toContain("sram-tiling");
  expect(route.shouldBranch).toBe(true);
});

test("node paths return the root-to-node breadcrumb", () => {
  const path = getNodePath(
    "sram-tiling",
    flashAttentionGraph.nodes,
    flashAttentionGraph.edges,
  );

  expect(path.map((node) => node.label)).toEqual([
    "FlashAttention",
    "SRAM tiling",
  ]);
});

test("semantic edge labels hide in overview and show for focused context", () => {
  const overview = createOverviewGraphView(flashAttentionGraph);
  const focused = {
    ...overview,
    mode: "focus" as const,
    focusedNodeIds: ["sram-tiling", "online-softmax"],
    highlightedNodeIds: ["sram-tiling"],
  };

  expect(
    shouldShowEdgeLabel({
      relation: "part_of",
      source: "flashattention",
      target: "sram-tiling",
      graphView: overview,
    }),
  ).toBe(true);
  expect(
    shouldShowEdgeLabel({
      relation: "explains",
      source: "sram-tiling",
      target: "online-softmax",
      graphView: overview,
    }),
  ).toBe(false);
  expect(
    shouldShowEdgeLabel({
      relation: "explains",
      source: "sram-tiling",
      target: "online-softmax",
      graphView: focused,
    }),
  ).toBe(true);
});
