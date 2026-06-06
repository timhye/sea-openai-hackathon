from __future__ import annotations

import asyncio
import json
from typing import Any


def format_sse(event: dict[str, Any]) -> str:
    """Serialize one event as an SSE frame."""
    return f"data: {json.dumps(event)}\n\n"


class RunStream:
    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.done = False
        self._seq = 0
        self._snapshot: dict[str, Any] = {"nodes": [], "edges": [], "sources": []}
        self._subscribers: list[asyncio.Queue[dict[str, Any]]] = []

    @property
    def seq(self) -> int:
        return self._seq

    def set_snapshot(self, snapshot: dict[str, Any]) -> None:
        self._snapshot = snapshot

    def snapshot_event(self) -> dict[str, Any]:
        return {
            "type": "snapshot",
            "seq": self._seq,
            "data": self._snapshot,
        }

    def publish(self, events: list[dict[str, Any]]) -> None:
        for event in events:
            self._seq += 1
            envelope = {**event, "seq": self._seq}
            for subscriber in list(self._subscribers):
                subscriber.put_nowait(envelope)

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        if queue in self._subscribers:
            self._subscribers.remove(queue)

    def close(self) -> None:
        self.done = True
        self.publish([{"type": "done", "data": {"run_id": self.run_id}}])


class StreamRegistry:
    def __init__(self) -> None:
        self._streams: dict[str, RunStream] = {}

    def create(self, run_id: str) -> RunStream:
        stream = RunStream(run_id)
        self._streams[run_id] = stream
        return stream

    def get(self, run_id: str) -> RunStream | None:
        return self._streams.get(run_id)

    def drop(self, run_id: str) -> None:
        self._streams.pop(run_id, None)


registry = StreamRegistry()
