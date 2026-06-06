import { expect, test } from "@playwright/test";

import {
  fileLabelFromArtifact,
  formatArtifactData,
  linkFromArtifact,
  tableFromArtifact,
} from "../src/utils/artifacts";

test("artifact data is formatted as escaped text or stable json", () => {
  expect(formatArtifactData("## Report\n<script>alert(1)</script>")).toBe(
    "## Report\n<script>alert(1)</script>",
  );
  expect(formatArtifactData({ ok: true, count: 2 })).toBe(
    JSON.stringify({ ok: true, count: 2 }, null, 2),
  );
});

test("link artifacts only allow http and https urls", () => {
  expect(linkFromArtifact("https://example.com/report")).toBe(
    "https://example.com/report",
  );
  expect(linkFromArtifact({ url: "javascript:alert(1)" })).toBeNull();
  expect(linkFromArtifact({ url: "file:///etc/passwd" })).toBeNull();
});

test("table artifacts require string columns and object rows", () => {
  expect(
    tableFromArtifact({
      columns: ["name", "status", 3],
      rows: [{ name: "Artifact", status: "ready" }, "bad"],
    }),
  ).toEqual({
    columns: ["name", "status"],
    rows: [{ name: "Artifact", status: "ready" }],
  });
});

test("file artifacts render a label without exposing active content", () => {
  expect(fileLabelFromArtifact({ path: "reports/task.md" })).toBe(
    "reports/task.md",
  );
  expect(fileLabelFromArtifact({})).toBe("Generated file");
});
