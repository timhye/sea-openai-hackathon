import {
  ConceptEdge,
  ConceptGraph,
  ConceptNode,
  ConceptRelationType,
  GraphQueryRoute,
  GraphTraversalMode,
  GraphViewState,
} from "@/types/conceptGraph";

type FocusSubgraphParams = {
  matchedNodeIds: string[];
  nodes: ConceptNode[];
  edges: ConceptEdge[];
  traversalMode?: GraphTraversalMode;
};

type QueryMatchParams = {
  query: string;
  nodes: ConceptNode[];
  edges: ConceptEdge[];
  scopeNodeId?: string;
};

type GraphViewBuildParams = FocusSubgraphParams & {
  previous?: GraphViewState | null;
  selectedNodeId?: string;
};

const QUERY_STOP_WORDS = new Set([
  "a",
  "an",
  "and",
  "are",
  "as",
  "about",
  "does",
  "for",
  "how",
  "is",
  "it",
  "of",
  "on",
  "or",
  "the",
  "this",
  "to",
  "what",
  "why",
]);

const EXPLANATION_TEMPLATES = [
  {
    label: "Mechanism detail",
    category: "Deep dive",
    summaryPrefix: "Breaks down the internal mechanism behind",
    relation: "explains" as const,
  },
  {
    label: "Why it matters",
    category: "Impact",
    summaryPrefix: "Explains the practical reason this concept matters for",
    relation: "motivates" as const,
  },
  {
    label: "Implementation note",
    category: "Implementation",
    summaryPrefix: "Shows what an implementation needs to preserve when using",
    relation: "enables" as const,
  },
  {
    label: "Common pitfall",
    category: "Boundary",
    summaryPrefix: "Names a limitation or mistake to watch for around",
    relation: "limits" as const,
  },
];

const INITIAL_DETAIL_TEMPLATES = [
  {
    label: "Core mechanism",
    category: "Detail",
    summaryPrefix: "Explains the main mechanism inside",
    relation: "explains" as const,
  },
  {
    label: "Why it matters",
    category: "Detail",
    summaryPrefix: "Shows why this branch matters for understanding",
    relation: "motivates" as const,
  },
];

const INITIAL_EXAMPLE_TEMPLATE = {
  label: "Concrete example",
  category: "Example",
  summaryPrefix: "Gives a concrete example of",
  relation: "explains" as const,
};

const IN_DEPTH_TERMS = [
  "break down",
  "deeper",
  "detail",
  "details",
  "exactly",
  "further",
  "go deeper",
  "in depth",
  "step by step",
];

const COMPARE_TERMS = ["compare", "contrast", "difference", "versus", " vs "];
const CITATION_TERMS = ["citation", "citations", "source", "sources", "evidence"];

export function createInitialFullGraph(graph: ConceptGraph): ConceptGraph {
  const nodeIds = new Set(graph.nodes.map((node) => node.id));
  const edgeIds = new Set(graph.edges.map((edge) => edge.id));
  const childrenByParent = createChildrenByParent(graph.edges);
  const nodesToAdd: ConceptNode[] = [];
  const edgesToAdd: ConceptEdge[] = [];
  const rootChildren = getChildNodeIds(graph.rootId, graph.edges);

  graph.nodes
    .filter((node) => rootChildren.includes(node.id))
    .forEach((node) => {
      if ((childrenByParent.get(node.id) ?? []).length > 0) return;

      const detailNodes = createInitialDetailNodes(node);
      detailNodes.forEach((detailNode, index) => {
        if (!nodeIds.has(detailNode.id)) {
          nodeIds.add(detailNode.id);
          nodesToAdd.push(detailNode);
        }

        const edge = createTreeEdge({
          id: `${node.id}-initial-edge-${index + 1}`,
          source: node.id,
          target: detailNode.id,
          relation: INITIAL_DETAIL_TEMPLATES[index]?.relation ?? "explains",
          label: index === 0 ? "explains" : "motivates",
        });
        if (!edgeIds.has(edge.id)) {
          edgeIds.add(edge.id);
          edgesToAdd.push(edge);
        }
      });

      const exampleParent = detailNodes[0];
      const exampleNode = createInitialExampleNode(exampleParent);
      if (!nodeIds.has(exampleNode.id)) {
        nodeIds.add(exampleNode.id);
        nodesToAdd.push(exampleNode);
      }

      const exampleEdge = createTreeEdge({
        id: `${exampleParent.id}-initial-example-edge`,
        source: exampleParent.id,
        target: exampleNode.id,
        relation: INITIAL_EXAMPLE_TEMPLATE.relation,
        label: "example",
      });
      if (!edgeIds.has(exampleEdge.id)) {
        edgeIds.add(exampleEdge.id);
        edgesToAdd.push(exampleEdge);
      }
    });

  if (nodesToAdd.length === 0 && edgesToAdd.length === 0) return graph;

  return {
    ...graph,
    nodes: [...graph.nodes, ...nodesToAdd],
    edges: [...graph.edges, ...edgesToAdd],
  };
}

