import {
  BackendEdge,
  BackendGraphSnapshot,
  BackendNode,
  BackendSource,
  BackendStreamEvent,
} from "@/types/backendGraph";
import {
  ConceptEdge,
  ConceptGraph,
  ConceptNode,
  ConceptRelationType,
  ConceptSource,
  SupportLevel,
} from "@/types/conceptGraph";

export function emptyBackendSnapshot(): BackendGraphSnapshot {
  return { nodes: [], edges: [], sources: [], initial_answer: null };
}

export function applyBackendStreamEvent(
  snapshot: BackendGraphSnapshot,
  event: BackendStreamEvent,
): BackendGraphSnapshot {
  switch (event.type) {
    case "snapshot":
      return cloneSnapshot(event.data);
    case "node_added":
      return {
        ...snapshot,
        nodes: upsertById(snapshot.nodes, event.data),
      };
    case "node_updated":
      return {
        ...snapshot,
        nodes: snapshot.nodes.map((node) =>
          node.id === event.data.id ? { ...node, ...event.data } : node,
        ),
      };
    case "node_removed":
      return {
        ...snapshot,
        nodes: snapshot.nodes.filter((node) => node.id !== event.data.id),
        edges: snapshot.edges.filter(
          (edge) => edge.source !== event.data.id && edge.target !== event.data.id,
        ),
      };
    case "edge_added":
      return {
        ...snapshot,
        edges: upsertEdge(snapshot.edges, event.data),
      };
    case "edge_removed":
      return {
        ...snapshot,
        edges: snapshot.edges.filter(
          (edge) =>
            edge.source !== event.data.source ||
            edge.target !== event.data.target ||
            edge.type !== event.data.type,
        ),
      };
    default:
      return snapshot;
  }
}

export function backendSnapshotToConceptGraph(
  runId: string,
  topic: string,
  snapshot: BackendGraphSnapshot,
): ConceptGraph {
  const normalizedSnapshot = withUniqueNodeIds(snapshot);
  const root = findRoot(normalizedSnapshot.nodes, topic);
  const sourceById = new Map(normalizedSnapshot.sources.map((source) => [source.local_id, source]));
  const nodeById = new Map(normalizedSnapshot.nodes.map((node) => [node.id, node]));
  const edges = dedupeBackendEdges(
    withImpliedHierarchyEdges(
      normalizedSnapshot.nodes,
      normalizedSnapshot.edges,
      nodeById,
    ),
  );

  return {
    id: runId,
    title: `${root?.label ?? topic} Concept Map`,
    topic: root?.label ?? topic,
    description: "A live generated knowledge graph built from typed backend graph state.",
    layoutMode: "learning-path",
    rootId: root?.id ?? slugify(topic),
    nodes: normalizedSnapshot.nodes.map((node) => toConceptNode(node, edges, sourceById, nodeById)),
    edges: edges.map(toConceptEdge),
  };
}

function withUniqueNodeIds(snapshot: BackendGraphSnapshot): BackendGraphSnapshot {
  const counts = new Map<string, number>();
  const firstUniqueIdByOriginal = new Map<string, string>();
  const nodes = snapshot.nodes.map((node) => {
    const nextCount = (counts.get(node.id) ?? 0) + 1;
    counts.set(node.id, nextCount);
    const uniqueId = nextCount === 1 ? node.id : `${node.id}__${nextCount}`;
    if (!firstUniqueIdByOriginal.has(node.id)) {
      firstUniqueIdByOriginal.set(node.id, uniqueId);
    }
    return { ...node, id: uniqueId };
  });

  return {
    nodes: nodes.map((node) => ({
      ...node,
      parent_id: node.parent_id
        ? firstUniqueIdByOriginal.get(node.parent_id) ?? node.parent_id
        : node.parent_id,
    })),
    edges: snapshot.edges.map((edge) => ({
      ...edge,
      source: firstUniqueIdByOriginal.get(edge.source) ?? edge.source,
      target: firstUniqueIdByOriginal.get(edge.target) ?? edge.target,
    })),
    sources: snapshot.sources,
  };
}

function cloneSnapshot(snapshot: BackendGraphSnapshot): BackendGraphSnapshot {
  return {
    nodes: snapshot.nodes.map((node) => ({ ...node, sources: node.sources?.map((source) => ({ ...source })) })),
    edges: snapshot.edges.map((edge) => ({ ...edge })),
    sources: snapshot.sources.map((source) => ({ ...source })),
    initial_answer: snapshot.initial_answer
      ? {
          ...snapshot.initial_answer,
          supporting_nodes: snapshot.initial_answer.supporting_nodes?.map((node) => ({
            ...node,
          })),
        }
      : snapshot.initial_answer ?? null,
  };
}

