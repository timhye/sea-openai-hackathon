from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator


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
    requires = "requires"
    motivates = "motivates"
    explains = "explains"
    limits = "limits"
    applies_to = "applies_to"
    compares_with = "compares_with"
    part_of = "part_of"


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
    high = "high"
    medium = "medium"
    low = "low"


class QueryAction(str, Enum):
    answered = "answered"
    expand = "expand"
    clarify = "clarify"


class Source(BaseModel):
    local_id: int = Field(ge=1)
    title: str
    url: str
    publisher: str


class ResearchFinding(BaseModel):
    label: str
    summary: str
    sources: list[Source] = Field(default_factory=list)


class ResearchOutput(BaseModel):
    findings: list[ResearchFinding] = Field(default_factory=list)


class ExpansionNode(BaseModel):
    id: str
    label: str
    summary: str
    sources: list[Source] = Field(default_factory=list)
    support_level: SupportLevel = SupportLevel.moderate
    layer: str


class ExpansionEdge(BaseModel):
    source: str
    target: str
    type: EdgeType
    reason: str
    support_level: SupportLevel = SupportLevel.moderate


class ExpansionOutput(BaseModel):
    child_nodes: list[ExpansionNode] = Field(default_factory=list)
    edges: list[ExpansionEdge] = Field(default_factory=list)
    continue_signal: ContinueSignal
    branch_priority: BranchPriority
    rationale: str

    @field_validator("child_nodes")
    @classmethod
    def unique_child_ids(cls, nodes: list[ExpansionNode]) -> list[ExpansionNode]:
        ids = [node.id for node in nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("child node ids must be unique")
        return nodes


class LinkerMerge(BaseModel):
    node_a_id: str
    node_b_id: str
    canonical_label: str


class LinkerAdditionalParent(BaseModel):
    child_id: str
    parent_id: str
    edge_type: EdgeType


class LinkerOutput(BaseModel):
    merges: list[LinkerMerge] = Field(default_factory=list)
    additional_parents: list[LinkerAdditionalParent] = Field(default_factory=list)


class GraphNode(BaseModel):
    id: str
    label: str
    layer: str
    summary: str
    source_ids: list[int] = Field(default_factory=list)
    support_level: SupportLevel = SupportLevel.moderate
    parent_id: str | None = None
    edge_type: EdgeType | None = None
    continue_signal: ContinueSignal | None = None
    branch_priority: BranchPriority | None = None


class GraphEdge(BaseModel):
    source: str
    target: str
    type: EdgeType
    label: str = ""
    reason: str
    support_level: SupportLevel = SupportLevel.moderate
    source_ids: list[int] = Field(default_factory=list)


class GraphSnapshot(BaseModel):
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)


class GraphJson(GraphSnapshot):
    run_id: str
    concept: str
    familiarity: Familiarity


class QueryAgentOutput(BaseModel):
    action: QueryAction
    target_node_id: str | None = None
    rationale: str
