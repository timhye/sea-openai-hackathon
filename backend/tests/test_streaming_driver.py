"""Integration test: drive the REAL compiled graph (LLM boundary faked) through the
streaming driver and assert the envelope event sequence reaches subscribers.

Reuses the fake OpenAI client from test_build_query_flow so this exercises the
genuine astream(stream_mode="updates") path — parallel Send fan-out, Replace
cleanup passes, and the terminating interrupt — not a mock of it.
"""
import pytest

from tests.test_build_query_flow import _make_fake_client, _initial_state


@pytest.fixture
def patched(monkeypatch):
    fake = _make_fake_client()
    for mod in ("research", "expansion", "linker"):
        monkeypatch.setattr(f"app.agents.{mod}.get_client", lambda: fake)
    monkeypatch.setattr("app.reconciliation.get_client", lambda: fake)
    monkeypatch.setattr("app.semantic_links.get_client", lambda: fake)
    monkeypatch.setattr("app.graph.get_client", lambda: fake)
    return fake


def _drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


@pytest.mark.asyncio
async def test_build_stream_emits_snapshot_deltas_and_complete(patched):
    from app.streaming.bus import registry
    from app.streaming.driver import drive_build

    run_id = "drv-build"
    rs = registry.create(run_id)
    q = rs.subscribe()

    config = {"configurable": {"thread_id": run_id}}
    await drive_build(run_id, _initial_state(), config)

    events = _drain(q)
    types = [e["type"] for e in events]
    added_ids = [e["data"]["id"] for e in events if e["type"] == "node_added"]

    # L0 concept + L1 anchors streamed as node_added
    assert "flashattention" in added_ids
    assert "mechanism" in added_ids
    # at least one L2 node from the pipeline fan-out
    assert any(e["type"] == "node_added" and e["data"].get("layer") == "L2" for e in events)
    # stage events present, terminates with exactly one complete
    assert "stage" in types
    assert types[-1] == "complete"
    assert types.count("complete") == 1
    # seq monotonic from 1
    seqs = [e["seq"] for e in events]
    assert seqs == sorted(seqs)
    assert seqs[0] == 1

    snap = rs.snapshot_event()
    assert any(n["id"] == "flashattention" for n in snap["data"]["nodes"])


@pytest.mark.asyncio
async def test_query_expand_streams_query_phase(patched):
    from langgraph.types import Command
    from app.streaming.bus import registry
    from app.streaming.driver import drive_build, drive_query

    run_id = "drv-query"
    rs = registry.create(run_id)
    config = {"configurable": {"thread_id": run_id}}
    await drive_build(run_id, _initial_state(), config)

    q = rs.subscribe()  # subscribe after build, before the query turn
    await drive_query(run_id, Command(resume={"query": "How does tiling work?"}), config)

    events = _drain(q)
    assert events, "query turn produced no stream events"
    assert all(e["phase"] == "query_expand" for e in events)
    # the answered path (no expand) still surfaces stage events, and no build 'complete'
    assert any(e["type"] == "stage" for e in events)
    assert all(e["type"] != "complete" for e in events)
