"""How to get to FableCut controls that are not on screen yet.

Keys are the first part of a control's menu path in the registry. Selectors were
checked by hand against FableCut v1.24.0: overlays carry `hidden` while closed, the
open side tab is `.on`, and selected clips are `.selected`.
"""

from doclens.core.guide.targets import AppHints, Reach

_CLIP = ".clip[data-id]"
_ADD_A_CLIP = "Add a clip to the timeline first"


def _opens(ui_id: str, label: str, overlay: str) -> Reach:
    return Reach(label, f"#{ui_id}", done=f"#{overlay}:not(.hidden)", ui_id=ui_id)


def _menu(label: str, selector: str, missing: str | None = None) -> tuple[Reach, ...]:
    return (Reach(label, selector, "right-click", missing=missing),)


_SELECT_CLIP = Reach("a clip", _CLIP, done=".clip.selected", missing=_ADD_A_CLIP)
_EXPORT = (
    # With nothing on the timeline, Export does not open its dialog.
    Reach("a clip", done=_CLIP, missing=f"{_ADD_A_CLIP}: an empty timeline has nothing to export"),
    _opens("btnExport", "Export", "exportSetup"),
)


def _media_group(name: str, label: str) -> Reach:
    tab = f'#binTabs button[data-group="{name}"]'
    return Reach(label, tab, done=f"{tab}.on", ui_id=f"group:{name}")


_AUDIO = _media_group("audio", "Audio")
_GRAPHICS = _media_group("graphics", "Graphics")

HINTS = AppHints(
    reach={
        "Export": _EXPORT,
        "Export queue": (*_EXPORT, _opens("btnOpenQueue", "Queue", "exportQueue")),
        "Import from URL": (_opens("btnImportUrl", "+ URL", "importUrlOverlay"),),
        "Projects": (_opens("btnProjectsDash", "Projects", "projectsOverlay"),),
        "Settings": (_opens("btnSettings", "Settings", "settingsOverlay"),),
        "Keyboard shortcuts": (_opens("btnHelp", "?", "helpOverlay"),),
        "cmdkOverlay": (_opens("btnSearch", "Search", "cmdkOverlay"),),
        "Inspector": (
            _SELECT_CLIP,
            Reach(
                "Inspector",
                '#sideTabs button[data-side="inspector"]',
                done='#sideTabs button[data-side="inspector"].on',
                ui_id="side:inspector",
            ),
        ),
        "Right-click a clip": _menu("a clip", _CLIP, _ADD_A_CLIP),
        "Right-click an empty track header": _menu("an empty track header", ".track-head"),
        "Right-click a media item in the Project bin": _menu(
            "a media item", ".bin-item[data-media-id]", "Import some media first"
        ),
        "Right-click a composition in the bin": _menu(
            "a composition", ".comp-item[data-comp-id]", "Make a composition first"
        ),
        "Right-click the Project tab": _menu(
            "the Project tab", '#binTabs button[data-tab="project"]'
        ),
        "timeline:clip": (Reach("a clip", done=_CLIP, missing=_ADD_A_CLIP),),
        # Media tabs that show only inside their group.
        **{f"tab:{name}": (_AUDIO,) for name in ("music", "sfx")},
        **{f"tab:{name}": (_GRAPHICS,) for name in ("elements", "svg", "shapes", "templates")},
        # The dialogs themselves.
        "exportSetup": _EXPORT,
        "importUrlOverlay": (_opens("btnImportUrl", "+ URL", "importUrlOverlay"),),
        "projectsOverlay": (_opens("btnProjectsDash", "Projects", "projectsOverlay"),),
        "settingsOverlay": (_opens("btnSettings", "Settings", "settingsOverlay"),),
        "helpOverlay": (_opens("btnHelp", "?", "helpOverlay"),),
    },
    things={
        "clip": "timeline:clip",
        "clips": "timeline:clip",
        "playhead": "timeline:playhead",
    },
)
