import pytest

from app.agents.base import strip_json_fences, traced_run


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
