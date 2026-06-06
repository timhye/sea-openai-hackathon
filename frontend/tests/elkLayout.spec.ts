import { expect, test } from "@playwright/test";

import { ConceptGraph } from "../src/types/conceptGraph";
import { createElkLayout } from "../src/utils/elkLayout";

const graphWithSemanticCycle: ConceptGraph = {
  id: "layout-cycle",
  title: "Layout Cycle",
  topic: "Layout Cycle",
  description: "A graph whose semantic links should not define tree layout.",
  layoutMode: "learning-path",
  rootId: "root",
  nodes: [
    {
      id: "root",
      label: "Root",
      kind: "root",
      category: "Root concept",
      summary: "Root summary",
      support: "STRONG",
    },
    {
      id: "child-a",
      label: "Child A",
      kind: "child",
      category: "Root",
      summary: "Child summary",
      support: "MEDIUM",
    },
    {
      id: "child-b",
      label: "Child B",
      kind: "child",
      category: "Root",
      summary: "Child summary",
      support: "MEDIUM",
    },
  ],
  edges: [
    {
      id: "root:part_of:child-a",
      source: "root",
      target: "child-a",
      relation: "part_of",
      label: "contains",
    },
    {
      id: "root:part_of:child-b",
      source: "root",
      target: "child-b",
      relation: "part_of",
      label: "contains",
    },
    {
      id: "child-a:compares_with:root",
      source: "child-a",
      target: "root",
      relation: "compares_with",
      label: "compares with",
    },
  ],
};

test("ELK layout ignores semantic links when materialized hierarchy exists", async () => {
  const layout = await createElkLayout(graphWithSemanticCycle);
  const root = layout.nodes.find((node) => node.id === "root");
  const childA = layout.nodes.find((node) => node.id === "child-a");
  const childB = layout.nodes.find((node) => node.id === "child-b");

  expect(layout.edges).toHaveLength(graphWithSemanticCycle.edges.length);
  expect(root).toBeTruthy();
  expect(childA).toBeTruthy();
  expect(childB).toBeTruthy();
  expect(childA!.position.y).toBeGreaterThan(root!.position.y);
  expect(childB!.position.y).toBeGreaterThan(root!.position.y);
});
