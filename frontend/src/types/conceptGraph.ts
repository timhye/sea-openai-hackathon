import { ExecutionArtifact } from "@/types/taskRun";

export type SupportLevel = "STRONG" | "MEDIUM" | "WEAK";

export type ConceptNodeKind = "root" | "child";

export type ConceptRelationType =
  | "part_of"
  | "explains"
  | "requires"
  | "motivates"
  | "limits"
  | "applies_to"
  | "compares_with"
  | "enables";

export interface ConceptSource {
  title: string;
  type: "paper" | "blog" | "docs" | "placeholder";
  url?: string;
}

export interface ConceptNode {
  id: string;
  label: string;
  kind: ConceptNodeKind;
  category: string;
  summary: string;
  relationToParent?: string;
  support: SupportLevel;
  sources?: ConceptSource[];
}

export interface ConceptEdge {
  id: string;
  source: string;
  target: string;
  relation: ConceptRelationType;
  label?: string;
  sourceIds?: number[];
}

export interface ConceptGraph {
  id: string;
  title: string;
  topic: string;
  description: string;
  layoutMode: "concept-map" | "deep-dive-tree" | "learning-path";
  rootId: string;
  nodes: ConceptNode[];
  edges: ConceptEdge[];
}

export type GraphViewMode = "overview" | "focus" | "node_detail";

export type GraphLifecyclePhase =
  | "idle"
  | "initial_thinking"
  | "initial_building"
  | "initial_complete"
  | "query_thinking"
  | "query_focusing"
  | "query_branching";

export type GraphQueryIntent =
  | "general"
  | "in_depth"
  | "compare"
  | "citation"
  | "unknown";

export type GraphTraversalMode =
  | "direct_neighbors"
  | "descendants"
  | "ancestors"
  | "subtree";

export type NodeVisualRole =
  | "answer_node"
  | "focused"
  | "context"
  | "dimmed"
  | "selected"
  | "new";

export type NodeExpansionState =
  | "collapsed"
  | "expanded"
  | "loading"
  | "partially_expanded"
  | "fully_expanded";

export interface GraphState {
  nodes: ConceptNode[];
  edges: ConceptEdge[];
  sources: ConceptSource[];
  lifecyclePhase: GraphLifecyclePhase;
  hasInitialFullGraphBuilt: boolean;
  graphVersion: number;
}

export interface GraphQueryRoute {
  intent: GraphQueryIntent;
  matchedNodeIds: string[];
  traversalMode: GraphTraversalMode;
  shouldBranch: boolean;
}

export interface GraphViewState {
  mode: GraphViewMode;
  selectedNodeId?: string;
  focusedNodeIds: string[];
  highlightedNodeIds: string[];
  dimmedNodeIds: string[];
  collapsedNodeIds: string[];
  focusHistory: string[][];
  newNodeIds?: string[];
}

export type ChatMessage =
  | {
      id: string;
      role: "user";
      content: string;
    }
  | {
      id: string;
      role: "assistant";
      content?: string;
      graph?: ConceptGraph;
      graphView?: GraphViewState;
      citedNodeIds?: string[];
      citationIds?: string[];
      artifacts?: ExecutionArtifact[];
      isWorking?: boolean;
    };
