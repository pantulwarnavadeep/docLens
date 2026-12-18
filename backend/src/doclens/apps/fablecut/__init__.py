"""FableCut: a browser video editor, learned from a local clone of its repo.

Set FABLECUT_REPO to the clone's root folder (the one holding package.json).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from doclens.apps.fablecut.areas import AREA_RULES_VERSION, classify_area
from doclens.apps.fablecut.sources import APP, load_pages
from doclens.core.storage.pages import Page


@dataclass(frozen=True)
class LocalApp:
    """An app whose docs are read from files on this machine."""

    app: str
    repo_env: str
    """Environment variable holding the repo's path."""
    load_pages: Callable[[Path, datetime | None], tuple[str, list[Page]]]
    classify: Callable[[tuple[str, ...], str], str]
    rules_version: str
    """Part of the index version: a change re-indexes the app's chunks."""


FABLECUT = LocalApp(
    app=APP,
    repo_env="FABLECUT_REPO",
    load_pages=load_pages,
    classify=classify_area,
    rules_version=f"areas-{AREA_RULES_VERSION}",
)
