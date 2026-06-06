import { expect, test } from "@playwright/test";

import { getSourceLinkAttributes } from "../src/utils/sourceLinks";

test("source links open safely with an accessible label", () => {
  expect(
    getSourceLinkAttributes({
      title: "FlashAttention paper",
      type: "paper",
      url: "https://example.com/flashattention",
    }),
  ).toEqual({
    href: "https://example.com/flashattention",
    target: "_blank",
    rel: "noopener noreferrer",
    ariaLabel: "Open source: FlashAttention paper",
  });
});

test("sources without URLs do not render link attributes", () => {
  expect(
    getSourceLinkAttributes({
      title: "Internal note",
      type: "docs",
    }),
  ).toBeNull();
});
