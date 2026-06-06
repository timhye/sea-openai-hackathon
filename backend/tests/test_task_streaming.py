from tests.task_agent_fixtures import (
    all_task_fixtures,
    approval_required_task,
    events_after_snapshot,
    failed_tool_task,
    task_events,
)


def test_task_event_fixtures_start_with_snapshot():
    for fixture in all_task_fixtures():
        events = task_events(fixture)

        assert events[0]["type"] == "snapshot"
        assert events[0]["seq"] == 0
        assert events[0]["data"]["run_id"] == fixture.run_id
        assert events[0]["data"]["plan"]["steps"]


def test_task_event_sequences_have_monotonic_unique_seq_values():
    for fixture in all_task_fixtures():
        seq_values = [event["seq"] for event in task_events(fixture)]

        assert seq_values == sorted(seq_values)
        assert len(seq_values) == len(set(seq_values))


def test_reconnect_filters_events_covered_by_snapshot_sequence():
    events = task_events(failed_tool_task())

    remaining = events_after_snapshot(events, snapshot_seq=1)

    assert all(event["seq"] > 1 for event in remaining)
    assert [event["type"] for event in remaining] == ["task_failed"]


def test_approval_stream_emits_approval_before_awaiting_status():
    events = task_events(approval_required_task())

    assert [event["type"] for event in events] == [
        "snapshot",
        "approval_required",
        "task_status",
    ]
    assert events[1]["data"]["step_id"] == "send_update"
    assert events[-1]["data"]["status"] == "awaiting_approval"


def test_failed_tool_stream_ends_with_task_failed_event():
    events = task_events(failed_tool_task())

    assert events[-1]["type"] == "task_failed"
    assert events[-1]["data"]["status"] == "failed"
    assert events[-1]["data"]["errors"][0]["step_id"] == "read_missing_file"
