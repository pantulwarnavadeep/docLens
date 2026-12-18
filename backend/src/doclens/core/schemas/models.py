"""Chunk, UIAction, Manifest and ActionLog.

Unknown fields are rejected so that malformed model output fails validation
instead of being silently trimmed.
"""

from datetime import date
from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, StringConstraints

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Sourced(_Model):
    """Provenance required on every chunk and UI-map entry (architecture rule 5)."""

    app: NonEmptyStr
    version: NonEmptyStr
    source_url: HttpUrl


class Audience(StrEnum):
    USER = "user"  # written for people using the product
    AGENT = "agent"  # written for agents or developers (APIs, schemas, internals)


class Chunk(_Sourced):
    id: NonEmptyStr
    breadcrumb: list[NonEmptyStr]
    text: NonEmptyStr
    content_hash: Sha256Hex
    source_path: NonEmptyStr | None = None
    """Repo file the chunk came from, for apps read from a local repo."""
    audience: Audience | None = None
    ui_area: NonEmptyStr | None = None
    """Part of the product the chunk is about, such as "timeline" or "export"."""


class ElementType(StrEnum):
    BUTTON = "button"
    MENU = "menu"
    MENU_ITEM = "menu_item"
    LINK = "link"
    TAB = "tab"
    TEXT_FIELD = "text_field"
    CHECKBOX = "checkbox"
    DROPDOWN = "dropdown"
    DIALOG = "dialog"
    ICON = "icon"
    COMMAND = "command"  # typed rather than clicked, such as "/config"
    SLIDER = "slider"
    SHORTCUT = "shortcut"  # a key combination, with no element to click
    SECTION = "section"  # a collapsible part of a panel, such as an Inspector section
    OTHER = "other"


class UIStep(_Model):
    """One step. A null path or shortcut means the docs do not state one."""

    label: NonEmptyStr
    menu_path: Annotated[list[NonEmptyStr], Field(min_length=1)] | None
    shortcut: NonEmptyStr | None
    element_type: ElementType


class UIAction(_Sourced):
    task: NonEmptyStr
    steps: Annotated[list[UIStep], Field(min_length=1)]


class UIEntry(_Sourced):
    """One control the product's UI is expected to have, found by a parser.

    An expectation, not a fact: live verification checks it against the running app.
    `source_url` points at the line that declares the control.
    """

    ui_id: NonEmptyStr
    """Stable within an app version, such as "btnExport" or "ctx:clip:lock-clip"."""
    label: NonEmptyStr
    """The control's short name, as its accessible name starts."""
    element_type: ElementType
    area: NonEmptyStr
    description: NonEmptyStr | None = None
    """Tooltip or hint text, when it says more than the label."""
    menu_path: Annotated[list[NonEmptyStr], Field(min_length=1)] | None = None
    """How to reach it when it is not on screen, such as ["Right-click a clip", "Lock clip"]."""
    shortcut: NonEmptyStr | None = None
    expected_selector: NonEmptyStr | None = None
    """CSS selector; `{name}` placeholders are filled from the adapter's defaults."""
    docs_ref: HttpUrl | None = None
    destructive: bool = False
    confidence: Annotated[float, Field(ge=0, le=1)]
    source: NonEmptyStr
    """Which parser found it."""


class NavNode(_Model):
    title: NonEmptyStr
    url: HttpUrl | None = None
    children: list["NavNode"] = Field(default_factory=list)


class Manifest(_Model):
    app: NonEmptyStr
    domains: Annotated[list[NonEmptyStr], Field(min_length=1)]
    version: NonEmptyStr
    crawl_date: date
    summary: str
    nav_map: list[NavNode]


class ActionMode(StrEnum):
    GUIDE = "guide"
    AUTO = "auto"


class ActionResult(StrEnum):
    SUCCESS = "success"
    MISMATCH = "mismatch"  # the expected menu or dialog did not appear
    BLOCKED = "blocked"  # stopped by a safety rule
    CANCELLED = "cancelled"  # stopped by the user or the kill switch
    ERROR = "error"


class ActionLog(_Model):
    ts: AwareDatetime
    app: NonEmptyStr
    task: NonEmptyStr
    step: Annotated[int, Field(ge=0)]
    mode: ActionMode
    target: NonEmptyStr
    result: ActionResult
    confirmed_by_user: bool
