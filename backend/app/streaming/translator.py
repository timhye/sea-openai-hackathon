"""Translate LangGraph ``stream_mode="updates"`` chunks into envelope events.

Each call to :meth:`translate` takes one ``{node_name: update}`` entry and returns
a list of envelope-shaped event dicts (``seq`` left ``None`` — the EventBus stamps
it on publish). The translator keeps a running *known-graph* (node ids, edge keys,
sources) so it can:

- emit ``node_added`` / ``edge_added`` for additive steps (initialize, the parallel
  pipeline_subgraph fan-out, query expand), de-duplicating ids that arrive twice
  (parallel Sends can return the same child); and
- diff ``Replace``-wrapped full lists from cleanup steps (reconcile, postprocess)
  against what it already knows, emitting ``node_updated`` / ``node_removed`` /
  ``edge_removed`` — the removals an append-only view cannot express.

The same known-graph backs :meth:`snapshot`, so a late SSE subscriber is synced
atomically from the *same* source the deltas came from.
"""
from app.state import Replace


# Coarsened to MAIN-graph node granularity. Sub-agent stages (research/expansion/
# linker) are NOT reachable here: run_pipeline_node calls pipeline_graph.ainvoke()
# imperatively, so the subgraph's steps never surface in the parent astream.
_STAGE_BY_NODE = {
    "initialize": "initializing",
    "pipeline_subgraph": "expanding",
    "reconcile": "reconciling",
    "advance_layer": "advancing",
    "postprocess": "postprocessing",
    "precompute_embeddings": "embedding",
    "synthesize_initial_answer": "answering",
    # query phase
    "classify_query": "retrieving",
    "expand_query": "expanding",
    "reembed": "embedding",
    "answer_query": "answering",
}

_ADDITIVE_NODES = {"initialize", "pipeline_subgraph", "expand_query"}
_REPLACE_NODES = {"reconcile", "postprocess"}
_REMOVAL_REASON = {"reconcile": "merged", "postprocess": "deduped"}

# Fields compared to decide whether a node changed across a Replace pass.
_NODE_FIELDS = ("label", "summary", "support_level", "parent_id", "layer")


def _edge_key(edge: dict):
    return (edge.get("source"), edge.get("target"), edge.get("type"))


def _unwrap(value):
    """A Replace marker carries the full canonical list in ``.items``; a plain list
    passes through. ``None``/missing becomes ``[]``."""
    if isinstance(value, Replace):
        return value.items
    return value or []


class GraphEventTranslator:
    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.edges: dict[tuple, dict] = {}
        self.sources: dict[int, dict] = {}
        self._active_layer: str | None = None
        self._last_stage_key: tuple[str, str | None, str | None] | None = None

    # --- public ----------------------------------------------------------- #

    def translate(self, node_name: str, update: dict, *, phase: str = "build") -> list[dict]:
        events: list[dict] = []

        stage = _STAGE_BY_NODE.get(node_name)
        if stage:
            layer, parent_id = self._stage_context(node_name, update)
            stage_key = (stage, layer, parent_id)
            if stage_key != self._last_stage_key:
                self._last_stage_key = stage_key
                data = {"stage": stage}
                if layer is not None:
                    data["layer"] = layer
                if parent_id is not None:
                    data["parent_id"] = parent_id
                events.append(self._ev("stage", phase, data, layer=layer))

        if node_name in _ADDITIVE_NODES:
            events += self._additive(update, phase)
        elif node_name in _REPLACE_NODES:
            events += self._replace(update, phase, _REMOVAL_REASON[node_name])

        return events

    def snapshot(self) -> dict:
        return {
            "nodes": list(self.nodes.values()),
            "edges": list(self.edges.values()),
            "sources": list(self.sources.values()),
        }

    # --- internals -------------------------------------------------------- #

    def _ev(self, type_: str, phase: str, data: dict, layer=None) -> dict:
        return {"type": type_, "phase": phase, "layer": layer, "seq": None, "data": data}

    def _stage_context(self, node_name: str, update: dict) -> tuple[str | None, str | None]:
        nodes = update.get("nodes") or []
        if isinstance(nodes, Replace):
            nodes = nodes.items

        layer = None
        parent_id = None
        if nodes:
            layers = {n.get("layer") for n in nodes if n.get("layer")}
            if len(layers) == 1:
                layer = next(iter(layers))
            parent_ids = {n.get("parent_id") for n in nodes if n.get("parent_id")}
            if len(parent_ids) == 1:
                parent_id = next(iter(parent_ids))

        if node_name in {"pipeline_subgraph", "expand_query"} and layer is not None:
            self._active_layer = layer
        elif node_name in {"reconcile", "advance_layer"} and layer is None:
            layer = self._active_layer

        return layer, parent_id

    def _additive(self, update: dict, phase: str) -> list[dict]:
        events: list[dict] = []
        for node in update.get("nodes") or []:
            nid = node["id"]
            if nid not in self.nodes:
                self.nodes[nid] = node
                events.append(self._ev("node_added", phase, node, layer=node.get("layer")))
        for edge in update.get("edges") or []:
            key = _edge_key(edge)
            if key not in self.edges:
                self.edges[key] = edge
                events.append(self._ev("edge_added", phase, edge))
        for src in update.get("sources") or []:
            self.sources[src.get("local_id")] = src
        return events

    def _replace(self, update: dict, phase: str, reason: str) -> list[dict]:
        events: list[dict] = []

        if "nodes" in update:
            new_by_id = {n["id"]: n for n in _unwrap(update["nodes"])}
            for nid, node in new_by_id.items():
                if nid not in self.nodes:
                    events.append(self._ev("node_added", phase, node, layer=node.get("layer")))
                else:
                    changed = self._changed_fields(self.nodes[nid], node)
                    if changed:
                        events.append(self._ev("node_updated", phase, {"id": nid, **changed}, layer=node.get("layer")))
            for nid in list(self.nodes):
                if nid not in new_by_id:
                    events.append(self._ev("node_removed", phase, {"id": nid, "reason": reason}))
            self.nodes = new_by_id

        if "edges" in update:
            new_edges = {_edge_key(e): e for e in _unwrap(update["edges"])}
            for key, edge in new_edges.items():
                if key not in self.edges:
                    events.append(self._ev("edge_added", phase, edge))
            for key, old in self.edges.items():
                if key not in new_edges:
                    events.append(self._ev(
                        "edge_removed",
                        phase,
                        {
                            "source": old.get("source"),
                            "target": old.get("target"),
                            "type": old.get("type"),
                        },
                    ))
            self.edges = new_edges

        if "sources" in update:
            self.sources = {s.get("local_id"): s for s in _unwrap(update["sources"])}

        return events

    def _changed_fields(self, old: dict, new: dict) -> dict:
        return {f: new.get(f) for f in _NODE_FIELDS if old.get(f) != new.get(f)}
