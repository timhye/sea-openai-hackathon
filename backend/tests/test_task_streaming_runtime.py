from __future__ import annotations

import pytest

class _InterruptValue:
    def __init__(self, value: dict):
        self.value = value


@pytest.mark.asyncio
async def test_task_event_translator_emits_step_and_complete_events():
    from app.streaming.task_translator import TaskEventTranslator

    translator = TaskEventTranslator()
    updates = translator.translate(
        "build_plan",
        {
            "steps": [{"id": "plan-created", "status": "pending", "summary": "create a plan"}],
        },
        phase="run",
    )

    event_types = [event["type"] for event in updates]
    assert event_types == ["step_started"]

    completes = translator.translate(
        "synthesize_result",
        {"status": "completed", "result": {"status": "ok", "summary": "done"}},
        phase="run",
    )
    assert any(event["type"] == "complete" for event in completes)


@pytest.mark.asyncio
async def test_task_driver_publishes_approval_request_on_interrupt(monkeypatch):
    from app.streaming.bus import RunStream, registry
    from app.streaming.task_driver import drive_task
    from app.streaming.task_translator import TaskEventTranslator

    async def _fake_astream(payload, config, *, stream_mode):
        yield {"intake_task": {"run_id": payload["run_id"], "status": "running", "intent": None}}
        yield {"__interrupt__": [_InterruptValue({"status": "awaiting_approval", "reason": "need confirmation"})]}

    class _FakeGraph:
        def __aiter__(self):
            return self

        def astream(self, payload, config, stream_mode):
            return _fake_astream(payload, config, stream_mode=stream_mode)

    monkeypatch.setattr("app.streaming.task_driver.compiled_task_graph", _FakeGraph())
    rs = registry.create("runtime-task-stream", translator=TaskEventTranslator())
    queue = rs.subscribe()
    try:
        await drive_task(
            "runtime-task-stream",
            {"run_id": "runtime-task-stream", "status": "created", "task": "run"},
            {"configurable": {"thread_id": "runtime-task-stream"}},
        )
        first = await queue.get()
        assert first["type"] == "status_changed"
        second = await queue.get()
        assert second["type"] == "approval_requested"
        assert second["data"]["status"] == "awaiting_approval"
    finally:
        rs.unsubscribe(queue)
        registry.drop("runtime-task-stream")
