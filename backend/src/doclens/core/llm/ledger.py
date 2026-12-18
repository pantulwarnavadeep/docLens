"""Counts requests and tokens per model and UTC day, so a run stops before a daily cap."""

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path


def utc_day() -> str:
    return datetime.now(UTC).date().isoformat()


class UsageLedger:
    """SQLite counter. Pass ":memory:" in tests."""

    def __init__(self, path: Path | str) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS llm_usage ("
            " day TEXT NOT NULL, model TEXT NOT NULL,"
            " requests INTEGER NOT NULL DEFAULT 0,"
            " prompt_tokens INTEGER NOT NULL DEFAULT 0,"
            " completion_tokens INTEGER NOT NULL DEFAULT 0,"
            " PRIMARY KEY (day, model))"
        )
        self._db.commit()

    def record(self, model: str, prompt_tokens: int = 0, completion_tokens: int = 0) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO llm_usage (day, model, requests, prompt_tokens, completion_tokens)"
                " VALUES (?, ?, 1, ?, ?) ON CONFLICT (day, model) DO UPDATE SET"
                " requests = requests + 1,"
                " prompt_tokens = prompt_tokens + excluded.prompt_tokens,"
                " completion_tokens = completion_tokens + excluded.completion_tokens",
                (utc_day(), model, prompt_tokens, completion_tokens),
            )
            self._db.commit()

    def requests_today(self, model: str) -> int:
        with self._lock:
            row = self._db.execute(
                "SELECT requests FROM llm_usage WHERE day = ? AND model = ?", (utc_day(), model)
            ).fetchone()
        return row[0] if row else 0

    def close(self) -> None:
        self._db.close()
