from __future__ import annotations

from app.state import Replace, merge_list


def test_merge_list_appends_updates() -> None:
    merged = merge_list([{"id": "a"}], [{"id": "b"}])

    assert merged == [{"id": "a"}, {"id": "b"}]


def test_merge_list_replaces_when_requested() -> None:
    merged = merge_list([{"id": "old"}], Replace([{"id": "new"}]))

    assert merged == [{"id": "new"}]


def test_merge_list_handles_none() -> None:
    assert merge_list(None, None) == []
