from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from app.agents.pipeline import run_agent_pipeline
from app.config import Settings
from app.graph_builder import ANCHORS, build_initial_state, slugify_label
from app.pipeline_graph import map_results_node
from app.postprocessing import postprocess_graph
from app.schemas import QueryAction, SupportLevel
from app.streaming.bus import RunStream, registry


class RunNotFoundError(KeyError):
    """Raised when a run id is unknown."""


@dataclass
class RunRecord:
    run_id: str
    state: dict[str, Any]
    stream: RunStream


class InMemoryRuntime:
    """Small offline runtime used before the live agent graph is wired."""

    def __init__(self, settings: Settings, agent_pipeline: Any | None = None) -> None:
        self._settings = settings
        self._agent_pipeline = agent_pipeline or run_agent_pipeline
        self._runs: dict[str, RunRecord] = {}

    def create_run(
        self,
        concept: str,
        familiarity: str,
        max_depth: int | None = None,
        build: bool = True,
    ) -> RunRecord:
        run_id = str(uuid4())
        depth = self._resolve_max_depth(max_depth)
        state = build_initial_state(concept, familiarity, depth)
        stream = registry.create(run_id)
        stream.set_snapshot(_graph_payload(state))
        record = RunRecord(run_id=run_id, state=state, stream=stream)
        self._runs[run_id] = record
        if build:
            self.build_run(run_id)
        return record

    def build_run(self, run_id: str) -> RunRecord:
        record = self.require_run(run_id)
        state = record.state
        stream = record.stream
        stream.publish([{"type": "stage", "data": {"stage": "building"}}])

        for parent in list(state["bfs_candidates"]):
            mapped = self._run_parent_pipeline(state, parent, "L2")
            state["nodes"].extend(mapped["result_nodes"])
            state["edges"].extend(mapped["result_edges"])
            state["sources"].extend(mapped["result_sources"])
            stream.publish(
                [
                    {
                        "type": "parent_expanded",
                        "data": {
                            "parent_id": parent["id"],
                            "node_count": len(mapped["result_nodes"]),
                            "edge_count": len(mapped["result_edges"]),
                        },
                    }
                ]
            )

        canonical = postprocess_graph(state)
        state.update(canonical)
        state["stage"] = "complete"
        state["bfs_candidates"] = []
        stream.set_snapshot(_graph_payload(state))
        stream.publish([{"type": "stage", "data": {"stage": "complete"}}])
        stream.close()
        return record

    def require_run(self, run_id: str) -> RunRecord:
        record = self._runs.get(run_id)
        if record is None:
            raise RunNotFoundError(run_id)
        return record

    def get_status(self, run_id: str) -> dict[str, Any]:
        record = self.require_run(run_id)
        return {
            "run_id": run_id,
            "stage": record.state.get("stage", "unknown"),
            "node_count": len(record.state.get("nodes", [])),
            "edge_count": len(record.state.get("edges", [])),
        }

    def get_graph(self, run_id: str) -> dict[str, list[dict[str, Any]]]:
        return _graph_payload(self.require_run(run_id).state)

    def get_thread(self, run_id: str) -> dict[str, list[dict[str, Any]]]:
        record = self.require_run(run_id)
        return {"history": list(record.state.get("query_history", []))}

    def answer_query(self, run_id: str, question: str) -> dict[str, Any]:
        record = self.require_run(run_id)
        query = question.strip()
        if not query:
            result = {
                "action": QueryAction.clarify.value,
                "target_node_id": None,
                "rationale": "Ask a specific question about the generated concept graph.",
                "synthesis": "Ask a specific question about the generated concept graph.",
                "supporting_nodes": [],
            }
            self._finish_query_turn(record, query, [], result)
            return result

        retrieval_text = _retrieval_text(
            record.state,
            query,
            self._settings.query_history_turns,
        )
        matches = _retrieve_nodes(record.state, retrieval_text, self._settings.query_top_k)
        if not matches:
            result = {
                "action": QueryAction.clarify.value,
                "target_node_id": None,
                "rationale": "The current graph does not contain enough related context.",
                "synthesis": "The current graph does not contain enough related context.",
                "supporting_nodes": [],
            }
            self._finish_query_turn(record, query, [], result)
            return result

        if _wants_expansion(query):
            result = self._expand_from_query(record, query, matches[0])
        else:
            result = _answer_from_context(query, matches)
        self._finish_query_turn(record, query, matches, result)
        return result

    def _expand_from_query(
        self,
        record: RunRecord,
        query: str,
        parent: dict[str, Any],
    ) -> dict[str, Any]:
        new_node = _followup_node(record.state["concept"], parent, query)
        expansion = {
            "child_nodes": [new_node],
            "edges": [
                {
                    "source": new_node["id"],
                    "target": parent["id"],
                    "type": parent.get("edge_type") or "explains",
                    "reason": f"Adds deeper detail under {parent['label']}.",
                    "support_level": SupportLevel.weak.value,
                }
            ],
            "continue_signal": "LEAF",
            "branch_priority": "low",
            "rationale": "User requested more detail.",
        }
        layer = _next_layer(parent.get("layer", "L2"))
        mapped = map_results_node(
            {
                "concept": record.state["concept"],
                "parent_id": parent["id"],
                "parent_label": parent["label"],
                "parent_summary": parent.get("summary", ""),
                "parent_edge_type": parent.get("edge_type", "explains"),
                "layer": layer,
                "findings": [],
                "expansion": expansion,
                "result_nodes": [],
                "result_edges": [],
                "result_sources": [],
            }
        )
        record.state["nodes"].extend(mapped["result_nodes"])
        record.state["edges"].extend(mapped["result_edges"])
        record.state["sources"].extend(mapped["result_sources"])
        canonical = postprocess_graph(record.state)
        record.state.update(canonical)
        record.stream.set_snapshot(_graph_payload(record.state))
        record.stream.publish(
            [
                {
                    "type": "query_expanded",
                    "data": {
                        "parent_id": parent["id"],
                        "new_node_ids": [node["id"] for node in mapped["result_nodes"]],
                    },
                }
            ]
        )
        return {
            "action": QueryAction.expand.value,
            "target_node_id": parent["id"],
            "rationale": "The question asked for more depth, so the graph added a follow-up node.",
            "synthesis": f"Added a deeper node under {parent['label']}.",
            "supporting_nodes": [_supporting_node(parent)],
            "new_node_ids": [node["id"] for node in mapped["result_nodes"]],
        }

    def _resolve_max_depth(self, requested: int | None) -> int:
        if requested is None:
            return self._settings.max_depth
        return max(1, min(requested, self._settings.max_depth))

    def _run_parent_pipeline(
        self,
        state: dict[str, Any],
        parent: dict[str, Any],
        layer: str,
    ) -> dict[str, list[dict[str, Any]]]:
        pipeline_input = _pipeline_input(state, parent, layer)
        if self._settings.agent_mode == "openai":
            return asyncio.run(
                self._agent_pipeline(
                    pipeline_input,
                    runtime_settings=self._settings,
                )
            )

        expansion = _deterministic_expansion(state["concept"], parent)
        return map_results_node({**pipeline_input, "expansion": expansion})

    def _finish_query_turn(
        self,
        record: RunRecord,
        query: str,
        context: list[dict[str, Any]],
        result: dict[str, Any],
    ) -> None:
        record.state["query"] = query
        record.state["query_context"] = context
        record.state["query_result"] = result
        record.state.setdefault("query_history", []).append(
            _history_turn(query, result, context)
        )


