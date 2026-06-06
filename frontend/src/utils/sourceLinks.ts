import type { ConceptSource } from "@/types/conceptGraph";

export interface SourceLinkAttributes {
  href: string;
  target: "_blank";
  rel: "noopener noreferrer";
  ariaLabel: string;
}

export function getSourceLinkAttributes(
  source: ConceptSource,
): SourceLinkAttributes | null {
  if (!source.url) return null;

  return {
    href: source.url,
    target: "_blank",
    rel: "noopener noreferrer",
    ariaLabel: `Open source: ${source.title}`,
  };
}
