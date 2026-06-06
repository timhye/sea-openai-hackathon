"""Unit tests for GraphEventTranslator — converts LangGraph `updates` chunks into
envelope events while maintaining a running known-graph for snapshots."""
from app.streaming.translator import GraphEventTranslator
from app.state import Replace


def _node(nid, **kw):
    base = {
        "id": nid, "label": nid.title(), "layer": "L2", "summary": f"s-{nid}",
        "support_level": "strong", "parent_id": None,
    }
    base.update(kw)
    return base


def _edge(source, target, type="explains"):
    return {"source": source, "target": target, "type": type}


# --- additive steps (initialize, pipeline_subgraph, expand_query) ------------ #

def test_additive_emits_node_added_for_new_nodes():
    t = GraphEventTranslator()
    events = t.translate("initialize", {"nodes": [_node("a"), _node("b")], "edges": []})
    added = [e["data"]["id"] for e in events if e["type"] == "node_added"]
    assert added == ["a", "b"]


def test_additive_dedupes_repeated_node_id():
    t = GraphEventTranslator()
    t.translate("pipeline_subgraph", {"nodes": [_node("tiling")]})
    events = t.translate("pipeline_subgraph", {"nodes": [_node("tiling")]})
    assert [e for e in events if e["type"] == "node_added"] == []


def test_additive_emits_edge_added():
    t = GraphEventTranslator()
    events = t.translate("initialize", {"nodes": [], "edges": [_edge("a", "b")]})
    edge_events = [e for e in events if e["type"] == "edge_added"]
    assert len(edge_events) == 1
    assert edge_events[0]["data"]["source"] == "a"


def test_node_added_carries_phase_and_layer():
    t = GraphEventTranslator()
    events = t.translate("pipeline_subgraph", {"nodes": [_node("x", layer="L3")]}, phase="query_expand")
    na = next(e for e in events if e["type"] == "node_added")
    assert na["phase"] == "query_expand"
    assert na["layer"] == "L3"


# --- replace steps (reconcile, postprocess) ---------------------------------- #

def test_replace_unwraps_marker_and_emits_node_removed():
    t = GraphEventTranslator()
    t.translate("initialize", {"nodes": [_node("a"), _node("b")], "edges": []})
    events = t.translate("postprocess", {"nodes": Replace([_node("a")]), "edges": Replace([])})
    removed = [e for e in events if e["type"] == "node_removed"]
    assert len(removed) == 1
    assert removed[0]["data"]["id"] == "b"
    assert removed[0]["data"]["reason"] == "deduped"


def test_replace_emits_node_updated_on_changed_field():
    t = GraphEventTranslator()
    t.translate("initialize", {"nodes": [_node("a", summary="old")], "edges": []})
    events = t.translate("reconcile", {"nodes": Replace([_node("a", summary="new")]), "edges": Replace([])})
    upd = [e for e in events if e["type"] == "node_updated"]
    assert len(upd) == 1
    assert upd[0]["data"] == {"id": "a", "summary": "new"}


def test_replace_tolerates_missing_sources_key():
    # reconcile updates omit the `sources` key entirely — must not blow up.
    t = GraphEventTranslator()
    t.translate("initialize", {"nodes": [_node("a")], "edges": []})
    events = t.translate("reconcile", {"nodes": Replace([_node("a")]), "edges": Replace([])})
    assert isinstance(events, list)


def test_replace_emits_edge_removed():
    t = GraphEventTranslator()
    t.translate("initialize", {"nodes": [], "edges": [_edge("a", "b")]})
    events = t.translate("postprocess", {"edges": Replace([])})
    er = [e for e in events if e["type"] == "edge_removed"]
    assert len(er) == 1
    assert er[0]["data"] == {"source": "a", "target": "b", "type": "explains"}


def test_replace_removes_edges_by_full_source_target_type_identity():
    t = GraphEventTranslator()
    t.translate("initialize", {"nodes": [], "edges": [
        _edge("a", "b", "part_of"),
        _edge("a", "b", "explains"),
    ]})
    events = t.translate("postprocess", {"edges": Replace([_edge("a", "b", "explains")])})
    removed = [e for e in events if e["type"] == "edge_removed"]
    assert len(removed) == 1
    assert removed[0]["data"] == {"source": "a", "target": "b", "type": "part_of"}


# --- stage events ------------------------------------------------------------ #

def test_stage_emitted_once_until_changed():
    t = GraphEventTranslator()
    e1 = t.translate("pipeline_subgraph", {"nodes": [_node("a")]})
    e2 = t.translate("pipeline_subgraph", {"nodes": [_node("b")]})
    assert any(e["type"] == "stage" for e in e1)
    assert not any(e["type"] == "stage" for e in e2)


def test_stage_event_value():
    t = GraphEventTranslator()
    events = t.translate("reconcile", {"nodes": Replace([])})
    stage = next(e for e in events if e["type"] == "stage")
    assert stage["data"]["stage"] == "reconciling"


def test_pipeline_stage_event_carries_layer_and_parent_id():
    t = GraphEventTranslator()
    events = t.translate("pipeline_subgraph", {
        "nodes": [_node("tiling", layer="L2", parent_id="mechanism")],
    })
    stage = next(e for e in events if e["type"] == "stage")
    assert stage["layer"] == "L2"
    assert stage["data"] == {"stage": "expanding", "layer": "L2", "parent_id": "mechanism"}


def test_reconcile_stage_reuses_active_layer():
    t = GraphEventTranslator()
    t.translate("pipeline_subgraph", {
        "nodes": [_node("tiling", layer="L2", parent_id="mechanism")],
    })
    events = t.translate("reconcile", {"nodes": Replace([_node("tiling", layer="L2")])})
    stage = next(e for e in events if e["type"] == "stage")
    assert stage["layer"] == "L2"
    assert stage["data"] == {"stage": "reconciling", "layer": "L2"}


# --- snapshot ---------------------------------------------------------------- #

def test_snapshot_reflects_known_graph():
    t = GraphEventTranslator()
    t.translate("initialize", {
        "nodes": [_node("a")],
        "edges": [_edge("a", "b")],
        "sources": [{"local_id": 1, "title": "T", "url": "u", "publisher": "p"}],
    })
    snap = t.snapshot()
    assert [n["id"] for n in snap["nodes"]] == ["a"]
    assert len(snap["edges"]) == 1
    assert len(snap["sources"]) == 1