function upsertById<T extends { id: string }>(items: T[], item: T): T[] {
  const exists = items.some((candidate) => candidate.id === item.id);
  if (!exists) return [...items, item];
  return items.map((candidate) => (candidate.id === item.id ? item : candidate));
}

function upsertEdge(edges: BackendEdge[], edge: BackendEdge): BackendEdge[] {
  const exists = edges.some((candidate) => edgeKey(candidate) === edgeKey(edge));
  if (!exists) return [...edges, edge];
  return edges.map((candidate) => (edgeKey(candidate) === edgeKey(edge) ? edge : candidate));
}

function dedupeBackendEdges(edges: BackendEdge[]): BackendEdge[] {
  const seen = new Set<string>();
  const result: BackendEdge[] = [];
  edges.forEach((edge) => {
    const key = edgeKey(edge);
    if (seen.has(key)) return;
    seen.add(key);
    result.push(edge);
  });
  return result;
}

function edgeKey(edge: Pick<BackendEdge, "source" | "target" | "type">): string {
  return `${edge.source}:${edge.type}:${edge.target}`;
}

function withImpliedHierarchyEdges(
  nodes: BackendNode[],
  edges: BackendEdge[],
  nodeById: Map<string, BackendNode>,
): BackendEdge[] {
  const knownEdges = new Set(edges.map(edgeKey));
  const nextEdges = [...edges];

  nodes.forEach((node) => {
    if (!node.parent_id || node.layer === "L0" || !nodeById.has(node.parent_id)) {
      return;
    }

    const impliedEdge: BackendEdge = {
      source: node.id,
      target: node.parent_id,
      type: "part_of",
      label: "part_of",
      reason: `${node.label} is part of ${nodeById.get(node.parent_id)?.label ?? node.parent_id}`,
      support_level: "strong",
    };
    const key = edgeKey(impliedEdge);
    if (!knownEdges.has(key)) {
      knownEdges.add(key);
      nextEdges.push(impliedEdge);
    }
  });

  return nextEdges;
}

function findRoot(nodes: BackendNode[], topic: string): BackendNode | undefined {
  return (
    nodes.find((node) => node.layer === "L0") ??
    nodes.find((node) => !node.parent_id) ??
    nodes.find((node) => node.id === slugify(topic)) ??
    nodes[0]
  );
}

function toConceptNode(
  node: BackendNode,
  edges: BackendEdge[],
  sourceById: Map<number, BackendSource>,
  nodeById: Map<string, BackendNode>,
): ConceptNode {
  const parentEdge = edges.find(
    (edge) => edge.type === "part_of" && edge.source === node.id,
  );
  const parent = node.parent_id ? nodeById.get(node.parent_id) : undefined;

  return {
    id: node.id,
    label: node.label,
    kind: node.layer === "L0" ? "root" : "child",
    category: node.layer === "L0" ? "Root step" : parent?.label ?? node.layer,
    summary: node.summary,
    relationToParent: parentEdge?.reason,
    support: toSupport(node.support_level),
    sources: sourcesForNode(node, sourceById),
  };
}

function toConceptEdge(edge: BackendEdge): ConceptEdge {
  const isHierarchy = edge.type === "part_of";
  return {
    id: edgeKey(edge),
    source: isHierarchy ? edge.target : edge.source,
    target: isHierarchy ? edge.source : edge.target,
    relation: edge.type as ConceptRelationType,
    label: isHierarchy ? "contains" : edge.label ?? edge.type,
    sourceIds: edge.source_ids,
  };
}

function toSupport(level?: string): SupportLevel {
  if (level === "strong") return "STRONG";
  if (level === "weak") return "WEAK";
  return "MEDIUM";
}

function sourcesForNode(node: BackendNode, sourceById: Map<number, BackendSource>): ConceptSource[] {
  const directSources = node.sources ?? [];
  const idSources = (node.source_ids ?? [])
    .map((id) => sourceById.get(id))
    .filter((source): source is BackendSource => Boolean(source));
  const merged = directSources.length > 0 ? directSources : idSources;

  return merged.map((source) => ({
    title: source.title,
    type: sourceType(source),
    url: source.url,
  }));
}

function sourceType(source: BackendSource): ConceptSource["type"] {
  const text = `${source.title} ${source.publisher} ${source.url}`.toLowerCase();
  if (text.includes("arxiv") || text.includes("paper")) return "paper";
  if (text.includes("docs") || text.includes("documentation")) return "docs";
  if (text.includes("blog")) return "blog";
  return "placeholder";
}

function slugify(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "task";
}
