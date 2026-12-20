"""The hand-written routes must match the registry built from a real clone."""

import os
from pathlib import Path

import pytest

from doclens.apps.fablecut.reach import HINTS
from doclens.apps.fablecut.registry import registry_for, selector_defaults
from doclens.core.guide.targets import Targets

pytestmark = pytest.mark.skipif(
    not os.environ.get("FABLECUT_REPO"), reason="needs a FableCut clone"
)


@pytest.fixture(scope="module")
def entries():
    return registry_for(Path(os.environ["FABLECUT_REPO"])).entries


def test_routes_and_things_name_real_controls(entries):
    by_id = {e.ui_id: e for e in entries}
    heads = {e.menu_path[0] for e in entries if e.menu_path} | set(by_id)
    assert set(HINTS.reach) <= heads
    assert set(HINTS.things.values()) <= set(by_id)
    for route in HINTS.reach.values():
        for part in route:
            if part.ui_id:
                assert part.selector == by_id[part.ui_id].expected_selector


def test_shortcuts_find_their_buttons(entries):
    targets = Targets(entries, selector_defaults(), HINTS)
    for key, text, button in (
        ("key:editing:s", "Press **S**", "btnSplit"),
        ("key:editing:g", "Press **G**", "btnNextGap"),
        ("key:editing:g-2", "Press **Shift+G**", "btnCloseGap"),
        ("key:editing:del", "Press **Delete**", "btnDelete"),
        ("key:editing:del-2", "Press **⇧Del**", "btnRippleDelete"),
        ("key:in-out-and-markers:i-o", "Press **I**", "btnMarkIn"),
        ("key:in-out-and-markers:t-2", "Press **⇧T**", "btnTrimIO"),
        ("key:playback:home-end", "Press **Home**", "btnHome"),
        ("key:playback:ctrl-k", "Press **Ctrl/Cmd+K**", "btnSearch"),
        ("key:projects:ctrl-cmd-o", "Press **Ctrl+O**", "btnProjectsDash"),
        ("key:timeline-view-and-tracks:z-2", "Press **Shift+Z**", "btnZoomFit"),
        ("key:timeline-view-and-tracks:n", "Press **N**", "btnSnap"),
        ("key:editing:v-b-r-y-u", "Press **Y**", "edit-tool:slip"),
    ):
        assert targets.resolve(targets.by_id[key], text).ui_id == button, key
    for key in ("key:editing:e", "key:transcript:del", "key:in-out-and-markers:m"):
        assert targets.resolve(targets.by_id[key], "Press it").ui_id == key
