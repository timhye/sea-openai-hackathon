import pytest


@pytest.mark.asyncio
async def test_task_run_store_recovers_snapshot_from_sqlite_after_reinstantiation(
    tmp_path,
    monkeypatch,
):
    import app.task_snapshot_graph as task_snapshot_graph
    from app.config import settings
    from app.task_runtime import TaskRunStore

    checkpoint_path = tmp_path / "task-checkpoints.sqlite"
    monkeypatch.setattr(settings, "checkpoint_backend", "sqlite", raising=False)
    monkeypatch.setattr(settings, "checkpoint_db_uri", None, raising=False)
    monkeypatch.setattr(settings, "checkpoint_path", str(checkpoint_path), raising=False)

    first_store = TaskRunStore(graph=task_snapshot_graph.build_task_snapshot_graph())
    created = await first_store.create_task("Inspect the repo and write a report.")

    second_store = TaskRunStore(graph=task_snapshot_graph.build_task_snapshot_graph())
    recovered = second_store.get(created.run_id)

    assert recovered is not None
    assert recovered.run_id == created.run_id
    assert recovered.status == created.status
    assert recovered.snapshot().model_dump(mode="json") == created.snapshot().model_dump(mode="json")
    assert second_store.hub._subscribers == {}
