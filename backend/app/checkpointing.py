from __future__ import annotations

import sqlite3
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver

from app.config import settings


def _sqlite_path() -> Path:
    db_uri = settings.checkpoint_db_uri
    if db_uri and db_uri.startswith("sqlite:///"):
        return Path(db_uri.removeprefix("sqlite:///"))
    return Path(settings.checkpoint_path)


def make_checkpointer():
    backend = (settings.checkpoint_backend or "memory").lower()
    if backend == "memory":
        return MemorySaver()
    if backend == "sqlite":
        from langgraph.checkpoint.sqlite import SqliteSaver

        path = _sqlite_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), check_same_thread=False)
        return SqliteSaver(conn)
    raise ValueError(f"Unsupported checkpoint_backend: {settings.checkpoint_backend}")
