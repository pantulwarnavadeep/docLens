"""FableCut: a browser video editor, learned from a local clone of its repo.

Set FABLECUT_REPO to the clone's root folder (the one holding package.json).
"""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from doclens.apps.fablecut import explore as _explore
from doclens.apps.fablecut import fields as _fields
from doclens.apps.fablecut import reach as _reach
from doclens.apps.fablecut import registry as _registry
from doclens.apps.fablecut import states as _states
from doclens.apps.fablecut.areas import AREA_RULES_VERSION, classify_area
from doclens.apps.fablecut.server import running
from doclens.apps.fablecut.sources import APP, load_pages
from doclens.core.evals.tags_live import Target
from doclens.core.guide.targets import AppHints
from doclens.core.registry import Registry
from doclens.core.schemas import UIEntry
from doclens.core.storage.pages import Page
from doclens.core.uigraph.model import Control
from doclens.core.uigraph.policy import Policy


@dataclass(frozen=True)
class Exploring:
    """How to explore the app by itself, on a scratch project."""

    policy: Policy
    prepared: str
    """The screen of `RegistrySource.screens` to start from."""
    project: Callable[[str], str]
    """The open project as text, given the app's URL. Must not change while exploring."""
    areas: tuple[tuple[str, str], ...]
    """(name, CSS) of the main parts of the window, for the report."""


@dataclass(frozen=True)
class RegistrySource:
    """How to build an app's expected-UI registry and check it live."""

    build: Callable[[Path], Registry]
    docs: Callable[[Path], tuple[str, list[tuple[str, str]]]]
    """(what the docs are, [(url, markdown)]) for the coverage report."""
    defaults: Callable[[], dict[str, str]]
    """Values for `{name}` placeholders in selectors and labels."""
    skip: Callable[[UIEntry], str | None]
    serve: Callable[[Path, Path, int], AbstractContextManager[str]]
    """Run the app from the repo with a test data folder on a port; yields its URL."""
    ready_selector: str
    default_port: int
    hints: AppHints
    """How to get to controls that are not on screen."""
    make_media: Callable[[Path], list[Path]]
    """Test media, written to a folder."""
    screens: Callable[[Any, list[Path]], Iterator[str]]
    """Walk a scratch project through its screens, for checking the UI map."""
    secret: str
    """Part of every name `screens` gives: user text that must not be in a map."""
    kept_marks: tuple[str, ...] = ()
    """Ids and data attributes the extension's `ui` entry for this app relies on."""
    tag_targets: tuple[Target, ...] = ()
    """Controls to tag in the DevTools panel, for checking that tags last."""
    tag_state: str = ""
    """The screen of `screens` that has them all."""
    exploring: Exploring | None = None
    describe: Callable[[Control], str | None] | None = None
    """More about a control than its name says, such as the project value it sets."""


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
    registry: RegistrySource | None = None


FABLECUT = LocalApp(
    app=APP,
    repo_env="FABLECUT_REPO",
    load_pages=load_pages,
    classify=classify_area,
    rules_version=f"areas-{AREA_RULES_VERSION}",
    registry=RegistrySource(
        build=_registry.registry_for,
        docs=_registry.coverage_docs,
        defaults=_registry.selector_defaults,
        skip=_registry.live_skip,
        serve=running,
        ready_selector="#timelinePanel",
        default_port=7787,
        hints=_reach.HINTS,
        make_media=_states.make_media,
        screens=_states.screens,
        secret=_states.SECRET,
        kept_marks=_states.KEPT_MARKS,
        tag_targets=_states.TAG_TARGETS,
        tag_state=_states.TAG_STATE,
        exploring=Exploring(
            policy=_explore.POLICY,
            prepared=_explore.PREPARED,
            project=_explore.project_of,
            areas=_explore.AREAS,
        ),
        describe=_fields.value_of,
    ),
)
