"""Walk a scratch FableCut project through its screens, to check the UI map in each.

Only for a test server with its own data folder. It imports made-up media and opens
menus, tabs and dialogs; it never starts an export, deletes or restores anything.
Every name it gives holds SECRET, so a map that leaks the user's text is caught.
"""

import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from doclens.core.evals.tags_live import Target

SECRET = "zqsecret"
KEPT_MARKS = (
    *("timelinePanel", "ruler", "preview", "tcCurrent", "tracksContent", "btnSequences"),
    *("data-id", "data-media-id", "data-track", "data-strip", "data-k"),
)
"""Named in extension/lib/apps.ts. If FableCut renames one of these, that file must follow."""
_PANEL = '#sideTabs button[data-side="{}"]'
_DIALOGS = {
    "Import from URL": "#btnImportUrl",
    "Export dialog": "#btnExport",
    "Projects": "#btnProjectsDash",
    "Settings": "#btnSettings",
    "Keyboard shortcuts": "#btnHelp",
    "Command search": "#btnSearch",
}


def make_media(folder: Path) -> list[Path]:
    """A short video with sound, a sound file and a picture. Needs ffmpeg."""
    folder.mkdir(parents=True, exist_ok=True)
    # One name is a single word, the hardest kind to tell from the app's own text.
    video, audio, image = (folder / f"{SECRET}{n}" for n in ("-video.mp4", "tone.wav", "-pic.png"))
    picture, tone = "testsrc=size=320x180:rate=30:duration=3", "sine=frequency=440:duration=3"
    sound = ["-f", "lavfi", "-i", tone]
    for command in (
        ["-f", "lavfi", "-i", picture, *sound, "-pix_fmt", "yuv420p", "-shortest", str(video)],
        [*sound, str(audio)],
        ["-f", "lavfi", "-i", picture, "-frames:v", "1", str(image)],
    ):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *command], check=True, timeout=60)
    return [video, audio, image]


def screens(page: Any, media: list[Path]) -> Iterator[str]:
    """Put the app in one state after another, yielding each one's name when it is ready."""
    wait = lambda ms=400: page.wait_for_timeout(ms)  # noqa: E731
    click = lambda css, **how: page.click(css, timeout=4000, **how)  # noqa: E731

    def close() -> None:
        page.keyboard.press("Escape")
        wait(250)

    yield "Empty project"
    page.set_input_files("#fileInput", [str(m) for m in media])
    page.wait_for_function(
        "n => document.querySelectorAll('.bin-item[data-media-id]').length >= n",
        arg=len(media),
        timeout=20000,
    )
    wait(800)
    yield "Media imported"
    for n in range(len(media)):
        click("#btnEnd")  # one after another, so no clip covers the next
        # With a mouse this button is hidden (people drag instead), but it works.
        page.locator(".bin-item[data-media-id] .bin-add").nth(n).dispatch_event("click")
        wait()
    click("#btnEnd")
    click("#btnTitle")
    wait()
    for kind in ("video", "image", "audio", "text"):
        clip = page.locator(f".clip.c-{kind}").first
        clip.scroll_into_view_if_needed()
        clip.click(timeout=4000)
        wait()
        click(_PANEL.format("inspector"))
        wait()
        yield f"Inspector, {kind} clip"
    # The clip's name is the user's: from here on it is on the timeline too.
    name = page.locator("#inspector input[type=text]").first
    name.fill(f"{SECRET} title")
    name.press("Enter")
    wait()
    click(".clip.c-video", position=_CORNER)
    for panel in ("mixer", "color", "transcript"):
        click(_PANEL.format(panel))
        wait()
        yield f"{panel.capitalize()} panel"
    click(_PANEL.format("inspector"))
    for group in ("audio", "graphics"):
        click(f'#binTabs button[data-group="{group}"]')
        wait(700)
        yield f"Media bin, {group}"
    click('#binTabs button[data-tab="project"]')
    page.locator("#wsSwitch button").nth(1).click(timeout=4000)
    wait()
    yield "Color workspace"
    page.locator("#wsSwitch button").nth(0).click(timeout=4000)
    wait()
    for name_, css, how in (
        ("Clip menu", ".clip[data-id]", {"button": "right"}),
        ("Track menu", '.track-head[data-track="V1"]', {"button": "right", "position": _CORNER}),
        ("Media menu", ".bin-item[data-media-id]", {"button": "right"}),
        ("Sequence menu", "#btnSequences", {}),
        ("Format list", "#monitorPanel select", {}),
    ):
        click(css, **how)
        wait()
        yield name_
        close()
    for name_, css in _DIALOGS.items():
        click(css)
        wait(600)
        yield name_
        close()
    for width, height in ((1200, 800), (1090, 800), (690, 800)):
        page.set_viewport_size({"width": width, "height": height})
        wait(700)
        yield f"Window {width} px wide"


TAG_TARGETS = (
    Target("Import media", "#btnImport"),
    Target("Split at the playhead", "#btnSplit"),
    Target("Export", "#btnExport"),
    Target("Time ruler", "#ruler"),
    Target("Preview picture", "#preview"),
    Target("Lock track V1", '.track-head[data-track="V1"] .track-lock'),
    Target("Color panel", '#sideTabs button[data-side="color"]'),
    Target("My video clip", ".clip.c-video"),
    Target("Start the export", "#btnStartExport", opener="#btnExport"),
)
"""Of every sort: header, toolbar, canvas, one of several alike, the user's own clip, and a
button in a dialog. Picking must not press them; only the dialog's opener is clicked."""
TAG_STATE = "Inspector, video clip"
"""The screen of `screens` in which all of them are there."""


_CORNER = {"x": 4, "y": 4}