def _deterministic_expansion(
    concept: str,
    parent: dict[str, Any],
) -> dict[str, Any]:
    templates = _templates_for_parent(parent["id"], concept)
    child_nodes = []
    edges = []
    for label, summary in templates:
        node_id = f"{parent['id']}_{slugify_label(label)}"
        child_nodes.append(
            {
                "id": node_id,
                "label": label,
                "summary": summary,
                "sources": [],
                "support_level": SupportLevel.weak.value,
                "layer": "L2",
            }
        )
        edges.append(
            {
                "source": node_id,
                "target": parent["id"],
                "type": parent.get("edge_type", "explains"),
                "reason": f"{label} belongs under {parent['label']}.",
                "support_level": SupportLevel.weak.value,
            }
        )

    return {
        "child_nodes": child_nodes,
        "edges": edges,
        "continue_signal": "LEAF",
        "branch_priority": "medium",
        "rationale": "Deterministic offline seed expansion.",
    }


def _pipeline_input(
    state: dict[str, Any],
    parent: dict[str, Any],
    layer: str,
) -> dict[str, Any]:
    return {
        "concept": state["concept"],
        "parent_id": parent["id"],
        "parent_label": parent["label"],
        "parent_summary": parent.get("summary", ""),
        "parent_edge_type": parent.get("edge_type", "explains"),
        "layer": layer,
        "findings": [],
        "expansion": None,
        "result_nodes": [],
        "result_edges": [],
        "result_sources": [],
    }


