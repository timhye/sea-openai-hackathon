import assert from "node:assert/strict";
import { test } from "node:test";

import { displayEdgeEndpoints, edgeIdentity } from "./graphModel.js";

test("displayEdgeEndpoints reverses backend hierarchy edges", () => {
  assert.deepEqual(
    displayEdgeEndpoints({
      source: "child",
      target: "parent",
      type: "part_of",
    }),
    { source: "parent", target: "child" },
  );
});

test("displayEdgeEndpoints keeps semantic edge direction", () => {
  assert.deepEqual(
    displayEdgeEndpoints({
      source: "limitation",
      target: "concept",
      type: "limits",
    }),
    { source: "limitation", target: "concept" },
  );
});

test("edgeIdentity includes relationship type", () => {
  const first = edgeIdentity({ source: "a", target: "b", type: "part_of" });
  const second = edgeIdentity({ source: "a", target: "b", type: "explains" });

  assert.notEqual(first, second);
});
