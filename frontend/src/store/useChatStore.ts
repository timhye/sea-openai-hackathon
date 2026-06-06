"use client";

import { create } from "zustand";
import {
  ChatMessage,
  ConceptGraph,
  ConceptNode,
  GraphLifecyclePhase,
  GraphViewState,
} from "@/types/conceptGraph";
import { BackendGraphSnapshot, BackendQueryResult, BackendStreamEvent } from "@/types/backendGraph";
import {
  applyBackendStreamEvent,
  backendSnapshotToConceptGraph,
  emptyBackendSnapshot,
} from "@/utils/backendGraphAdapter";
import {
  buildGraphViewFromFocusedIds,
  buildQueryGraphView,
  createExpansionGraphView,
  createNodeDetailGraphView,
  createOverviewGraphView,
} from "@/utils/graphView";

interface ChatState {
  messages: ChatMessage[];
  activeGraph: ConceptGraph | null;
  activeRunId: string | null;
  graphView: GraphViewState | null;
  lifecyclePhase: GraphLifecyclePhase;
  graphStatus: string;
  hasInitialFullGraphBuilt: boolean;
  graphVersion: number;
  selectedNode: ConceptNode | null;
  isDrawerOpen: boolean;
  submitTopic: (topic: string) => Promise<void>;
  openNode: (node: ConceptNode) => void;
  closeDrawer: () => void;
  clearSelectedNode: () => void;
  resetGraphView: () => void;
  goBackGraphView: () => void;
  restoreGraphView: (graphView?: GraphViewState, citedNodeIds?: string[]) => void;
  focusNode: (nodeId: string) => void;
  expandNode: (node: ConceptNode) => Promise<void>;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function makeId() {
  return crypto.randomUUID();
}

function getNewMapTopic(topic: string) {
  const match = topic.match(/^(?:new|build|create)\s+(?:concept\s+)?map\s*:?\s+(.+)$/i);
  return match?.[1]?.trim();
}

function findNode(graph: ConceptGraph | null, nodeId?: string) {
  if (!graph || !nodeId) return undefined;

  return graph.nodes.find((node) => node.id === nodeId);
}

function updateAssistantMessage(
  messages: ChatMessage[],
  id: string,
  patch: Partial<Extract<ChatMessage, { role: "assistant" }>>,
): ChatMessage[] {
  return messages.map((message) =>
    message.id === id && message.role === "assistant"
      ? { ...message, ...patch, role: "assistant" }
      : message,
  );
}

function graphStatusForEvent(event: BackendStreamEvent) {
  if (event.type !== "stage") return undefined;

  const layer = event.data.layer ?? event.layer;
  const layerPrefix = layer ? `${layer}: ` : "";
  const stage = event.data.stage.replace(/_/g, " ");
  return `${layerPrefix}${stage}`;
}

function queryResultText(result: BackendQueryResult) {
  if (result.synthesis?.trim()) return result.synthesis.trim();
  if (result.rationale?.trim()) return result.rationale.trim();
  if (result.action === "expand") return "I expanded the graph around the most relevant node.";
  return "I updated the graph focus for this query.";
}

function queryResultNodeIds(result: BackendQueryResult, graph: ConceptGraph): string[] {
  const knownNodeIds = new Set(graph.nodes.map((node) => node.id));
  const candidates = [
    ...(result.new_node_ids ?? []),
    ...(result.supporting_nodes ?? []).map((node) => node.id),
    result.target_node_id ?? undefined,
    graph.rootId,
  ];

  return candidates.filter((nodeId): nodeId is string =>
    Boolean(nodeId && knownNodeIds.has(nodeId)),
  );
}

async function errorText(response: Response) {
  try {
    const data = (await response.json()) as { detail?: unknown };
    if (typeof data.detail === "string") return data.detail;
  } catch {
    // Fall through to status text.
  }

  return `Request failed (${response.status})`;
}

export const useChatStore = create<ChatState>((set, get) => ({
  messages: [
    {
      id: "welcome",
      role: "assistant",
      content:
        "Type a technical topic and I'll build the full concept tree here.",
    },
  ],
  activeGraph: null,
  activeRunId: null,
  graphView: null,
  lifecyclePhase: "idle",
  graphStatus: "Ready",
  hasInitialFullGraphBuilt: false,
  graphVersion: 0,
  selectedNode: null,
  isDrawerOpen: false,

  submitTopic: async (topic: string) => {
    const cleanTopic = topic.trim();
    if (!cleanTopic) return;

    const stateAtSubmit = get();
    const selectedNodeId = stateAtSubmit.selectedNode?.id;
    const explicitNewTopic = getNewMapTopic(cleanTopic);
    const shouldCreateNewGraph = !stateAtSubmit.activeGraph || Boolean(explicitNewTopic);
    const promptTopic = explicitNewTopic ?? cleanTopic;

    const userMessage: ChatMessage = {
      id: makeId(),
      role: "user",
      content: cleanTopic,
    };

    const workingMessage: ChatMessage = {
      id: makeId(),
      role: "assistant",
      isWorking: true,
    };

    set((state) => ({
      messages: [...state.messages, userMessage, workingMessage],
      lifecyclePhase: shouldCreateNewGraph ? "initial_thinking" : "query_thinking",
      graphStatus: shouldCreateNewGraph
        ? "Thinking about topic..."
        : "Understanding query...",
      ...(shouldCreateNewGraph
          ? {
              activeGraph: null,
              activeRunId: null,
              graphView: null,
              hasInitialFullGraphBuilt: false,
            selectedNode: null,
            isDrawerOpen: false,
          }
        : {}),
    }));

    if (shouldCreateNewGraph) {
      let runId: string | null = null;
      let backendSnapshot: BackendGraphSnapshot = emptyBackendSnapshot();

      const publishGraph = (isFinal: boolean) => {
        if (!runId) return;
        const graph = backendSnapshotToConceptGraph(runId, promptTopic, backendSnapshot);
        if (graph.nodes.length === 0) return;

        const graphView = createOverviewGraphView(graph);
        set((state) => ({
          activeGraph: graph,
          activeRunId: runId,
          graphView,
          lifecyclePhase: isFinal ? "initial_complete" : "initial_building",
          graphStatus: isFinal ? "Ready" : state.graphStatus,
          hasInitialFullGraphBuilt: isFinal,
          graphVersion: state.graphVersion + 1,
          selectedNode: isFinal ? null : state.selectedNode,
          isDrawerOpen: isFinal ? false : state.isDrawerOpen,
          messages: updateAssistantMessage(state.messages, workingMessage.id, {
            isWorking: !isFinal,
            content: isFinal
              ? `Full concept tree ready for ${graph.topic}. Ask a follow-up to focus, traverse, or branch from the graph.`
              : undefined,
            graphView: isFinal ? graphView : undefined,
            citedNodeIds: isFinal ? [graph.rootId] : undefined,
          }),
        }));
      };

      try {
        set({
          lifecyclePhase: "initial_building",
          graphStatus: "Starting graph build...",
        });

        const response = await fetch(`${API_BASE}/run`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ concept: promptTopic, familiarity: "know_name" }),
        });

        if (!response.ok) {
          throw new Error(`Build request failed (${response.status})`);
        }

        const body = (await response.json()) as { run_id: string };
        runId = body.run_id;
        set({ activeRunId: runId });
        const eventSource = new EventSource(`${API_BASE}/run/${runId}/stream`);

        eventSource.onmessage = async (message) => {
          const event = JSON.parse(message.data) as BackendStreamEvent;

          if (event.type === "error") {
            eventSource.close();
            set((state) => ({
              lifecyclePhase: "idle",
              graphStatus: "Build failed",
              messages: updateAssistantMessage(state.messages, workingMessage.id, {
                content: event.data.message,
                isWorking: false,
              }),
            }));
            return;
          }

          if (event.type === "complete") {
            eventSource.close();
            try {
              const finalGraphResponse = await fetch(`${API_BASE}/graph/${runId}`);
              if (finalGraphResponse.ok) {
                backendSnapshot = (await finalGraphResponse.json()) as BackendGraphSnapshot;
              }
            } finally {
              publishGraph(true);
            }
            return;
          }

          const status = graphStatusForEvent(event);
          if (status) {
            set({
              lifecyclePhase: "initial_building",
              graphStatus: status,
            });
          }

          backendSnapshot = applyBackendStreamEvent(backendSnapshot, event);
          publishGraph(false);
        };

        eventSource.onerror = () => {
          eventSource.close();
          set((state) => ({
            lifecyclePhase: "idle",
            graphStatus: "Stream disconnected",
            messages: updateAssistantMessage(state.messages, workingMessage.id, {
              content: "The live graph stream disconnected before the build completed.",
              isWorking: false,
            }),
          }));
        };
      } catch (error) {
        set((state) => ({
          lifecyclePhase: "idle",
          graphStatus: "Build failed",
          messages: updateAssistantMessage(state.messages, workingMessage.id, {
            content: error instanceof Error ? error.message : "Unable to start graph build.",
            isWorking: false,
          }),
        }));
      }

      return;
    }

    const latestState = get();
    const graph = latestState.activeGraph;
    const runId = latestState.activeRunId ?? graph?.id ?? null;
    if (!graph) return;

    set({
      lifecyclePhase: "query_focusing",
      graphStatus: "Querying graph...",
    });

    if (!runId) {
      set((state) => ({
        lifecyclePhase: "initial_complete",
        graphStatus: "Query failed",
        messages: updateAssistantMessage(state.messages, workingMessage.id, {
          content: "This graph does not have a backend run id, so I cannot query it.",
          isWorking: false,
        }),
      }));
      return;
    }

    try {
      const response = await fetch(`${API_BASE}/query`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ run_id: runId, question: cleanTopic }),
      });

      if (!response.ok) {
        throw new Error(await errorText(response));
      }

      const queryResult = (await response.json()) as BackendQueryResult;
      let nextGraph = graph;

      const finalGraphResponse = await fetch(`${API_BASE}/graph/${runId}`);
      if (finalGraphResponse.ok) {
        const backendSnapshot = (await finalGraphResponse.json()) as BackendGraphSnapshot;
        nextGraph = backendSnapshotToConceptGraph(runId, graph.topic, backendSnapshot);
      }

      const citedNodeIds = queryResultNodeIds(queryResult, nextGraph);
      const newNodeIds = (queryResult.new_node_ids ?? []).filter((nodeId) =>
        nextGraph.nodes.some((node) => node.id === nodeId),
      );
      const parentNodeId =
        queryResult.target_node_id &&
        nextGraph.nodes.some((node) => node.id === queryResult.target_node_id)
          ? queryResult.target_node_id
          : citedNodeIds[0] ?? nextGraph.rootId;
      const graphView =
        queryResult.action === "expand" && newNodeIds.length > 0
          ? createExpansionGraphView({
              parentNodeId,
              newNodeIds,
              nodes: nextGraph.nodes,
              edges: nextGraph.edges,
              previous: latestState.graphView,
            })
          : buildQueryGraphView({
              matchedNodeIds: citedNodeIds,
              nodes: nextGraph.nodes,
              edges: nextGraph.edges,
              traversalMode: "direct_neighbors",
              previous: latestState.graphView,
              selectedNodeId,
            });

      set((state) => ({
        activeGraph: nextGraph,
        activeRunId: runId,
        graphView,
        lifecyclePhase: "initial_complete",
        graphStatus: "Ready",
        graphVersion: state.graphVersion + (nextGraph === graph ? 0 : 1),
        messages: state.messages.map((message) =>
          message.id === workingMessage.id
            ? {
                id: message.id,
                role: "assistant",
                content: queryResultText(queryResult),
                graphView,
                citedNodeIds,
              }
            : message,
        ),
      }));
    } catch (error) {
      set((state) => ({
        lifecyclePhase: "initial_complete",
        graphStatus: "Query failed",
        messages: updateAssistantMessage(state.messages, workingMessage.id, {
          content: error instanceof Error ? error.message : "Unable to query the graph.",
          isWorking: false,
        }),
      }));
    }
  },

  openNode: (node: ConceptNode) => {
    set((state) => {
      const selectedNode = findNode(state.activeGraph, node.id) ?? node;
      const graphView = state.activeGraph
        ? createNodeDetailGraphView(
            selectedNode.id,
            state.activeGraph.nodes,
            state.activeGraph.edges,
            state.graphView,
          )
        : state.graphView;

      return {
        selectedNode,
        graphView,
        graphStatus: `Ready - selected "${selectedNode.label}"`,
        isDrawerOpen: true,
      };
    });
  },

  closeDrawer: () => {
    set({
      isDrawerOpen: false,
    });
  },

  clearSelectedNode: () => {
    set((state) => ({
      selectedNode: null,
      isDrawerOpen: false,
      graphStatus: "Ready",
      graphView: state.graphView
        ? {
            ...state.graphView,
            mode: state.graphView.mode === "node_detail" ? "focus" : state.graphView.mode,
            selectedNodeId: undefined,
          }
        : null,
    }));
  },

  resetGraphView: () => {
    set((state) => {
      if (!state.activeGraph) return {};

      return {
        graphView: createOverviewGraphView(state.activeGraph),
        graphStatus: "Ready",
        selectedNode: null,
        isDrawerOpen: false,
      };
    });
  },

  goBackGraphView: () => {
    set((state) => {
      if (!state.activeGraph || !state.graphView?.focusHistory.length) return {};

      const nextHistory = state.graphView.focusHistory.slice(0, -1);
      const previousFocusedNodeIds =
        state.graphView.focusHistory[state.graphView.focusHistory.length - 1];

      return {
        graphView: buildGraphViewFromFocusedIds(
          previousFocusedNodeIds,
          state.activeGraph,
          nextHistory,
        ),
        graphStatus: "Ready - restored previous focus",
        selectedNode: null,
        isDrawerOpen: false,
      };
    });
  },

  restoreGraphView: (graphView?: GraphViewState, citedNodeIds: string[] = []) => {
    set((state) => {
      if (!state.activeGraph) return {};

      const restoredView =
        graphView ??
        (citedNodeIds.length > 0
          ? buildQueryGraphView({
              matchedNodeIds: citedNodeIds,
              nodes: state.activeGraph.nodes,
              edges: state.activeGraph.edges,
              previous: state.graphView,
            })
          : state.graphView);

      if (!restoredView) return {};

      return {
        graphView: restoredView,
        graphStatus: "Ready - restored answer focus",
        selectedNode: findNode(state.activeGraph, restoredView.selectedNodeId) ?? null,
        isDrawerOpen: false,
      };
    });
  },

  focusNode: (nodeId: string) => {
    const graph = get().activeGraph;
    const node = findNode(graph, nodeId);
    if (node) {
      get().openNode(node);
    }
  },

  expandNode: async (node: ConceptNode) => {
    const activeGraph = get().activeGraph;
    if (!activeGraph || !get().hasInitialFullGraphBuilt) return;

    const userMessage: ChatMessage = {
      id: makeId(),
      role: "user",
      content: `Go deeper: ${node.label}`,
    };

    const graphView = createNodeDetailGraphView(
      node.id,
      activeGraph.nodes,
      activeGraph.edges,
      get().graphView,
    );

    const assistantMessage: ChatMessage = {
      id: makeId(),
      role: "assistant",
      content: `Focused the current branch under ${node.label}.`,
      graphView,
      citedNodeIds: [node.id],
    };

    set((state) => ({
      messages: [...state.messages, userMessage, assistantMessage],
      graphView,
      lifecyclePhase: "initial_complete",
      graphStatus: "Ready",
      selectedNode: findNode(activeGraph, node.id) ?? node,
      isDrawerOpen: true,
    }));
  },
}));
