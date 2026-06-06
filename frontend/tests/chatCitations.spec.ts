import { expect, test } from "@playwright/test";

import { ConceptNode } from "../src/types/conceptGraph";
import { uniqueCitedNodes } from "../src/utils/chatCitations";

const nodes: ConceptNode[] = [
  {
    id: "explain_kv_caching",
    label: "explain kv caching",
    kind: "root",
    category: "Root",
    summary: "KV caching overview.",
    support: "STRONG",
  },
  {
    id: "cache_stampede",
    label: "Cache Stampede",
    kind: "child",
    category: "Failure Modes",
    summary: "Cache stampede detail.",
    support: "MEDIUM",
  },
  {
    id: "mechanism",
    label: "Mechanism",
    kind: "child",
    category: "Mechanism",
    summary: "Mechanism detail.",
    support: "MEDIUM",
  },
];

test("citation chips dedupe repeated node ids while preserving first order", () => {
  const citedNodes = uniqueCitedNodes(
    [
      "explain_kv_caching",
      "cache_stampede",
      "explain_kv_caching",
      "missing",
      "mechanism",
      "cache_stampede",
    ],
    nodes,
  );

  expect(citedNodes.map((node) => node.id)).toEqual([
    "explain_kv_caching",
    "cache_stampede",
    "mechanism",
  ]);
});
