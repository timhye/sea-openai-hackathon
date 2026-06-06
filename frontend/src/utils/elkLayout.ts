import { Edge, MarkerType, Node } from "@xyflow/react";
import ELK from "elkjs/lib/elk.bundled.js";
import { ConceptGraph, ConceptNode } from "@/types/conceptGraph";

const NODE_WIDTH = 240;
const NODE_HEIGHT = 124;
const ROOT_WIDTH = 300;
const ROOT_HEIGHT = 148;
const TREE_MARGIN_X = 72;
const TREE_MARGIN_Y = 52;
const LAYER_Y_GAP = 205;
const SIBLING_X_GAP = 86;
const DETACHED_X_GAP = 320;
const EDGE_STAGGER_STEP = 18;
const elk = new ELK();

export type ConceptNodeData = ConceptNode & Record<string, unknown>;
export type ConceptFlowNode = Node<ConceptNodeData, "conceptNode">;

export async function createElkLayout(graph: ConceptGraph): Promise<{
  nodes: ConceptFlowNode[];
  edges: Edge[];
}> {
  try {
    return await createLayeredElkLayout(graph);
  } catch {
    return createTopDownTreeLayout(graph);
  }
}

async function createLayeredElkLayout(graph: ConceptGraph) {
  const layoutEdges = getLayoutEdges(graph.edges);
  const layout = await elk.layout({
    id: graph.id,
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "DOWN",
      "elk.edgeRouting": "ORTHOGONAL",
      "elk.spacing.nodeNode": "74",
      "elk.layered.spacing.nodeNodeBetweenLayers": "112",
      "elk.layered.nodePlacement.strategy": "BRANDES_KOEPF",
      "elk.layered.crossingMinimization.strategy": "LAYER_SWEEP",
      "elk.layered.considerModelOrder.strategy": "NODES_AND_EDGES",
      "elk.padding": `[top=${TREE_MARGIN_Y},left=${TREE_MARGIN_X},bottom=${TREE_MARGIN_Y},right=${TREE_MARGIN_X}]`,
    },
    children: graph.nodes.map((node) => ({
      id: node.id,
      width: getNodeWidth(node),
      height: getNodeHeight(node),
    })),
    edges: layoutEdges.map((edge) => ({
      id: `layout:${edge.id}`,
      sources: [edge.source],
      targets: [edge.target],
    })),
  });

  const positions = new Map(
    (layout.children ?? []).map((node) => [
      node.id,
      { x: node.x ?? TREE_MARGIN_X, y: node.y ?? TREE_MARGIN_Y },
    ]),
  );

  const nodes: ConceptFlowNode[] = graph.nodes.map((node) => ({
    id: node.id,
    type: "conceptNode",
    position: positions.get(node.id) ?? { x: TREE_MARGIN_X, y: TREE_MARGIN_Y },
    data: node as ConceptNodeData,
    draggable: true,
    selectable: true,
  }));

  return {
    nodes,
    edges: createFlowEdges(graph),
  };
}

function createTopDownTreeLayout(graph: ConceptGraph) {
  const root = graph.nodes.find((node) => node.id === graph.rootId);

  if (!root) {
    throw new Error(`Missing root node ${graph.rootId}`);
  }

  const nodeById = new Map(graph.nodes.map((node) => [node.id, node]));
  const layoutEdges = getLayoutEdges(graph.edges);
  const childrenByParent = createChildrenByParent(layoutEdges);
  const positions: Record<string, { x: number; y: number }> = {};
  const subtreeWidths = new Map<string, number>();
  const positionedNodeIds = new Set<string>();

  const rootSubtreeWidth = measureSubtreeWidth(
    root.id,
    nodeById,
    childrenByParent,
    subtreeWidths,
  );
  assignSubtreePositions({
    nodeId: root.id,
    depth: 0,
    startX: TREE_MARGIN_X,
    subtreeWidth: rootSubtreeWidth,
    nodeById,
    childrenByParent,
    subtreeWidths,
    positions,
    positionedNodeIds,
  });

  const detachedNodes = graph.nodes.filter((node) => !positionedNodeIds.has(node.id));
  detachedNodes.forEach((node, index) => {
    positions[node.id] = {
      x: TREE_MARGIN_X + rootSubtreeWidth + DETACHED_X_GAP * index,
      y: TREE_MARGIN_Y,
    };
  });

  const nodes: ConceptFlowNode[] = graph.nodes.map((node) => ({
    id: node.id,
    type: "conceptNode",
    position: positions[node.id] ?? { x: TREE_MARGIN_X, y: TREE_MARGIN_Y },
    data: node as ConceptNodeData,
    draggable: true,
    selectable: true,
  }));

  return {
    nodes,
    edges: createFlowEdges(graph),
  };
}

