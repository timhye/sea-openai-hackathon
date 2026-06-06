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
  verboseDetail?: string;
  relationToParent?: string;
  support: SupportLevel;
  sources?: ConceptSource[];
  sourceIds?: number[];
  bm25Score?: number;
  semanticScore?: number;
  fusionRank?: number;
  relevanceReason?: string;
}

export interface ConceptEdge {
  id: string;
  source: string;
  target: string;
  relation: ConceptRelationType;
  label?: string;
  reason?: string;
  sourceIds?: number[];
}

export type ConceptEvidenceAnswerMode = "initial" | "follow_up";

export interface ConceptEvidenceNode {
  id: string;
  label: string;
  summary?: string;
  verboseDetail?: string;
  layer?: string;
  sourceIds?: number[];
  bm25Score?: number;
  semanticScore?: number;
  fusionRank?: number;
  relevanceReason?: string;
}

export interface ConceptEvidenceEdge {
  id: string;
  source: string;
  target: string;
  type: string;
  label?: string;
  reason?: string;
  sourceIds?: number[];
}

export interface ConceptEvidenceCitation {
  id?: string;
  kind?: "node" | "edge" | "source" | string;
  nodeId?: string;
  edgeId?: string | null;
  sourceId?: number;
  label?: string;
  title?: string;
  url?: string;
  snippet?: string;
}

export interface ConceptEvidenceFlowStep {
  id?: string;
  label?: string;
  description?: string;
  step?: string;
  usedNodeIds?: string[];
  usedEdgeIds?: string[];
}

export interface ConceptEvidenceContext {
  query: string;
  answerMode: ConceptEvidenceAnswerMode;
  retrievedNodes: ConceptEvidenceNode[];
  retrievedEdges: ConceptEvidenceEdge[];
  citations: ConceptEvidenceCitation[];
  flow: ConceptEvidenceFlowStep[];
  usedNodeIds: string[];
  usedEdgeIds: string[];
}

export interface ConceptQuerySupportingNode {
  id: string;
  label: string;
  summary?: string;
}

export interface ConceptInitialAnswer {
  question: string;
  synthesis: string;
  supportingNodes?: ConceptQuerySupportingNode[];
  evidenceContext?: ConceptEvidenceContext;
}

export interface ConceptQueryResult {
  action?: "answered" | "expand" | "clarify" | string;
  targetNodeId?: string | null;
  rationale?: string;
  synthesis?: string | null;
  supportingNodes?: ConceptQuerySupportingNode[];
  newNodeIds?: string[];
  evidenceContext?: ConceptEvidenceContext;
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
  initialAnswer?: ConceptInitialAnswer | null;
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
      evidenceContext?: ConceptEvidenceContext;
      artifacts?: ExecutionArtifact[];
      isWorking?: boolean;
    };
