"use client";

import {
  ComponentProps,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  applyNodeChanges,
  Background,
  BackgroundVariant,
  Controls,
  Edge,
  MiniMap,
  NodeChange,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from "@xyflow/react";
import { ChevronLeft, Maximize2, RotateCcw } from "lucide-react";
import "@xyflow/react/dist/style.css";

import {
  ConceptGraph,
  ConceptNode,
  ConceptRelationType,
  GraphViewState,
  NodeVisualRole,
} from "@/types/conceptGraph";
import { ConceptNodeCard } from "@/components/ConceptNodeCard";
import { ConceptFlowNode, createElkLayout } from "@/utils/elkLayout";
import { useChatStore } from "@/store/useChatStore";
import { getNodePath, shouldShowEdgeLabel } from "@/utils/graphView";

interface ConceptGraphCardProps {
  graph: ConceptGraph;
  graphView?: GraphViewState | null;
  status?: string;
}

const nodeTypes = {
  conceptNode: ConceptNodeCard,
};
type ConceptNodeTypes = typeof nodeTypes;
type ReactFlowProps = ComponentProps<typeof ReactFlow>;

export function ConceptGraphCard({ graph, graphView, status }: ConceptGraphCardProps) {
  const [nodes, setNodes] = useState<ConceptFlowNode[]>([]);
  const [edges, setEdges] = useState<Edge[]>([]);
  const [fitTreeSignal, setFitTreeSignal] = useState(0);
  const didDragNodeRef = useRef(false);
  const dragSuppressTimeoutRef = useRef<number | null>(null);
  const openNode = useChatStore((state) => state.openNode);
  const currentGraphView = useChatStore((state) => state.graphView);
  const resetGraphView = useChatStore((state) => state.resetGraphView);
  const goBackGraphView = useChatStore((state) => state.goBackGraphView);
  const effectiveGraphView = graphView ?? currentGraphView;

  const handleNodesChange = useCallback((changes: NodeChange[]) => {
    setNodes((currentNodes) =>
      applyNodeChanges(changes, currentNodes) as ConceptFlowNode[],
    );
  }, []);

  useEffect(() => {
    let mounted = true;

    queueMicrotask(() => {
      if (!mounted) return;
      setNodes([]);
      setEdges([]);
    });

    createElkLayout(graph).then((layout) => {
      if (!mounted) return;
      setNodes(layout.nodes);
      setEdges(layout.edges);
    });

    return () => {
      mounted = false;
    };
  }, [graph]);

  useEffect(() => {
    return () => {
      if (dragSuppressTimeoutRef.current) {
        window.clearTimeout(dragSuppressTimeoutRef.current);
      }
    };
  }, []);

  const focusLabel = useMemo(
    () => getFocusLabel(graph, effectiveGraphView),
    [graph, effectiveGraphView],
  );
  const canGoBack = Boolean(effectiveGraphView?.focusHistory.length);

  return (
    <article className="flex h-full min-h-0 flex-col overflow-hidden rounded-[32px] border border-slate-200/90 bg-gradient-to-b from-white to-slate-50 shadow-2xl shadow-slate-900/10">
      <div className="flex shrink-0 flex-col gap-4 border-b border-slate-200/80 px-6 py-5 md:flex-row md:items-start md:justify-between">
        <div>
          <div className="mb-2 text-xs font-extrabold uppercase tracking-[0.18em] text-indigo-600">
            Run progress
          </div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-950">
            {graph.title}
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500">
            {graph.description}
          </p>
          {status ? (
            <div className="mt-3 inline-flex rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-600">
              Status: {status}
            </div>
          ) : null}
        </div>

        <div className="flex shrink-0 gap-2">
          <span className="rounded-full bg-indigo-50 px-3 py-1.5 text-xs font-bold text-indigo-600">
            {graph.nodes.length} steps
          </span>
          <span className="rounded-full bg-slate-100 px-3 py-1.5 text-xs font-bold text-slate-600">
            {graph.edges.length} dependencies
          </span>
        </div>
      </div>

      <div className="flex shrink-0 flex-col gap-3 border-b border-slate-200/70 bg-white/70 px-5 py-3 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0 text-sm font-semibold text-slate-600">
          <span className="text-slate-400">
            {effectiveGraphView?.mode === "overview" ? "Viewing:" : "Focused on:"}
          </span>{" "}
          <span className="text-slate-900">{focusLabel}</span>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={goBackGraphView}
            disabled={!canGoBack}
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-bold text-slate-600 shadow-sm transition hover:border-indigo-200 hover:text-indigo-600 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronLeft size={14} strokeWidth={2.5} />
            Back
          </button>
          <button
            type="button"
            onClick={() => setFitTreeSignal((current) => current + 1)}
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-bold text-slate-600 shadow-sm transition hover:border-indigo-200 hover:text-indigo-600"
          >
            <Maximize2 size={13} strokeWidth={2.5} />
            Fit plan
          </button>
          <button
            type="button"
            onClick={resetGraphView}
            className="inline-flex items-center gap-1.5 rounded-full bg-slate-950 px-3 py-1.5 text-xs font-bold text-white shadow-sm transition hover:bg-slate-800"
          >
            <RotateCcw size={13} strokeWidth={2.5} />
            Reset view
          </button>
        </div>
      </div>

      <div
        className="graph-canvas-shell m-4 min-h-0 flex-1 overflow-hidden rounded-[28px] border border-slate-200 bg-slate-50"
      >
        <ReactFlowProvider>
          {nodes.length > 0 ? (
            <ConceptFlowCanvas
              nodes={nodes}
              edges={edges}
              graphView={effectiveGraphView}
              fitTreeSignal={fitTreeSignal}
              nodeTypes={nodeTypes}
              onNodesChange={handleNodesChange}
              onNodeDragStart={() => {
                if (dragSuppressTimeoutRef.current) {
                  window.clearTimeout(dragSuppressTimeoutRef.current);
                }
                didDragNodeRef.current = true;
              }}
              onNodeDrag={() => {
                didDragNodeRef.current = true;
              }}
              onNodeDragStop={() => {
                dragSuppressTimeoutRef.current = window.setTimeout(() => {
                  didDragNodeRef.current = false;
                  dragSuppressTimeoutRef.current = null;
                }, 1000);
              }}
              onNodeClick={(_, node) => {
                if (didDragNodeRef.current) return;
                openNode(node.data as unknown as ConceptNode);
              }}
            />
          ) : (
            <div className="flex h-full items-center justify-center text-sm font-semibold text-slate-500">
              Laying out execution plan...
            </div>
          )}
        </ReactFlowProvider>
      </div>
    </article>
  );
}

function ConceptFlowCanvas({
  nodes,
  edges,
  graphView,
  fitTreeSignal,
  nodeTypes,
  onNodesChange,
  onNodeDragStart,
  onNodeDrag,
  onNodeDragStop,
  onNodeClick,
}: {
  nodes: ConceptFlowNode[];
  edges: Edge[];
  graphView?: GraphViewState | null;
  fitTreeSignal: number;
  nodeTypes: ConceptNodeTypes;
  onNodesChange: (changes: NodeChange[]) => void;
  onNodeDragStart: NonNullable<ReactFlowProps["onNodeDragStart"]>;
  onNodeDrag: NonNullable<ReactFlowProps["onNodeDrag"]>;
  onNodeDragStop: NonNullable<ReactFlowProps["onNodeDragStop"]>;
  onNodeClick: NonNullable<ReactFlowProps["onNodeClick"]>;
}) {
  const flow = useReactFlow<ConceptFlowNode, Edge>();
  const nodesRef = useRef(nodes);
  const renderNodes = useMemo(() => applyGraphViewToNodes(nodes, graphView), [
    nodes,
    graphView,
  ]);
  const renderEdges = useMemo(() => applyGraphViewToEdges(edges, graphView), [
    edges,
    graphView,
  ]);
  const nodeIdsKey = useMemo(() => nodes.map((node) => node.id).join("|"), [nodes]);
  const viewportKey = useMemo(
    () =>
      [
        graphView?.mode ?? "none",
        graphView?.selectedNodeId ?? "",
        graphView?.focusedNodeIds.join("|") ?? "",
        graphView?.highlightedNodeIds.join("|") ?? "",
      ].join(":"),
    [graphView],
  );
  const viewportFocusIdsKey = graphView?.focusedNodeIds.join("|") ?? "";
  const lastFitTreeSignalRef = useRef(fitTreeSignal);

  useEffect(() => {
    nodesRef.current = nodes;
  }, [nodes]);

  useEffect(() => {
    const currentNodes = nodesRef.current;
    if (currentNodes.length === 0) return;

    const fitWholeTree = fitTreeSignal !== lastFitTreeSignalRef.current;
    lastFitTreeSignalRef.current = fitTreeSignal;
    const focusedNodeIds = fitWholeTree
      ? currentNodes.map((node) => node.id)
      : viewportFocusIdsKey
      ? viewportFocusIdsKey.split("|")
      : currentNodes.map((node) => node.id);
    const targetNodes = focusedNodeIds
      .filter((nodeId) => currentNodes.some((node) => node.id === nodeId))
      .map((nodeId) => ({ id: nodeId }));
    const frameId = window.requestAnimationFrame(() => {
      void flow.fitView({
        nodes: targetNodes.length > 0 ? targetNodes : undefined,
        padding: graphView?.mode === "overview" || fitWholeTree ? 0.16 : 0.34,
        duration: 450,
        minZoom: 0.35,
        maxZoom: graphView?.mode === "overview" || fitWholeTree ? 1.02 : 1.18,
      });
    });

    return () => window.cancelAnimationFrame(frameId);
  }, [
    fitTreeSignal,
    flow,
    graphView?.mode,
    nodeIdsKey,
    viewportFocusIdsKey,
    viewportKey,
  ]);

  return (
    <ReactFlow
      nodes={renderNodes}
      edges={renderEdges}
      nodeTypes={nodeTypes}
      fitView
      fitViewOptions={{ padding: 0.22 }}
      minZoom={0.35}
      maxZoom={1.7}
      nodesDraggable
      nodesConnectable={false}
      elementsSelectable
      onNodesChange={onNodesChange}
      onNodeDragStart={onNodeDragStart}
      onNodeDrag={onNodeDrag}
      onNodeDragStop={onNodeDragStop}
      onNodeClick={onNodeClick}
      panOnDrag
      zoomOnScroll
      zoomOnPinch
      zoomOnDoubleClick
      selectionOnDrag={false}
      preventScrolling
      proOptions={{ hideAttribution: true }}
    >
      <Background
        color="#cbd5e1"
        gap={28}
        size={1.2}
        variant={BackgroundVariant.Dots}
      />
      <MiniMap
        pannable
        zoomable
        position="bottom-left"
        nodeColor={getMiniMapNodeColor}
        nodeStrokeColor="#ffffff"
        nodeBorderRadius={6}
        maskColor="rgba(15, 23, 42, 0.08)"
        className="!rounded-xl !border !border-slate-200 !bg-white/90 !shadow-lg"
      />
      <Controls
        position="bottom-right"
        showInteractive={false}
        className="!rounded-xl !border !border-slate-200 !bg-white/95 !shadow-lg"
      />
    </ReactFlow>
  );
}

function applyGraphViewToNodes(
  nodes: ConceptFlowNode[],
  graphView?: GraphViewState | null,
): ConceptFlowNode[] {
  if (!graphView) return nodes;

  const highlightedNodeIds = new Set(graphView.highlightedNodeIds);
  const focusedNodeIds = new Set(graphView.focusedNodeIds);
  const dimmedNodeIds = new Set(graphView.dimmedNodeIds);
  const newNodeIds = new Set(graphView.newNodeIds ?? []);

  return nodes.map((node) => {
    const visualRole = getVisualRole(node.id, graphView, {
      highlightedNodeIds,
      focusedNodeIds,
      dimmedNodeIds,
      newNodeIds,
    });

    return {
      ...node,
      data: {
        ...node.data,
        visualRole,
        isDimmed: visualRole === "dimmed",
        isNew: newNodeIds.has(node.id),
      },
    };
  });
}

function applyGraphViewToEdges(
  edges: Edge[],
  graphView?: GraphViewState | null,
): Edge[] {
  if (!graphView || graphView.mode === "overview") {
    return edges.map((edge) => ({
      ...edge,
      label: shouldShowEdgeLabel({
        relation: getEdgeRelation(edge),
        source: edge.source,
        target: edge.target,
        graphView,
      })
        ? edge.label
        : undefined,
    }));
  }

  const focusedNodeIds = new Set(graphView.focusedNodeIds);
  const highlightedNodeIds = new Set(graphView.highlightedNodeIds);
  const dimmedNodeIds = new Set(graphView.dimmedNodeIds);

  return edges.map((edge) => {
    const isDimmed = dimmedNodeIds.has(edge.source) || dimmedNodeIds.has(edge.target);
    const isFocused = focusedNodeIds.has(edge.source) && focusedNodeIds.has(edge.target);
    const isHighlighted =
      highlightedNodeIds.has(edge.source) || highlightedNodeIds.has(edge.target);

    return {
      ...edge,
      label: shouldShowEdgeLabel({
        relation: getEdgeRelation(edge),
        source: edge.source,
        target: edge.target,
        graphView,
      })
        ? edge.label
        : undefined,
      animated: isHighlighted,
      style: {
        ...edge.style,
        opacity: isDimmed ? 0.16 : isFocused ? 0.82 : 0.28,
        stroke: isHighlighted
          ? "rgba(79, 70, 229, 0.88)"
          : "rgba(99, 102, 241, 0.48)",
        strokeWidth: isHighlighted ? 3 : 2,
      },
      labelStyle: {
        ...edge.labelStyle,
        fill: isDimmed ? "#94a3b8" : "#475569",
        opacity: isDimmed ? 0.28 : 0.9,
      },
      labelBgStyle: {
        ...edge.labelBgStyle,
        opacity: isDimmed ? 0.18 : 0.9,
      },
    };
  });
}

function getEdgeRelation(edge: Edge): ConceptRelationType | undefined {
  return edge.data?.relation as ConceptRelationType | undefined;
}

function getVisualRole(
  nodeId: string,
  graphView: GraphViewState,
  sets: {
    highlightedNodeIds: Set<string>;
    focusedNodeIds: Set<string>;
    dimmedNodeIds: Set<string>;
    newNodeIds: Set<string>;
  },
): NodeVisualRole {
  if (graphView.selectedNodeId === nodeId) return "selected";
  if (sets.newNodeIds.has(nodeId)) return "new";
  if (sets.highlightedNodeIds.has(nodeId)) return "answer_node";
  if (sets.dimmedNodeIds.has(nodeId)) return "dimmed";
  if (sets.focusedNodeIds.has(nodeId)) {
    return graphView.mode === "overview" ? "context" : "focused";
  }

  return "context";
}

function getFocusLabel(graph: ConceptGraph, graphView?: GraphViewState | null) {
  if (!graphView || graphView.mode === "overview") {
    return "Execution plan";
  }

  const targetNodeId =
    graphView.selectedNodeId ??
    graphView.highlightedNodeIds[0] ??
    graphView.focusedNodeIds.find((nodeId) => nodeId !== graph.rootId);
  const path = targetNodeId ? getNodePath(targetNodeId, graph.nodes, graph.edges) : [];

  if (path.length === 0) return graph.title;

  return path.map((node) => node.label).join(" / ");
}

function getMiniMapNodeColor(node: ConceptFlowNode) {
  if (node.data.kind === "root") return "#4f46e5";
  if (node.data.visualRole === "selected") return "#2563eb";
  if (node.data.visualRole === "answer_node") return "#10b981";
  if (node.data.visualRole === "dimmed") return "#cbd5e1";
  return "#94a3b8";
}
