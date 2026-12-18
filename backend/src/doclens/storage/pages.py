"""Cleaned pages, keyed by app and URL."""

import sqlite3
from dataclasses import astuple, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Page:
    """Field order matches the table's column order."""

    app: str
    source_url: str
    title: str
    markdown: str
    content_hash: str
    version: str
    """Product version when this content was first seen."""
    fetched_at: str


class PageStore:
    def __init__(self, path: Path | str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, autocommit=True)
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS pages (
                app TEXT NOT NULL,
                source_url TEXT NOT NULL,
                title TEXT NOT NULL,
                markdown TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                version TEXT NOT NULL,
                fetched_at TEXT NOT NULL,
                PRIMARY KEY (app, source_url)
            ) STRICT"""
        )

    def close(self) -> None:
        self._db.close()

    def hashes(self, app: str) -> dict[str, str]:
        return dict(
            self._db.execute("SELECT source_url, content_hash FROM pages WHERE app = ?", (app,))
        )

    def save(self, page: Page) -> None:
        self._db.execute("INSERT OR REPLACE INTO pages VALUES (?, ?, ?, ?, ?, ?, ?)", astuple(page))

    def delete(self, app: str, source_url: str) -> None:
        self._db.execute("DELETE FROM pages WHERE app = ? AND source_url = ?", (app, source_url))

    def pages(self, app: str) -> list[Page]:
        rows = self._db.execute(
            """SELECT app, source_url, title, markdown, content_hash, version, fetched_at
            FROM pages WHERE app = ? ORDER BY source_url""",
            (app,),
        )
        return [Page(*row) for row in rows]
