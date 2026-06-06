export type BackendSupportLevel = "strong" | "moderate" | "weak";

export type BackendEdgeType =
  | "part_of"
  | "requires"
  | "motivates"
  | "explains"
  | "limits"
  | "applies_to"
  | "compares_with";

export interface BackendSource {
  local_id: number;
  title: string;
  url: string;
  publisher: string;
}

export interface BackendNode {
  id: string;
  label: string;
  layer: string;
  summary: string;
  support_level?: BackendSupportLevel;
  parent_id?: string | null;
  sources?: BackendSource[];
  source_ids?: number[];
}

export interface BackendEdge {
  source: string;
  target: string;
  type: BackendEdgeType;
  label?: string;
  reason?: string;
  support_level?: BackendSupportLevel;
  source_ids?: number[];
}

export interface BackendGraphSnapshot {
  nodes: BackendNode[];
  edges: BackendEdge[];
  sources: BackendSource[];
  initial_answer?: BackendInitialAnswer | null;
}

export interface BackendQuerySupportingNode {
  id: string;
  label: string;
  summary?: string;
}

export interface BackendInitialAnswer {
  question: string;
  synthesis: string;
  supporting_nodes?: BackendQuerySupportingNode[];
}

export interface BackendQueryResult {
  action?: "answered" | "expand" | "clarify" | string;
  target_node_id?: string | null;
  rationale?: string;
  synthesis?: string | null;
  supporting_nodes?: BackendQuerySupportingNode[];
  new_node_ids?: string[];
}

export type BackendStreamEvent =
  | {
      type: "snapshot";
      phase: "build" | "query_expand";
      layer: string | null;
      seq: number;
      data: BackendGraphSnapshot;
    }
  | {
      type: "node_added";
      phase: "build" | "query_expand";
      layer: string | null;
      seq: number;
      data: BackendNode;
    }
  | {
      type: "node_updated";
      phase: "build" | "query_expand";
      layer: string | null;
      seq: number;
      data: Partial<BackendNode> & { id: string };
    }
  | {
      type: "node_removed";
      phase: "build" | "query_expand";
      layer: string | null;
      seq: number;
      data: { id: string; reason?: string; merged_into?: string };
    }
  | {
      type: "edge_added";
      phase: "build" | "query_expand";
      layer: string | null;
      seq: number;
      data: BackendEdge;
    }
  | {
      type: "edge_removed";
      phase: "build" | "query_expand";
      layer: string | null;
      seq: number;
      data: { source: string; target: string; type: BackendEdgeType };
    }
  | {
      type: "stage";
      phase: "build" | "query_expand";
      layer: string | null;
      seq: number;
      data: { stage: string; layer?: string; parent_id?: string };
    }
  | {
      type: "complete";
      phase: "build" | "query_expand";
      layer: string | null;
      seq: number;
      data: { stage: "complete" };
    }
  | {
      type: "error";
      phase: "build" | "query_expand";
      layer: string | null;
      seq: number;
      data: { message: string };
    };