export function createOverviewGraphView(graph: ConceptGraph): GraphViewState {
  const focusedNodeIds = graph.nodes.map((node) => node.id);

  return {
    mode: "overview",
    focusedNodeIds,
    highlightedNodeIds: [],
    dimmedNodeIds: [],
    collapsedNodeIds: [],
    focusHistory: [],
  };
}

export function buildQueryGraphView({
  matchedNodeIds,
  nodes,
  edges,
  traversalMode = "direct_neighbors",
  previous,
  selectedNodeId,
}: GraphViewBuildParams): GraphViewState {
  const focus = buildFocusSubgraph({
    matchedNodeIds,
    nodes,
    edges,
    traversalMode,
  });

  return {
    mode: "focus",
    selectedNodeId,
    focusedNodeIds: focus.focusedNodeIds,
    highlightedNodeIds: focus.highlightedNodeIds,
    dimmedNodeIds: focus.dimmedNodeIds,
    collapsedNodeIds: [],
    focusHistory: appendFocusHistory(previous),
  };
}

export function createNodeDetailGraphView(
  nodeId: string,
  nodes: ConceptNode[],
  edges: ConceptEdge[],
  previous?: GraphViewState | null,
): GraphViewState {
  const localNodeIds = uniqueIds([
    ...getAncestorNodeIds(nodeId, nodes, edges),
    nodeId,
    ...getChildNodeIds(nodeId, edges),
    ...getSiblingNodeIds(nodeId, nodes, edges),
  ]);

  return {
    mode: "node_detail",
    selectedNodeId: nodeId,
    focusedNodeIds: localNodeIds,
    highlightedNodeIds: [nodeId],
    dimmedNodeIds: nodes
      .map((node) => node.id)
      .filter((candidateId) => !localNodeIds.includes(candidateId)),
    collapsedNodeIds: [],
    focusHistory: appendFocusHistory(previous),
  };
}

export function createExpansionGraphView(params: {
  parentNodeId: string;
  newNodeIds: string[];
  nodes: ConceptNode[];
  edges: ConceptEdge[];
  previous?: GraphViewState | null;
}): GraphViewState {
  const focusedNodeIds = uniqueIds([
    ...getAncestorNodeIds(params.parentNodeId, params.nodes, params.edges),
    params.parentNodeId,
    ...params.newNodeIds,
  ]);

  return {
    mode: "focus",
    selectedNodeId: params.parentNodeId,
    focusedNodeIds,
    highlightedNodeIds: params.newNodeIds,
    dimmedNodeIds: params.nodes
      .map((node) => node.id)
      .filter((candidateId) => !focusedNodeIds.includes(candidateId)),
    collapsedNodeIds: [],
    focusHistory: appendFocusHistory(params.previous),
    newNodeIds: params.newNodeIds,
  };
}

export function shouldShowEdgeLabel({
  relation,
  source,
  target,
  graphView,
}: {
  relation?: ConceptRelationType;
  source: string;
  target: string;
  graphView?: GraphViewState | null;
}): boolean {
  if (relation === "part_of") return true;
  if (!graphView || graphView.mode === "overview") return false;
  if (graphView.mode === "node_detail") return true;

  const highlightedNodeIds = new Set(graphView.highlightedNodeIds);
  if (highlightedNodeIds.has(source) || highlightedNodeIds.has(target)) {
    return true;
  }

  const focusedNodeIds = new Set(graphView.focusedNodeIds);
  return focusedNodeIds.has(source) || focusedNodeIds.has(target);
}

export function buildGraphViewFromFocusedIds(
  focusedNodeIds: string[],
  graph: ConceptGraph,
  focusHistory: string[][] = [],
): GraphViewState {
  const uniqueFocusedIds = uniqueIds(focusedNodeIds);
  const overviewIds = createOverviewGraphView(graph).focusedNodeIds;
  const isOverview =
    uniqueFocusedIds.length === overviewIds.length &&
    overviewIds.every((nodeId) => uniqueFocusedIds.includes(nodeId));

  return {
    mode: isOverview ? "overview" : "focus",
    focusedNodeIds: uniqueFocusedIds,
    highlightedNodeIds: [],
    dimmedNodeIds: graph.nodes
      .map((node) => node.id)
      .filter((nodeId) => !uniqueFocusedIds.includes(nodeId)),
    collapsedNodeIds: [],
    focusHistory,
  };
}

