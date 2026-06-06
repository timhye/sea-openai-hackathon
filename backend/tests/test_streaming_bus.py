from __future__ import annotations

from app.streaming.bus import RunStream, StreamRegistry, format_sse


def test_publish_stamps_monotonic_sequence() -> None:
    stream = RunStream("run")
    queue = stream.subscribe()

    stream.publish([{"type": "stage", "data": {}}, {"type": "done", "data": {}}])

    assert queue.get_nowait()["seq"] == 1
    assert queue.get_nowait()["seq"] == 2


def test_snapshot_event_uses_latest_snapshot() -> None:
    stream = RunStream("run")
    stream.set_snapshot({"nodes": [{"id": "a"}], "edges": [], "sources": []})

    snapshot = stream.snapshot_event()

    assert snapshot["type"] == "snapshot"
    assert snapshot["data"]["nodes"] == [{"id": "a"}]


def test_registry_create_get_drop() -> None:
    registry = StreamRegistry()

    stream = registry.create("run")

    assert registry.get("run") is stream
    registry.drop("run")
    assert registry.get("run") is None


def test_format_sse() -> None:
    assert format_sse({"type": "x", "seq": 1}) == 'data: {"type": "x", "seq": 1}\n\n'
