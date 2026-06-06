from __future__ import annotations

from typing import Annotated, TypedDict

from app.state import Replace


def _to_list(value: object) -> list[dict]:
    if isinstance(value, Replace):
        return list(value.items)
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return list(value)  # type: ignore[arg-type]


def merge_list(existing: list[dict] | None, update: object) -> list[dict]:
    """Append list deltas or replace when ``Replace`` is provided."""
    if isinstance(update, Replace):
        return list(update.items)
    return (existing or []) + list(update or [])


def _merge_upsert(existing: list[dict] | None, update: object, *, dedupe_by_id: bool) -> list[dict]:
    if isinstance(update, Replace):
        return list(update.items)

    current = list(existing or [])
    if update is None:
        return current

    normalized = _to_list(update)
    if not normalized:
        return current

    if not dedupe_by_id:
        return current + normalized

    index_by_id = {
        item.get("id"): idx
        for idx, item in enumerate(current)
        if isinstance(item, dict) and item.get("id")
    }
    for item in normalized:
        if not isinstance(item, dict):
            current.append(item)
            continue
        item_id = item.get("id")
        if not item_id:
            current.append(item)
            continue
        index = index_by_id.get(item_id)
        if index is None:
            index_by_id[item_id] = len(current)
            current.append(item)
        else:
            current[index] = item

    return current


def merge_steps(existing: list[dict] | None, update: object) -> list[dict]:
    """Merge steps by id, replacing prior entries for the same id."""
    return _merge_upsert(existing, update, dedupe_by_id=True)


def merge_artifacts(existing: list[dict] | None, update: object) -> list[dict]:
    """Merge artifacts by id, replacing prior entries for the same id."""
    return _merge_upsert(existing, update, dedupe_by_id=True)


def merge_approvals(existing: list[dict] | None, update: object) -> list[dict]:
    """Append approvals in order."""
    if isinstance(update, Replace):
        return list(update.items)
    if update is None:
        return list(existing or [])
    return (existing or []) + list(update or [])


def merge_errors(existing: list[dict] | None, update: object) -> list[dict]:
    """Append errors in order."""
    if isinstance(update, Replace):
        return list(update.items)
    if update is None:
        return list(existing or [])
    return (existing or []) + list(update or [])


def merge_conversation_turns(existing: list[dict] | None, update: object) -> list[dict]:
    """Append conversation turns in order."""
    if isinstance(update, Replace):
        return list(update.items)
    if update is None:
        return list(existing or [])
    return (existing or []) + list(update or [])


class TaskState(TypedDict):
    run_id: str
    task: str
    user_context: dict
    status: str
    intent: dict | None
    required_capabilities: list[str]
    selected_tools: list[dict]
    plan: dict | None
    steps: Annotated[list[dict], merge_steps]
    approvals: Annotated[list[dict], merge_approvals]
    artifacts: Annotated[list[dict], merge_artifacts]
    result: dict | None
    errors: Annotated[list[dict], merge_errors]
    conversation_turns: Annotated[list[dict], merge_conversation_turns]
