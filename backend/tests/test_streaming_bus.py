"""Unit tests for the in-process EventBus (RunStream + StreamRegistry) and the
SSE frame serializer."""
from app.streaming.bus import RunStream, StreamRegistry, format_sse


def test_publish_stamps_monotonic_seq():
    rs = RunStream("r")
    q = rs.subscribe()
    rs.publish([{"type": "stage", "seq": None}, {"type": "node_added", "seq": None}])
    assert q.get_nowait()["seq"] == 1
    assert q.get_nowait()["seq"] == 2


def test_subscribe_receives_published_events():
    rs = RunStream("r")
    q = rs.subscribe()
    rs.publish([{"type": "x", "seq": None}])
    assert q.get_nowait()["type"] == "x"


def test_unsubscribe_stops_delivery():
    rs = RunStream("r")
    q = rs.subscribe()
    rs.unsubscribe(q)
    rs.publish([{"type": "x", "seq": None}])
    assert q.empty()


def test_snapshot_event_uses_translator_and_current_seq():
    rs = RunStream("r")
    rs.translator.translate("initialize", {"nodes": [{"id": "a", "label": "A", "layer": "L0"}], "edges": []})
    rs.publish([{"type": "stage", "seq": None}])  # seq -> 1
    snap = rs.snapshot_event()
    assert snap["type"] == "snapshot"
    assert snap["seq"] == 1
    assert [n["id"] for n in snap["data"]["nodes"]] == ["a"]


def test_registry_create_get_drop():
    reg = StreamRegistry()
    rs = reg.create("r1")
    assert reg.get("r1") is rs
    reg.drop("r1")
    assert reg.get("r1") is None


def test_format_sse_frame():
    assert format_sse({"type": "x", "seq": 1}) == 'data: {"type": "x", "seq": 1}\n\n'
