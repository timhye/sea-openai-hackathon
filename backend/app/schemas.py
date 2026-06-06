from __future__ import annotations
from enum import Enum
from typing import Literal, Optional
from pydantic import BaseModel, Field


class Familiarity(str, Enum):
    never_heard = "never_heard"
    know_name = "know_name"
    use_it = "use_it"
    fairly_deep = "fairly_deep"


class SupportLevel(str, Enum):
    strong = "strong"
    moderate = "moderate"
    weak = "weak"


class EdgeType(str, Enum):
    part_of = "part_of"
    requires = "requires"
    motivates = "motivates"
    explains = "explains"
    limits = "limits"
    applies_to = "applies_to"
    compares_with = "compares_with"


class NodeLayer(str, Enum):
    L0 = "L0"
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"


class ContinueSignal(str, Enum):
    EXPAND_DEEPER = "EXPAND_DEEPER"
    LEAF = "LEAF"
    INSUFFICIENT_SOURCES = "INSUFFICIENT_SOURCES"


class BranchPriority(str, Enum):
    high = "high"  # rich subtopic, strong sources, clear child concepts exist
    medium = "medium"  # some expansion potential, moderate depth available
    low = "low"  # approaching atomic, limited expansion value


class QueryAction(str, Enum):
    answered = "answered"
    expand = "expand"
    clarify = "clarify"


class Source(BaseModel):
    local_id: int
    title: str
    url: str
    publisher: str


class ResearchFinding(BaseModel):
    label: str
    summary: str
    sources: list[Source]


class ResearchOutput(BaseModel):
    findings: list[ResearchFinding]


class ExpansionNode(BaseModel):
    id: str
    label: str
    summary: str
    verbose_detail: Optional[str] = None
    sources: list[Source]
    support_level: SupportLevel
    layer: str


class ExpansionEdge(BaseModel):
    source: str
    target: str
    type: EdgeType
    reason: str
    support_level: SupportLevel
    source_ids: list[int] = Field(default_factory=list)


class ExpansionOutput(BaseModel):
    child_nodes: list[ExpansionNode]
    edges: list[ExpansionEdge]
    continue_signal: ContinueSignal
    branch_priority: BranchPriority
    rationale: str


class LinkerMerge(BaseModel):
    node_a_id: str
    node_b_id: str
    canonical_label: str


class LinkerAdditionalParent(BaseModel):
    child_id: str
    parent_id: str
    edge_type: EdgeType


class LinkerOutput(BaseModel):
    merges: list[LinkerMerge]
    additional_parents: list[LinkerAdditionalParent]


class GraphNode(BaseModel):
    id: str
    label: str
    layer: str
    summary: str
    verbose_detail: Optional[str] = None
    source_ids: list[int]
    support_level: SupportLevel
    parent_id: Optional[str] = None


class GraphEdge(BaseModel):
    source: str
    target: str
    type: EdgeType
    label: str
    reason: str
    support_level: SupportLevel
    source_ids: list[int] = Field(default_factory=list)


class GraphSnapshot(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    sources: list[Source]


class GraphJson(BaseModel):
    run_id: str
    concept: str
    familiarity: Familiarity
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    sources: list[Source]


class QueryAgentOutput(BaseModel):
    action: QueryAction
    target_node_id: Optional[str] = None
    rationale: str


class EvidenceRetrievedNode(BaseModel):
    id: str
    label: str
    summary: str
    verbose_detail: Optional[str] = None
    layer: str
    source_ids: list[int] = Field(default_factory=list)
    bm25_score: float = 0.0
    semantic_score: float = 0.0
    fusion_rank: Optional[int] = None
    relevance_reason: str


class EvidenceRetrievedEdge(BaseModel):
    id: str
    source: str
    target: str
    type: str
    label: Optional[str] = None
    reason: Optional[str] = None
    source_ids: list[int] = Field(default_factory=list)


class EvidenceCitation(BaseModel):
    id: str
    kind: Literal["node", "edge", "source"]
    node_id: Optional[str] = None
    edge_id: Optional[str] = None
    source_id: Optional[int] = None
    label: str
    snippet: str


class EvidenceFlowStep(BaseModel):
    step: str
    used_node_ids: list[str] = Field(default_factory=list)
    used_edge_ids: list[str] = Field(default_factory=list)


class EvidenceContext(BaseModel):
    query: str
    answer_mode: Literal["initial", "follow_up"]
    retrieved_nodes: list[EvidenceRetrievedNode] = Field(default_factory=list)
    retrieved_edges: list[EvidenceRetrievedEdge] = Field(default_factory=list)
    citations: list[EvidenceCitation] = Field(default_factory=list)
    flow: list[EvidenceFlowStep] = Field(default_factory=list)
    used_node_ids: list[str] = Field(default_factory=list)
    used_edge_ids: list[str] = Field(default_factory=list)


class SemanticLinkDecision(BaseModel):
    source: str
    target: str
    type: EdgeType | Literal["none"]
    reason: str
    support_level: SupportLevel
    source_ids: list[int] = Field(default_factory=list)


class SemanticLinkOutput(BaseModel):
    links: list[SemanticLinkDecision]
