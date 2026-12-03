"""LangGraph SQLite checkpointer setup for execution recovery and interrupts."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver


def get_sqlite_checkpointer(db_path: str = "data/checkpoints.db") -> SqliteSaver:
    """Create a SqliteSaver checkpointer for LangGraph state persistence."""
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    return SqliteSaver(conn)
