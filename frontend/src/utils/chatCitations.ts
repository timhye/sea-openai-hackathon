import { ConceptNode } from "@/types/conceptGraph";

export function uniqueCitedNodes(
  citedNodeIds: string[] | undefined,
  nodes: ConceptNode[],
): ConceptNode[] {
  if (!citedNodeIds?.length || nodes.length === 0) return [];

  const nodeById = new Map(nodes.map((node) => [node.id, node]));
  const seen = new Set<string>();
  const citedNodes: ConceptNode[] = [];

  citedNodeIds.forEach((nodeId) => {
    if (seen.has(nodeId)) return;
    const node = nodeById.get(nodeId);
    if (!node) return;

    seen.add(nodeId);
    citedNodes.push(node);
  });

  return citedNodes;
}
