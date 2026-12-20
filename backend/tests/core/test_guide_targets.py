"""What a step points at: buttons behind shortcuts, named controls, routes, no ids."""

import pytest
from test_answer import ScriptedChat
from test_guide import entry, guide_engine, reply, step

from doclens.core.guide.candidates import candidates
from doclens.core.guide.plan import GuideEngine, make_step
from doclens.core.guide.targets import AppHints, Reach, Targets


def key(ui_id, label, shortcut, **extra):
    path = ["Keyboard shortcuts", "Editing"]
    return entry(ui_id, label, shortcut=shortcut, element_type="shortcut", menu_path=path, **extra)


MARKS = key("key:io", "Set the timeline In / Out marks", "I / O")
CUT = key("key:transcript:del", "Cut the selected words", "Del")
DELETE_KEY = key("key:editing:del", "Delete selected clip(s)", "Del")
DISABLE = key("key:editing:e", "Disable selected clip(s)", "⇧+E")
MARK_IN = entry("btnMarkIn", "I", selector="#in", shortcut="I", description="Mark In (I)")
MARK_OUT = entry("btnMarkOut", "O", selector="#out", shortcut="O", description="Mark Out (O)")
DELETE = entry(
    "btnDelete", "Delete", selector="#del", shortcut="Del", description="Delete selected"
)
SETTINGS = entry("btnSettings", "Settings", selector="#settings")
EXPORT = entry("btnExport", "⬇ Export", selector="#export")
START = entry("btnStartExport", "Export", selector="#start", menu_path=["Export", "Export"])
RANGE = entry("exportRangeSel", "Range", selector="#range", menu_path=["Export", "Range"])
SOLO = entry("track:solo", "S", selector=".s", description="Solo track (mute all others)")
SIZE = entry("track-size:m", "M", selector=".m", description="Medium tracks")
CLIP = entry("timeline:clip", "Clip", selector=".clip", element_type="other")
OPEN_EXPORT = Reach("Export", "#export", done="#dialog", ui_id="btnExport")
HINTS = AppHints(reach={"Export": (OPEN_EXPORT,)}, things={"clip": "timeline:clip"})
ALL = [MARKS, CUT, DELETE_KEY, DISABLE, MARK_IN, MARK_OUT, DELETE, SETTINGS, EXPORT, START]
ALL += [RANGE, SOLO, SIZE, CLIP]
TARGETS = Targets(ALL, {}, HINTS)


def shown(instruction, chosen=None):
    found = TARGETS.resolve(chosen, instruction)
    return found.ui_id if found else None


def test_a_shortcut_with_a_button_becomes_the_button():
    assert shown("Press **Del**.", DELETE_KEY) == "btnDelete"
    assert shown("Press **I** to set the in point.", MARKS) == "btnMarkIn"
    assert shown("Press **O** to set the out point.", MARKS) == "btnMarkOut"


def test_a_shortcut_stays_when_no_single_button_fits():
    assert shown("Set both marks with **I** and **O**.", MARKS) == "key:io"
    assert shown("Press **⇧+E**.", DISABLE) == "key:editing:e"
    jump = key("key:jump", "Jump to start / end", "Home / End")
    home = entry("btnHome", "⏮", selector="#h", shortcut="Home", description="Go to start (Home)")
    end = entry("btnEnd", "⏭", selector="#e", shortcut="End", description="Go to end (End)")
    ends = Targets([jump, home, end])
    assert ends.resolve(jump, "Press **Jump to start / end**").ui_id == "key:jump"
    assert ends.resolve(jump, "Press **Home**").ui_id == "btnHome"
    # The same key means something else in the transcript.
    assert shown("Press **Del**.", CUT) == "key:transcript:del"


@pytest.mark.parametrize(
    ("instruction", "expected"),
    [
        ("Click **Settings** (cog) in the top bar", "btnSettings"),
        ("Open the **Export** dialog", None),  # two controls are called Export
        ("Press **M** to add a marker", None),  # never by one letter
        ("**Settings** are kept between sessions", None),  # not an action
        ("Select the clip you want", "timeline:clip"),
        ("Select the **title** clip", None),  # it names something unknown
        ("Drag the clip from the bin to the timeline", None),
        ("Wait for the render", None),
    ],
)
def test_a_step_without_a_control_gets_the_one_it_names(instruction, expected):
    assert shown(instruction) == expected


def test_ids_never_reach_the_reader():
    clean = TARGETS.without_ids
    assert clean("Click **Export** (btnExport) [1].") == "Click **Export** [1]."
    assert clean("Choose the **exportRangeSel**") == "Choose the **Range**"
    assert clean("Press key:editing:del now") == "Press Del now"
    assert clean("Use myBtnExport or btnExportFrame") == "Use myBtnExport or btnExportFrame"


def test_hidden_controls_carry_the_way_to_them():
    assert make_step(TARGETS, "Set **Range**.", [1], RANGE).reach == [OPEN_EXPORT]
    assert make_step(TARGETS, "Click **Settings**.", [1], SETTINGS).reach == []
    # A shortcut's menu path is the help page, not a route.
    help_route = Targets(ALL, {}, AppHints(reach={"Keyboard shortcuts": (OPEN_EXPORT,)}))
    assert help_route.route(DISABLE) == []


# --- candidates -------------------------------------------------------------------


def test_a_wordless_label_is_found_by_its_description():
    tracks = [entry(f"t{n}", "Track", selector=f"#t{n}") for n in range(5)]
    chosen = candidates([*tracks, SOLO], "How do I solo a track?", [], limit=3)
    assert chosen[0].ui_id == "track:solo"


def test_a_small_dialog_comes_with_its_button():
    url = entry("btnUrl", "+ URL", selector="#u", description="Download media from a link")
    field = entry("urlInput", "Address", selector="#a", menu_path=["Import", "Address"])
    go = entry("btnGo", "Fetch", selector="#g", menu_path=["Import", "Fetch"])
    hints = AppHints(reach={"Import": (Reach("+ URL", "#u", ui_id="btnUrl"),)})
    question = "How do I download a video from a link?"
    entries = [url, field, go, EXPORT]
    assert [e.ui_id for e in candidates(entries, question, [])] == ["btnUrl"]
    with_dialog = candidates(entries, question, [], opener=hints.opener)
    assert [e.ui_id for e in with_dialog] == ["btnUrl", "urlInput", "btnGo"]


# --- the engine's checks --------------------------------------------------------------


def test_a_controls_own_label_needs_no_excerpt():
    ok = reply("Click **✂ Split** [1].", [1], [step("Click **✂ Split** [1].", "btnSplit")])
    guide = guide_engine(ScriptedChat(ok)).guide("fablecut", "How do I split a clip?")
    assert guide.tries == 1 and guide.grounded
    made_up = reply("Click **Split lock** [1].", [1], [step("Click **Split** [1].", "btnSplit")])
    guide = guide_engine(ScriptedChat(made_up, made_up)).guide("fablecut", "How do I split a clip?")
    assert guide.unsupported == ["Split lock"]


def test_an_id_used_as_a_name_keeps_its_cursor():
    said = reply("Press **S** [1].", [1], [step("Click **btnSplit** [1].", "btnSplit")])
    guide = guide_engine(ScriptedChat(said)).guide("fablecut", "How do I split a clip?")
    assert guide.tries == 1
    assert guide.steps[0].instruction == "Click **✂ Split** [1]." and guide.steps[0].selector
    assert isinstance(guide_engine(ScriptedChat()), GuideEngine)