def _templates_for_parent(parent_id: str, concept: str) -> list[tuple[str, str]]:
    by_parent = {
        "prerequisites": [
            (
                "Core terminology",
                f"Defines the vocabulary needed to discuss {concept} precisely.",
            ),
            (
                "Mathematical background",
                f"Captures the equations or abstractions that {concept} builds on.",
            ),
        ],
        "mechanism": [
            (
                "Key mechanism",
                f"Identifies the main internal operation that makes {concept} useful.",
            ),
            (
                "Optimization strategy",
                f"Explains the practical design choices that make {concept} efficient.",
            ),
        ],
        "failure_modes": [
            (
                "Boundary conditions",
                f"Shows where assumptions behind {concept} may stop holding.",
            ),
            (
                "Implementation risks",
                f"Highlights mistakes that can make {concept} unreliable in practice.",
            ),
        ],
        "history": [
            (
                "Motivating bottleneck",
                f"Names the concrete problem that made {concept} worth developing.",
            ),
            (
                "Prior approaches",
                f"Places {concept} against methods that came before it.",
            ),
        ],
        "applications": [
            (
                "Primary use cases",
                f"Describes situations where {concept} is commonly useful.",
            ),
            (
                "Related alternatives",
                f"Identifies nearby techniques that users should compare with {concept}.",
            ),
        ],
    }
    return by_parent.get(parent_id, [(f"{concept} detail", f"A useful detail about {concept}.")])


def _retrieve_nodes(
    state: dict[str, Any],
    query: str,
    limit: int,
) -> list[dict[str, Any]]:
    query_tokens = _tokens(query)
    scored = []
    for node in state.get("nodes", []):
        text = f"{node.get('label', '')} {node.get('summary', '')}"
        overlap = len(query_tokens & _tokens(text))
        if overlap:
            scored.append((overlap, node))
    scored.sort(key=lambda item: (item[0], item[1].get("layer", "")), reverse=True)
    return [node for _, node in scored[:limit]]


def _retrieval_text(
    state: dict[str, Any],
    query: str,
    history_turns: int,
) -> str:
    recent = state.get("query_history", [])[-history_turns:]
    history_text = " ".join(
        f"{turn.get('question', '')} {turn.get('answer', '')}"
        for turn in recent
    )
    return f"{history_text} {query}".strip()


def _answer_from_context(
    query: str,
    nodes: list[dict[str, Any]],
) -> dict[str, Any]:
    leading = nodes[:3]
    labels = ", ".join(node["label"] for node in leading)
    synthesis = (
        f"For '{query}', the graph points to {labels}. "
        f"{leading[0].get('summary', '')}"
    )
    return {
        "action": QueryAction.answered.value,
        "target_node_id": leading[0]["id"],
        "rationale": "Matched the question against graph node labels and summaries.",
        "synthesis": synthesis,
        "supporting_nodes": [_supporting_node(node) for node in leading],
    }


def _supporting_node(node: dict[str, Any]) -> dict[str, str]:
    return {
        "id": node["id"],
        "label": node["label"],
        "summary": node.get("summary", ""),
    }


def _history_turn(
    query: str,
    result: dict[str, Any],
    context: list[dict[str, Any]],
) -> dict[str, Any]:
    supporting_ids = [
        node["id"]
        for node in result.get("supporting_nodes", [])
        if node.get("id")
    ]
    if not supporting_ids:
        supporting_ids = [node["id"] for node in context[:3]]

    return {
        "question": query,
        "answer": result.get("synthesis", ""),
        "action": result.get("action", QueryAction.clarify.value),
        "node_ids": list(result.get("new_node_ids") or supporting_ids),
    }


def _followup_node(
    concept: str,
    parent: dict[str, Any],
    query: str,
) -> dict[str, Any]:
    label = f"Follow-up: {parent['label']}"
    return {
        "id": f"{parent['id']}_followup_{slugify_label(query)[:32]}",
        "label": label,
        "summary": f"A deeper placeholder for {concept} focused on: {query}",
        "sources": [],
        "support_level": SupportLevel.weak.value,
        "layer": "L3",
    }


def _wants_expansion(query: str) -> bool:
    return bool(
        re.search(
            r"\b(expand|deeper|more|more detail|tell me more|drill down)\b",
            query.lower(),
        )
    )


def _next_layer(layer: str) -> str:
    match = re.fullmatch(r"L(\d+)", layer)
    if not match:
        return "L3"
    return f"L{int(match.group(1)) + 1}"


def _tokens(text: str) -> set[str]:
    stopwords = {
        "a",
        "an",
        "and",
        "are",
        "for",
        "how",
        "is",
        "it",
        "of",
        "the",
        "to",
        "what",
        "where",
        "why",
    }
    return {
        token
        for token in re.findall(r"[a-z0-9]+", text.lower())
        if token not in stopwords
    }


def _graph_payload(state: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return {
        "nodes": list(state.get("nodes", [])),
        "edges": list(state.get("edges", [])),
        "sources": list(state.get("sources", [])),
    }
