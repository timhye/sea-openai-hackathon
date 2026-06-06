from __future__ import annotations

import operator
from typing import get_type_hints

from app.state import Replace
from app.task_state import TaskState, merge_artifacts, merge_approvals, merge_errors, merge_steps


def test_task_state_has_required_fields():
    hints = get_type_hints(TaskState, include_extras=True)
    required = {
        "run_id",
        "task",
        "user_context",
        "status",
        "intent",
        "required_capabilities",
        "selected_tools",
        "plan",
        "steps",
        "approvals",
        "artifacts",
        "result",
        "errors",
        "conversation_turns",
    }
    assert required.issubset(hints.keys())


def test_task_steps_upsert_by_id():
    assert merge_steps([{"id": "a", "status": "started"}], [{"id": "a", "status": "done"}]) == [
        {"id": "a", "status": "done"}
    ]
    assert merge_steps([{"id": "a"}], [{"id": "a"}, {"id": "b"}]) == [
        {"id": "a"},
        {"id": "b"},
    ]


def test_task_artifacts_upsert_by_id():
    a = [{"id": "artifact-1", "status": "created"}]
    b = [{"id": "artifact-1", "status": "updated"}, {"id": "artifact-2", "status": "created"}]
    assert merge_artifacts(a, b) == [
        {"id": "artifact-1", "status": "updated"},
        {"id": "artifact-2", "status": "created"},
    ]


def test_task_approvals_append():
    first = [{"id": "1", "approved": True}]
    second = [{"id": "2", "approved": False}]
    assert merge_approvals(first, second) == [
        {"id": "1", "approved": True},
        {"id": "2", "approved": False},
    ]


def test_task_errors_append():
    first = [{"message": "m1"}]
    second = [{"message": "m2"}]
    assert merge_errors(first, second) == [
        {"message": "m1"},
        {"message": "m2"},
    ]


def test_task_reducers_allow_replace():
    replaced = Replace([{"id": "a", "status": "done"}])
    assert merge_steps([{"id": "b"}], replaced) == [{"id": "a", "status": "done"}]
    assert merge_artifacts([{"id": "old"}], Replace([])) == []
