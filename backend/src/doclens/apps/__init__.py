"""App adapters: one package per product DocLens can learn.

The core never imports an app; apps are looked up here by name.
"""

from doclens.apps.claude_code.config import CLAUDE_CODE
from doclens.apps.fablecut import FABLECUT

WEB_APPS = {CLAUDE_CODE.app: CLAUDE_CODE}
"""Docs crawled from a website: `doclens crawl`."""
LOCAL_APPS = {FABLECUT.app: FABLECUT}
"""Docs read from a local repo: `doclens ingest`."""
APPS = sorted(WEB_APPS.keys() | LOCAL_APPS.keys())
