"""In-process event transport for live graph streaming.

A ``RunStream`` owns one run's :class:`GraphEventTranslator` plus the list of SSE
subscriber queues. The build/query driver mutates the translator and ``publish``es
the resulting events; each subscriber's ``asyncio.Queue`` receives them. ``seq`` is
a per-run monotonic counter stamped at publish time so a reconnecting client can
drop anything already covered by its initial snapshot.

Single-process / single-worker by design (demo scale): the registry is a plain
dict, so it does NOT survive a process restart and is NOT shared across uvicorn
workers. Run the API with one worker.
"""
import asyncio
import json

from app.streaming.translator import GraphEventTranslator


def format_sse(event: dict) -> str:
    """Serialize one envelope event as a Server-Sent-Events data frame."""
    return f"data: {json.dumps(event)}\n\n"


class RunStream:
    def __init__(self, run_id: str, translator: object | None = None):
        self.run_id = run_id
        self.translator = translator or GraphEventTranslator()
        self._subscribers: list[asyncio.Queue] = []
        self._seq = 0
        self.done = False

    @property
    def seq(self) -> int:
        return self._seq

    def publish(self, events: list[dict]) -> None:
        # Synchronous (no await): a chunk's translate()+publish() is atomic on the
        # event loop, so a concurrent snapshot read never sees a half-applied step.
        for ev in events:
            self._seq += 1
            ev["seq"] = self._seq
            for q in list(self._subscribers):
                q.put_nowait(ev)

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        if q in self._subscribers:
            self._subscribers.remove(q)

    def snapshot_event(self, phase: str = "build") -> dict:
        """Full current graph, tagged with the current seq. Sent first on every new
        SSE connection; the client applies later deltas (seq > this) on top."""
        return {
            "type": "snapshot",
            "phase": phase,
            "layer": None,
            "seq": self._seq,
            "data": self.translator.snapshot(),
        }


class StreamRegistry:
    def __init__(self):
        self._runs: dict[str, RunStream] = {}

    def create(self, run_id: str, *, translator: object | None = None) -> RunStream:
        rs = RunStream(run_id, translator=translator)
        self._runs[run_id] = rs
        return rs

    def get(self, run_id: str) -> RunStream | None:
        return self._runs.get(run_id)

    def drop(self, run_id: str) -> None:
        self._runs.pop(run_id, None)


# Module-level singleton shared by the driver and the SSE endpoint.
registry = StreamRegistry()