export function buildFocusSubgraph({
  matchedNodeIds,
  nodes,
  edges,
  traversalMode = "direct_neighbors",
}: FocusSubgraphParams): Pick<
  GraphViewState,
  "focusedNodeIds" | "highlightedNodeIds" | "dimmedNodeIds"
> {
  const nodeById = new Map(nodes.map((node) => [node.id, node]));
  const validMatchedIds = uniqueIds(
    matchedNodeIds.filter((nodeId) => nodeById.has(nodeId)),
  );
  const focusedNodeIds = new Set<string>();

  validMatchedIds.forEach((nodeId) => {
    const matchedNode = nodeById.get(nodeId);

    getAncestorNodeIds(nodeId, nodes, edges).forEach((ancestorId) =>
      focusedNodeIds.add(ancestorId),
    );
    focusedNodeIds.add(nodeId);
    getChildNodeIds(nodeId, edges).forEach((childId) => focusedNodeIds.add(childId));

    if (traversalMode === "descendants" || traversalMode === "subtree") {
      getDescendantNodeIds(nodeId, edges).forEach((descendantId) =>
        focusedNodeIds.add(descendantId),
      );
    }

    if (traversalMode === "ancestors") {
      return;
    }

    const relatedSiblings = getSiblingNodeIds(nodeId, nodes, edges).filter(
      (siblingId) => {
        const sibling = nodeById.get(siblingId);
        return sibling?.category === matchedNode?.category;
      },
    );

    relatedSiblings.slice(0, 2).forEach((siblingId) => focusedNodeIds.add(siblingId));
  });

  const focused = uniqueIds([...focusedNodeIds]);

  return {
    focusedNodeIds: focused,
    highlightedNodeIds: validMatchedIds,
    dimmedNodeIds: nodes
      .map((node) => node.id)
      .filter((nodeId) => !focused.includes(nodeId)),
  };
}

export function routeQueryToGraph({
  query,
  selectedNodeId,
  nodes,
  edges,
}: {
  query: string;
  selectedNodeId?: string;
  nodes: ConceptNode[];
  edges: ConceptEdge[];
}): GraphQueryRoute {
  const normalizedQuery = ` ${query.toLowerCase()} `;
  const isInDepth = IN_DEPTH_TERMS.some((term) => normalizedQuery.includes(term));
  const isCompare = COMPARE_TERMS.some((term) => normalizedQuery.includes(term));
  const isCitation = CITATION_TERMS.some((term) => normalizedQuery.includes(term));
  const intent = isCitation
    ? "citation"
    : isCompare
      ? "compare"
      : isInDepth
        ? "in_depth"
        : "general";
  const exactLabelMatch = findExactLabelMatch(query, nodes, selectedNodeId);
  const matchedNodeIds = exactLabelMatch
    ? [exactLabelMatch.id]
    : findMatchingNodeIds({
        query,
        nodes,
        edges,
        scopeNodeId: selectedNodeId,
      });
  const anchorNodeIds =
    selectedNodeId && matchedNodeIds.length === 0 ? [selectedNodeId] : matchedNodeIds;
  const traversalMode: GraphTraversalMode =
    intent === "in_depth"
      ? "descendants"
      : intent === "citation"
        ? "ancestors"
        : "direct_neighbors";
  const shouldBranch =
    intent === "in_depth" &&
    anchorNodeIds.some((nodeId) => getChildNodeIds(nodeId, edges).length < 4);

  return {
    intent,
    matchedNodeIds: anchorNodeIds,
    traversalMode,
    shouldBranch,
  };
}

function findExactLabelMatch(
  query: string,
  nodes: ConceptNode[],
  scopeNodeId?: string,
) {
  if (scopeNodeId) {
    return nodes.find((node) => node.id === scopeNodeId);
  }

  const normalizedQuery = query.toLowerCase();

  return nodes
    .filter((node) => {
      const normalizedLabel = node.label.toLowerCase();
      return normalizedLabel.length > 2 && normalizedQuery.includes(normalizedLabel);
    })
    .sort((first, second) => second.label.length - first.label.length)[0];
}