function measureSubtreeWidth(
  nodeId: string,
  nodeById: Map<string, ConceptNode>,
  childrenByParent: Map<string, string[]>,
  subtreeWidths: Map<string, number>,
  visiting = new Set<string>(),
): number {
  const node = nodeById.get(nodeId);
  if (!node) return NODE_WIDTH;
  if (visiting.has(nodeId)) return getNodeWidth(node);
  if (subtreeWidths.has(nodeId)) return subtreeWidths.get(nodeId) ?? NODE_WIDTH;

  visiting.add(nodeId);
  const children = getLayoutChildren(nodeId, nodeById, childrenByParent);
  const ownWidth = getNodeWidth(node);

  if (children.length === 0) {
    subtreeWidths.set(nodeId, ownWidth);
    visiting.delete(nodeId);
    return ownWidth;
  }

  const childrenWidth =
    children.reduce(
      (total, child) =>
        total +
        measureSubtreeWidth(
          child.id,
          nodeById,
          childrenByParent,
          subtreeWidths,
          visiting,
        ),
      0,
    ) +
    SIBLING_X_GAP * (children.length - 1);
  const subtreeWidth = Math.max(ownWidth, childrenWidth);
  subtreeWidths.set(nodeId, subtreeWidth);
  visiting.delete(nodeId);
  return subtreeWidth;
}

function assignSubtreePositions(params: {
  nodeId: string;
  depth: number;
  startX: number;
  subtreeWidth: number;
  nodeById: Map<string, ConceptNode>;
  childrenByParent: Map<string, string[]>;
  subtreeWidths: Map<string, number>;
  positions: Record<string, { x: number; y: number }>;
  positionedNodeIds: Set<string>;
}) {
  const node = params.nodeById.get(params.nodeId);
  if (!node || params.positionedNodeIds.has(params.nodeId)) return;

  const width = getNodeWidth(node);
  const centerX = params.startX + params.subtreeWidth / 2;
  params.positions[params.nodeId] = {
    x: centerX - width / 2,
    y: TREE_MARGIN_Y + params.depth * LAYER_Y_GAP,
  };
  params.positionedNodeIds.add(params.nodeId);

  const children = getLayoutChildren(
    params.nodeId,
    params.nodeById,
    params.childrenByParent,
  );
  const childrenWidth =
    children.reduce(
      (total, child) => total + (params.subtreeWidths.get(child.id) ?? NODE_WIDTH),
      0,
    ) +
    SIBLING_X_GAP * Math.max(0, children.length - 1);
  let childStartX = params.startX + (params.subtreeWidth - childrenWidth) / 2;

  children.forEach((childNode) => {
    const childSubtreeWidth = params.subtreeWidths.get(childNode.id) ?? NODE_WIDTH;
    placeDescendantNodes({
      ...params,
      nodeId: childNode.id,
      depth: params.depth + 1,
      startX: childStartX,
      subtreeWidth: childSubtreeWidth,
    });
    childStartX += childSubtreeWidth + SIBLING_X_GAP;
  });
}

function createChildrenByParent(edges: ConceptGraph["edges"]) {
  return edges.reduce((childrenByParent, edge) => {
    const children = childrenByParent.get(edge.source) ?? [];
    children.push(edge.target);
    childrenByParent.set(edge.source, children);
    return childrenByParent;
  }, new Map<string, string[]>());
}

