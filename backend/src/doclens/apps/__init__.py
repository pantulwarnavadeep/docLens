"""App adapters: one package per product DocLens can learn.

The core never imports an app; apps are looked up here by name.
"""

from doclens.apps.claude_code.config import CLAUDE_CODE

APPS = {config.app: config for config in (CLAUDE_CODE,)}