export function findMatchingNodeIds({
  query,
  nodes,
  edges,
  scopeNodeId,
}: QueryMatchParams): string[] {
  const queryTokens = tokenize(query);
  if (queryTokens.length === 0 && scopeNodeId) return [scopeNodeId];
  if (queryTokens.length === 0) return [];

  const scopedNodeIds = scopeNodeId
    ? new Set([
        scopeNodeId,
        ...getAncestorNodeIds(scopeNodeId, nodes, edges),
        ...getDescendantNodeIds(scopeNodeId, edges),
        ...getChildNodeIds(scopeNodeId, edges),
      ])
    : null;

  const scoredNodes = nodes
    .filter((node) => !scopedNodeIds || scopedNodeIds.has(node.id))
    .map((node) => {
      const haystack = [
        node.label,
        node.category,
        node.summary,
        node.relationToParent ?? "",
      ]
        .join(" ")
        .toLowerCase();
      const label = node.label.toLowerCase();
      const score = queryTokens.reduce((total, token) => {
        if (label.includes(token)) return total + 5;
        if (haystack.includes(token)) return total + 2;
        return total;
      }, 0);

      return { nodeId: node.id, score };
    })
    .filter((result) => result.score > 0)
    .sort((first, second) => second.score - first.score);

  if (scoredNodes.length > 0) {
    return scoredNodes.slice(0, 3).map((result) => result.nodeId);
  }

  if (scopeNodeId) return [scopeNodeId];

  const root = nodes.find((node) => node.kind === "root");
  return root ? [root.id] : nodes.slice(0, 1).map((node) => node.id);
}

export function getAncestorNodeIds(
  nodeId: string,
  nodes: ConceptNode[],
  edges: ConceptEdge[],
): string[] {
  const nodeIds = new Set(nodes.map((node) => node.id));
  const ancestors: string[] = [];
  let currentNodeId = nodeId;
  let guard = 0;

  while (guard < nodes.length) {
    const parentNodeId = getParentNodeId(currentNodeId, edges);
    if (!parentNodeId || !nodeIds.has(parentNodeId)) break;

    ancestors.unshift(parentNodeId);
    currentNodeId = parentNodeId;
    guard += 1;
  }

  return ancestors;
}

export function getChildNodeIds(nodeId: string, edges: ConceptEdge[]): string[] {
  return getStructuralEdges(edges)
    .filter((edge) => edge.source === nodeId)
    .map((edge) => edge.target);
}

export function getDescendantNodeIds(nodeId: string, edges: ConceptEdge[]): string[] {
  const descendants: string[] = [];
  const queue = [...getChildNodeIds(nodeId, edges)];

  while (queue.length > 0) {
    const nextNodeId = queue.shift();
    if (!nextNodeId || descendants.includes(nextNodeId)) continue;

    descendants.push(nextNodeId);
    queue.push(...getChildNodeIds(nextNodeId, edges));
  }

  return descendants;
}

export function getParentNodeId(
  nodeId: string,
  edges: ConceptEdge[],
): string | undefined {
  return getStructuralEdges(edges).find((edge) => edge.target === nodeId)?.source;
}

export function getSiblingNodeIds(
  nodeId: string,
  nodes: ConceptNode[],
  edges: ConceptEdge[],
): string[] {
  const parentNodeId = getParentNodeId(nodeId, edges);
  if (!parentNodeId) return [];

  const nodeIds = new Set(nodes.map((node) => node.id));

  return getChildNodeIds(parentNodeId, edges).filter(
    (childNodeId) => childNodeId !== nodeId && nodeIds.has(childNodeId),
  );
}

export function getNodePath(
  nodeId: string,
  nodes: ConceptNode[],
  edges: ConceptEdge[],
): ConceptNode[] {
  const nodeById = new Map(nodes.map((node) => [node.id, node]));

  return [...getAncestorNodeIds(nodeId, nodes, edges), nodeId]
    .map((pathNodeId) => nodeById.get(pathNodeId))
    .filter((node): node is ConceptNode => Boolean(node));
}

