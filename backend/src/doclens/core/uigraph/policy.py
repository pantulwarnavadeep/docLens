"""What automatic exploring may press. Everything that is not allowed is left alone.

Three layers, each of which is enough to keep a project whole:

1. a control is pressed only when it is on the app's allow list, or is of a sort that only
   shows something (a tab, a menu button, a folded section). The app's deny list and words
   such as "delete" come before that;
2. the browser refuses every request that could change or send something, and every
   request to another computer;
3. the project is compared before and after each press, and a change ends the run.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlsplit

from doclens.core.uigraph.model import Action

DANGER = re.compile(
    r"\b(delete|remove|erase|clear|discard|reset|restore|revert|overwrite|replace|cut"
    r"|export|render|upload|import|download|publish|share|send|submit|save|archive"
    r"|sign ?(?:out|in)|log ?(?:out|in)|buy|pay|purchase|subscribe|install|update)\b",
    re.IGNORECASE,
)
ASKS = re.compile(
    r"are you sure|can(?:no|')t be undone|cannot be undone|permanently|confirm\b", re.IGNORECASE
)
"""Text of a dialog that asks before doing something for good."""


@dataclass(frozen=True)
class Opener:
    """A control that may be pressed, because it only shows something."""

    css: str
    why: str
    name: str | None = None
    """Only those whose name fits this pattern."""
    action: Action = "click"
    again: bool = False
    """It shows something else once a thing of the user's is selected: press it then too."""


@dataclass(frozen=True)
class Policy:
    allow: tuple[Opener, ...]
    deny: tuple[str, ...]
    """CSS of controls, or of what holds them, that are never pressed."""
    writes: tuple[tuple[str, str], ...] = ()
    """(method, path pattern) of requests other than GET that change nothing that matters."""


@dataclass(frozen=True)
class Facts:
    """What is known of a control when it is judged."""

    name: str
    title: str = ""
    allowed: tuple[int, ...] = ()
    """Openers whose CSS fits."""
    denied: tuple[int, ...] = ()
    shows: bool = False
    """Marked by the page as a tab, a menu button or a folded section."""
    disabled: bool = False


@dataclass(frozen=True)
class Verdict:
    kind: Literal["press", "refused", "left alone", "not a control"]
    why: str
    openers: tuple[Opener, ...] = ()


def judge(facts: Facts, policy: Policy) -> Verdict:
    if facts.denied:
        return Verdict("refused", f"on the deny list ({policy.deny[facts.denied[0]]})")
    if facts.disabled:
        return Verdict("left alone", "it is disabled")
    openers = tuple(
        o
        for i in facts.allowed
        if (o := policy.allow[i]).name is None or re.search(o.name, facts.name, re.IGNORECASE)
    )
    if openers:
        return Verdict("press", openers[0].why, openers)
    word = DANGER.search(f"{facts.name} {facts.title}")
    if word:
        return Verdict("refused", f'says "{word.group(0).lower()}"')
    if facts.shows:
        return Verdict("press", "a tab, menu button or section", (Opener("", "shows something"),))
    return Verdict("left alone", "not on the allow list")


def may_request(method: str, url: str, home: str, policy: Policy) -> bool:
    """Whether the page may send this while it is explored."""
    parts, own = urlsplit(url), urlsplit(home)
    if parts.scheme in ("data", "blob", "chrome-extension", "about"):
        return True
    if (parts.scheme, parts.netloc) != (own.scheme, own.netloc):
        return False
    if method in ("GET", "HEAD"):
        return True
    return any(method == m and re.fullmatch(p, parts.path) for m, p in policy.writes)


def asks_first(texts: Sequence[str], roles: Sequence[str]) -> bool:
    """Does a screen that just opened ask for confirmation?"""
    return "alertdialog" in roles or any(ASKS.search(t) for t in texts)


def facts_from(raw: dict[str, Any], name: str, title: str) -> Facts:
    return Facts(
        name,
        title,
        tuple(raw["allowed"]),
        tuple(raw["denied"]),
        bool(raw["shows"]),
        bool(raw["disabled"]),
    )
