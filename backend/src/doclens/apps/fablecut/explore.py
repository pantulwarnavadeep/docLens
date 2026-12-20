"""What may be pressed while FableCut is explored, checked by hand against v1.24.0.

Each opener was looked up in app.js: its click handler only shows something. Controls that
add, change, remove or send are not here, so they are seen but never pressed.
"""

import json
import re
from typing import Any

import httpx

from doclens.core.uigraph.policy import Opener, Policy

_MENU_ITEMS = ".ctx-item"
_SIDE = "#sideTabs button"

POLICY = Policy(
    allow=(
        # The bar at the top.
        Opener("#btnProjectsDash", "opens the Projects dialog"),
        Opener("#wsSwitch button", "switches the workspace", again=True),
        Opener("#btnSearch", "opens the command search"),
        Opener("#btnSettings", "opens the Settings dialog"),
        Opener("#btnHelp", "opens the keyboard shortcuts"),
        Opener("#btnExport", "opens the Export dialog; only its own Export button starts one"),
        # Projects dialog: the second list, and the form for a new one (Create stays alone).
        Opener("[data-pj-view]", "switches the list of projects"),
        Opener("#pjNewBtn", "opens the form for a new project"),
        # Export dialog.
        Opener("#btnOpenQueue", "shows the export queue"),
        Opener("#dlvSaveBtn", "opens the field for a preset's name"),
        Opener("#engineFast, #engineRealtime", "shows the engine's settings"),
        # Media bin.
        Opener("#btnImportUrl", "opens the Import from URL dialog"),
        Opener("#binTabs button, #binSubTabs button", "switches the media bin"),
        Opener("#binViewBtn", "switches between tiles and a list"),
        Opener(
            '#binTabs [data-tab="project"]', "opens the Project tab's menu", None, "right-click"
        ),
        Opener(".bin-item[data-media-id]", "opens the media menu", None, "right-click"),
        Opener(
            _MENU_ITEMS,
            "opens a small window",
            r"^(Media info…|Find timeline instances|Relink|Tags…|New collection…"
            r"|New sequence…|Highlights…|Rename .*…)",
        ),
        # Monitor.
        Opener("#monitorModeGroup button", "switches between Source and Program"),
        # Panel at the right.
        Opener(_SIDE, "switches the side panel", again=True),
        Opener("[data-style-open], [data-media-open]", "opens a list to choose from", again=True),
        # Timeline.
        Opener("#btnSequences", "opens the sequence menu"),
        Opener("#btnSnapMenu", "opens the snapping options"),
        Opener("#btnMarkers", "opens the list of markers"),
        Opener(".clip[data-id]", "selects a clip"),
        Opener(".clip[data-id]", "opens the clip menu", None, "right-click"),
        Opener(".track-head", "opens the track menu", None, "right-click"),
    ),
    deny=(
        "#btnStartExport, #btnBatchExport, #btnQueueExport, #btnQueueStart, #btnQueueClear",
        "#btnDelete, #btnRippleDelete, #btnLift, #btnExtract",
        "#btnDoImportUrl, #btnImport, input[type=file], label[for=pjImportFile]",
        "#dlvSaveOk, #dlvDeleteBtn, #btnLayoutReset",
        "[data-pj-act], [data-pj-tpldel]",
        ".lib-add, .bin-add, .bin-folder-add, #btnTitle, #btnAdjust, #btnAddV, #btnAddA",
    ),
    writes=(
        # Asks the server about files; stores at most what it found out about them.
        ("POST", r"/api/media-info"),
        ("POST", r"/api/proxy/status"),
        # The editor's own saving and its picture of the project. The project is compared
        # after every press, so a save that changes something ends the run.
        ("PUT", r"/api/project"),
        ("PUT", r"/api/projects/thumb"),
    ),
)

AREAS = (
    ("Menu bar", ".topbar"),
    ("Media bin", ".panel.bin"),
    ("Monitor", "#monitorPanel, #scopesPanel"),
    ("Side panel (Inspector, Mixer, Color, Transcript)", ".panel.inspector"),
    ("Timeline", "#timelinePanel"),
    ("Export flow", "#exportSetup, #exportQueue, #exportOverlay"),
    ("Other dialogs", ".overlay:not(#exportSetup):not(#exportQueue):not(#exportOverlay)"),
    ("Menus and small windows", ".ctx-menu, .style-menu"),
)
"""The main parts of the window, for the report. The first that holds a control counts."""

PREPARED = "Inspector, text clip"
"""The screen of `states.screens` after which there are a video, picture, sound and title on
the timeline and nothing else was done."""

_BOOKKEEPING = re.compile(r"^(revision|modified|updated|saved|opened)(At)?$", re.IGNORECASE)


def project_of(url: str) -> str:
    """The open project as text, without what changes on every save."""
    response = httpx.get(f"{url}api/project", timeout=10)
    response.raise_for_status()
    return comparable(response.json())


def comparable(project: dict[str, Any]) -> str:
    """FableCut gives linked clips a new random `linkGroup` whenever it loads a project, so
    these are numbered in order: which clips are linked together still counts."""
    groups: dict[str, int] = {}

    def strip(value: Any, key: str = "") -> Any:
        if isinstance(value, dict):
            return {k: strip(v, k) for k, v in value.items() if not _BOOKKEEPING.match(k)}
        if isinstance(value, list):
            return [strip(v) for v in value]
        if key == "linkGroup" and value:
            return groups.setdefault(value, len(groups) + 1)
        return value

    return json.dumps(strip(project), sort_keys=True)