export function createMockExpansion(
  graph: ConceptGraph,
  parentNode: ConceptNode,
): {
  graph: ConceptGraph;
  newNodeIds: string[];
  addedNodes: ConceptNode[];
} {
  const existingChildIds = getChildNodeIds(parentNode.id, graph.edges).filter((nodeId) =>
    nodeId.startsWith(`${parentNode.id}-deep-`),
  );

  if (existingChildIds.length > 0) {
    return {
      graph,
      newNodeIds: existingChildIds,
      addedNodes: graph.nodes.filter((node) => existingChildIds.includes(node.id)),
    };
  }

  const addedNodes = EXPLANATION_TEMPLATES.slice(0, 4).map((template, index) => ({
    id: `${parentNode.id}-deep-${index + 1}`,
    label: `${parentNode.label} ${template.label}`,
    kind: "child" as const,
    category: template.category,
    summary: `${template.summaryPrefix} ${parentNode.label}.`,
    relationToParent: `This deepens the branch under ${parentNode.label}.`,
    support: index < 2 ? ("MEDIUM" as const) : ("WEAK" as const),
    sources: [
      {
        title: `${parentNode.label} mock citation ${index + 1}`,
        type: "placeholder" as const,
      },
    ],
  }));

  const addedEdges: ConceptEdge[] = addedNodes.map((node, index) => ({
    id: `${parentNode.id}-deep-edge-${index + 1}`,
    source: parentNode.id,
    target: node.id,
    relation: EXPLANATION_TEMPLATES[index]?.relation ?? "explains",
    label: index === 0 ? "explains" : "adds context",
  }));

  return {
    graph: {
      ...graph,
      nodes: [...graph.nodes, ...addedNodes],
      edges: [...graph.edges, ...addedEdges],
    },
    newNodeIds: addedNodes.map((node) => node.id),
    addedNodes,
  };
}

function createInitialDetailNodes(parentNode: ConceptNode): ConceptNode[] {
  const customLabels = getInitialDetailLabels(parentNode);

  return INITIAL_DETAIL_TEMPLATES.slice(0, 1).map((template, index) => ({
    id: `${parentNode.id}-initial-${index + 1}`,
    label: customLabels[index] ?? `${parentNode.label} ${template.label}`,
    kind: "child" as const,
    category: template.category,
    summary: `${template.summaryPrefix} ${parentNode.label}.`,
    relationToParent: `This expands the initial full tree under ${parentNode.label}.`,
    support: index === 0 ? ("MEDIUM" as const) : ("WEAK" as const),
    sources: [
      {
        title: `${parentNode.label} initial mock source ${index + 1}`,
        type: "placeholder" as const,
      },
    ],
  }));
}

function createInitialExampleNode(parentNode: ConceptNode): ConceptNode {
  return {
    id: `${parentNode.id}-initial-example`,
    label: `${parentNode.label} example`,
    kind: "child",
    category: INITIAL_EXAMPLE_TEMPLATE.category,
    summary: `${INITIAL_EXAMPLE_TEMPLATE.summaryPrefix} ${parentNode.label}.`,
    relationToParent: `This is a concrete example under ${parentNode.label}.`,
    support: "WEAK",
    sources: [
      {
        title: `${parentNode.label} example placeholder`,
        type: "placeholder",
      },
    ],
  };
}

function getInitialDetailLabels(parentNode: ConceptNode) {
  const labelsByNodeId: Record<string, string[]> = {
    "attention-mechanism": ["Query-key-value flow", "Weighted value aggregation"],
    "gpu-memory": ["SRAM vs HBM", "Memory traffic cost"],
    "sram-tiling": ["Tile blocks", "SRAM reuse"],
    "online-softmax": ["Running maximum", "Running denominator"],
    "hbm-bottleneck": ["HBM reads and writes", "Bandwidth-bound runtime"],
    "fused-kernel": ["Kernel fusion steps", "Launch overhead reduction"],
  };

  return labelsByNodeId[parentNode.id] ?? [
    `${parentNode.label} mechanism`,
    `${parentNode.label} importance`,
  ];
}

function createTreeEdge(edge: {
  id: string;
  source: string;
  target: string;
  relation: ConceptRelationType;
  label: string;
}): ConceptEdge {
  return edge;
}

function createChildrenByParent(edges: ConceptEdge[]) {
  return getStructuralEdges(edges).reduce((childrenByParent, edge) => {
    const children = childrenByParent.get(edge.source) ?? [];
    children.push(edge.target);
    childrenByParent.set(edge.source, children);
    return childrenByParent;
  }, new Map<string, string[]>());
}

function getStructuralEdges(edges: ConceptEdge[]) {
  const hasMaterializedHierarchy = edges.some((edge) => edge.relation === "part_of");
  if (!hasMaterializedHierarchy) return edges;
  return edges.filter((edge) => edge.relation === "part_of");
}

function appendFocusHistory(previous?: GraphViewState | null): string[][] {
  if (!previous || previous.focusedNodeIds.length === 0) return [];

  return [...previous.focusHistory, previous.focusedNodeIds];
}

function tokenize(query: string): string[] {
  return uniqueIds(
    query
      .toLowerCase()
      .split(/[^a-z0-9]+/)
      .map((token) => token.trim())
      .filter((token) => token.length > 1 && !QUERY_STOP_WORDS.has(token)),
  );
}

function uniqueIds(ids: string[]): string[] {
  return Array.from(new Set(ids));
}
