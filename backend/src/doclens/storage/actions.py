"""Per-page UI action maps, so re-runs only extract pages that changed."""

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from doclens.schemas import UIAction


@dataclass(frozen=True)
class PageMap:
    app: str
    source_url: str
    content_hash: str
    extractor: str
    """Model and extractor version that produced the map."""
    valid: bool
    actions: list[UIAction]
    errors: list[str]
    extracted_at: str


class ActionStore:
    def __init__(self, path: Path | str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, autocommit=True)
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS page_actions (
                app TEXT NOT NULL,
                source_url TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                extractor TEXT NOT NULL,
                valid INTEGER NOT NULL,
                actions TEXT NOT NULL,
                errors TEXT NOT NULL,
                extracted_at TEXT NOT NULL,
                PRIMARY KEY (app, source_url)
            ) STRICT"""
        )

    def close(self) -> None:
        self._db.close()

    def save(self, page_map: PageMap) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO page_actions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                page_map.app,
                page_map.source_url,
                page_map.content_hash,
                page_map.extractor,
                int(page_map.valid),
                json.dumps([action.model_dump(mode="json") for action in page_map.actions]),
                json.dumps(page_map.errors),
                page_map.extracted_at,
            ),
        )

    def delete(self, app: str, source_url: str) -> None:
        self._db.execute(
            "DELETE FROM page_actions WHERE app = ? AND source_url = ?", (app, source_url)
        )

    def maps(self, app: str) -> dict[str, PageMap]:
        rows = self._db.execute(
            """SELECT app, source_url, content_hash, extractor, valid, actions, errors,
            extracted_at FROM page_actions WHERE app = ? ORDER BY source_url""",
            (app,),
        )
        return {
            row[1]: PageMap(
                app=row[0],
                source_url=row[1],
                content_hash=row[2],
                extractor=row[3],
                valid=bool(row[4]),
                actions=[UIAction.model_validate(item) for item in json.loads(row[5])],
                errors=json.loads(row[6]),
                extracted_at=row[7],
            )
            for row in rows
        }
