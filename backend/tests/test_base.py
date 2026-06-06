import pytest

from app.agents.base import strip_json_fences, traced_run, traced_task_run, traced_task_span


def test_strip_removes_json_fence():
    raw = '```json\n{"key": "value"}\n```'
    assert strip_json_fences(raw) == '{"key": "value"}'


def test_strip_removes_plain_fence():
    raw = '```\n{"key": "value"}\n```'
    assert strip_json_fences(raw) == '{"key": "value"}'


def test_strip_passthrough_clean():
    raw = '{"key": "value"}'
    assert strip_json_fences(raw) == '{"key": "value"}'


def test_strip_handles_whitespace():
    raw = '  ```json\n{"key": 1}\n```  '
    assert strip_json_fences(raw) == '{"key": 1}'


@pytest.mark.asyncio
async def test_traced_run_invokes_fn_and_returns_result():
    # With Opik unconfigured (no OPIK_API_KEY in tests) traced_run is a passthrough
    # that still awaits the async callable and returns its value.
    calls = []

    async def fn():
        calls.append(1)
        return "ok"

    result = await traced_run(fn, name="build", thread_id="r1")
    assert result == "ok"
    assert calls == [1]


@pytest.mark.asyncio
async def test_traced_task_run_passthrough_without_opik():
    async def fn():
        return "task-ok"

    result = await traced_task_run(
        fn,
        trace_name="task_run",
        run_id="run_1",
        metadata={
            "run_id": "run_1",
            "selected_tool_ids": ["file_reader_mock"],
            "approval_count": 0,
            "artifact_count": 0,
            "final_status": "completed",
        },
    )

    assert result == "task-ok"


@pytest.mark.asyncio
async def test_traced_task_span_passthrough_without_opik():
    calls = []

    @traced_task_span("execute_step", metadata={"tool_id": "file_reader_mock"})
    async def fn():
        calls.append("called")
        return "span-ok"

    assert await fn() == "span-ok"
    assert calls == ["called"]


def test_traced_task_span_supports_sync_functions_without_opik():
    @traced_task_span("select_tools")
    def fn():
        return "sync-ok"

    assert fn() == "sync-ok"


def test_task_trace_helpers_reject_ambiguous_names():
    async def fn():
        return "unused"

    with pytest.raises(ValueError):
        traced_task_span("run_tool")

    import asyncio

    with pytest.raises(ValueError):
        asyncio.run(traced_task_run(fn, trace_name="task", run_id="run_1"))
