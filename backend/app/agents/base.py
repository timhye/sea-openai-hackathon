import os
import re
from inspect import iscoroutinefunction
from pathlib import Path
from openai import AsyncOpenAI
from app.config import settings

try:
    import opik
    from opik import opik_context
    from opik.integrations.openai import track_openai as _track
    _HAS_OPIK = True
except ImportError:
    _HAS_OPIK = False


def _opik_enabled() -> bool:
    # Only trace when Opik is both installed AND configured. Gating on the API key
    # keeps mocked unit tests (which never set OPIK_API_KEY) free of stray traces.
    return _HAS_OPIK and bool(os.environ.get("OPIK_API_KEY"))


def strip_json_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return text.strip()


def get_client() -> AsyncOpenAI:
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    if _opik_enabled():
        client = _track(client)
    return client


def _update_current_trace(*, name: str, thread_id: str, metadata: dict | None = None) -> None:
    try:
        opik_context.update_current_trace(
            name=name,
            thread_id=thread_id,
            metadata=metadata or {},
        )
    except TypeError:
        opik_context.update_current_trace(name=name, thread_id=thread_id)


def update_current_trace_metadata(*, name: str, thread_id: str, metadata: dict) -> None:
    if _opik_enabled():
        _update_current_trace(name=name, thread_id=thread_id, metadata=metadata)


async def traced_ainvoke(graph, payload, config, *, name: str, thread_id: str):
    """Invoke a LangGraph graph inside a SINGLE Opik trace so all nested calls bundle.

    ``track_openai`` (see ``get_client``) logs each OpenAI call against the *current*
    Opik trace context. With no enclosing context, every research/expansion/linker/
    embedding call across the parallel ``Send`` fan-out — and inside the config-less
    ``pipeline_graph.ainvoke()`` subgraph — scatters into its own top-level trace.

    Wrapping the run in an ``@opik.track`` entrypoint opens that context. Opik tracks it
    via contextvars, which asyncio copies into the ``Send`` worker tasks and ordinary
    awaits inherit into the subgraph, so every nested call nests under this one trace —
    one mechanism end to end (unlike the LangChain ``OpikTracer`` callback, which never
    sees raw OpenAI SDK calls and does not propagate into the config-less subgraph).

    ``thread_id`` groups a build and its later ``/query`` runs into one Opik thread.
    No-op (plain ``ainvoke``) when Opik is absent or unconfigured.
    """
    if not _opik_enabled():
        return await graph.ainvoke(payload, config)

    # capture_output=False: the run returns the full MainState (incl. large
    # node_embeddings vectors); the useful data lives in the nested LLM spans,
    # not this entrypoint span.
    @opik.track(name=name, capture_output=False)
    async def _run():
        _update_current_trace(name=name, thread_id=thread_id)
        return await graph.ainvoke(payload, config)

    return await _run()


async def traced_run(fn, *, name: str, thread_id: str):
    """Run an arbitrary async callable inside a SINGLE Opik trace.

    Same mechanism as ``traced_ainvoke``, but for a custom consumer rather than a
    bare ``graph.ainvoke``: the streaming driver drives ``graph.astream(...)`` in a
    loop, so it needs to open the trace context itself. Wrapping the loop here keeps
    every nested ``track_openai`` call bundled under one trace and grouped under the
    run's ``thread_id`` — preserving the Opik bundling that the non-streaming path
    got from ``traced_ainvoke``. No-op passthrough when Opik is absent/unconfigured.
    """
    if not _opik_enabled():
        return await fn()

    @opik.track(name=name, capture_output=False)
    async def _run():
        _update_current_trace(name=name, thread_id=thread_id)
        return await fn()

    return await _run()


async def traced_task_run(fn, *, trace_name: str, run_id: str, metadata: dict | None = None):
    """Run task-agent work inside one Opik trace with sanitized metadata only."""
    if trace_name not in {"task_run", "task_message"}:
        raise ValueError("task trace_name must be 'task_run' or 'task_message'")

    if not _opik_enabled():
        return await fn()

    @opik.track(name=trace_name, capture_input=False, capture_output=False)
    async def _run():
        _update_current_trace(name=trace_name, thread_id=run_id, metadata=metadata)
        return await fn()

    return await _run()


def traced_task_span(name: str, *, metadata: dict | None = None):
    """Decorate a task-agent phase span without capturing potentially sensitive inputs."""
    allowed = {
        "classify_intent",
        "select_tools",
        "build_plan",
        "execute_step",
        "synthesize_result",
    }
    if name not in allowed:
        raise ValueError(f"unsupported task span name: {name}")

    def decorator(fn):
        if not _opik_enabled():
            return fn

        if iscoroutinefunction(fn):
            @opik.track(name=name, capture_input=False, capture_output=False)
            async def _run(*args, **kwargs):
                if metadata:
                    opik_context.update_current_span(name=name, metadata=metadata)
                return await fn(*args, **kwargs)

            return _run

        @opik.track(name=name, capture_input=False, capture_output=False)
        def _run_sync(*args, **kwargs):
            if metadata:
                opik_context.update_current_span(name=name, metadata=metadata)
            return fn(*args, **kwargs)

        return _run_sync

    return decorator


def traced_node(name: str, *, capture_input: bool = True, capture_output: bool = True):
    """Decorator that wraps a LangGraph node/agent fn in an Opik span named ``name``.

    Gives the trace tree pipeline shape (build -> pipeline[node] -> research/
    expansion/linker -> llm) instead of 42 flat spans. The span nests under whatever
    trace/span is active — the ``traced_ainvoke`` entrypoint and any enclosing node
    span — and ``track_openai`` calls inside nest under it. Nesting holds across the
    parallel ``Send`` fan-out and the config-less subgraph (verified, see
    tests/smoke_opik_nesting.py).

    Gated on ``_opik_enabled()`` at import (decoration) time: a no-op passthrough when
    Opik is absent or unconfigured, so mocked unit tests are unaffected. Pass
    ``capture_output=False`` for nodes that return the full graph (reconcile/
    postprocess) to avoid logging large payloads.
    """
    def decorator(fn):
        if not _opik_enabled():
            return fn
        return opik.track(name=name, capture_input=capture_input, capture_output=capture_output)(fn)
    return decorator


def load_prompt(agent: str, version: str) -> str:
    """Load a prompt from backend/prompts/<agent>/<version>.md"""
    prompts_dir = Path(__file__).parents[2] / "prompts"
    path = prompts_dir / agent / f"{version}.md"
    return path.read_text(encoding="utf-8").strip()
