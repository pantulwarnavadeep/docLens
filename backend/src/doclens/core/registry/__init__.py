"""The expected-UI registry: the controls a product should have, and their docs coverage."""

from dataclasses import dataclass, field

from doclens.core.schemas import UIEntry


@dataclass
class Registry:
    app: str
    version: str
    entries: list[UIEntry]
    notes: list[str] = field(default_factory=list)
    """What the parsers skipped and why, for the report."""