function getLayoutEdges(edges: ConceptGraph["edges"]) {
  const hasMaterializedHierarchy = edges.some((edge) => edge.relation === "part_of");
  if (!hasMaterializedHierarchy) return edges;
  return edges.filter((edge) => edge.relation === "part_of");
}

function getLayoutChildren(
  parentNodeId: string,
  nodeById: Map<string, ConceptNode>,
  childrenByParent: Map<string, string[]>,
) {
  return (childrenByParent.get(parentNodeId) ?? [])
    .map((nodeId) => nodeById.get(nodeId))
    .filter((node): node is ConceptNode => Boolean(node));
}

function placeDescendantNodes(params: Parameters<typeof assignSubtreePositions>[0]) {
  assignSubtreePositions(params);
}

function createFlowEdges(graph: ConceptGraph): Edge[] {
  const siblingGroups = createSiblingEdgeGroups(graph.edges);
  const seenFlowEdgeIds = new Map<string, number>();

  return graph.edges.map((edge, index) => {
    const group = siblingGroups.get(edge.source) ?? [edge.id];
    const siblingIndex = Math.max(0, group.indexOf(edge.id));
    const center = (group.length - 1) / 2;
    const staggerOffset = Math.round((siblingIndex - center) * EDGE_STAGGER_STEP);
    const flowEdgeId = uniqueFlowEdgeId(edge.id, seenFlowEdgeIds, index);

    return {
      id: flowEdgeId,
      source: edge.source,
      target: edge.target,
    sourceHandle: "source-bottom",
    targetHandle: "target-top",
    type: "smoothstep",
    pathOptions: {
      borderRadius: 22,
      offset: staggerOffset,
    },
    interactionWidth: 18,
    data: {
      relation: edge.relation,
    },
    label: shouldRenderFlowEdgeLabel(edge, group.length, siblingIndex)
      ? edge.label
      : undefined,
    animated: false,
    markerEnd: {
      type: MarkerType.ArrowClosed,
      color: "rgba(99, 102, 241, 0.52)",
      width: 16,
      height: 16,
    },
    style: {
      stroke: "rgba(99, 102, 241, 0.52)",
      strokeWidth: 2.2,
    },
    labelStyle: {
      fill: "#64748b",
      fontSize: 11,
      fontWeight: 700,
    },
    labelBgPadding: [8, 5],
    labelBgBorderRadius: 10,
    labelBgStyle: {
      fill: "rgba(248, 250, 252, 0.92)",
      stroke: "rgba(226, 232, 240, 0.9)",
      strokeWidth: 1,
    },
    };
  });
}

function createSiblingEdgeGroups(edges: ConceptGraph["edges"]) {
  return edges.reduce((groups, edge) => {
    const siblings = groups.get(edge.source) ?? [];
    siblings.push(edge.id);
    groups.set(edge.source, siblings);
    return groups;
  }, new Map<string, string[]>());
}

function uniqueFlowEdgeId(
  edgeId: string,
  seenFlowEdgeIds: Map<string, number>,
  index: number,
) {
  const count = seenFlowEdgeIds.get(edgeId) ?? 0;
  seenFlowEdgeIds.set(edgeId, count + 1);
  return count === 0 ? edgeId : `${edgeId}__flow_${index}`;
}

function shouldRenderFlowEdgeLabel(
  edge: ConceptGraph["edges"][number],
  siblingCount: number,
  siblingIndex: number,
) {
  if (edge.relation !== "part_of") return true;
  if (siblingCount <= 3) return true;
  return siblingIndex === 0;
}

function getNodeWidth(node: ConceptNode) {
  return node.kind === "root" ? ROOT_WIDTH : NODE_WIDTH;
}

function getNodeHeight(node: ConceptNode) {
  return node.kind === "root" ? ROOT_HEIGHT : NODE_HEIGHT;
}
