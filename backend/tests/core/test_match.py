"""Joining docs and graph into one catalogue, and finding a chosen control on the page."""

from test_answer import SOURCES, FakeRetriever, ScriptedChat
from test_guide import entry, reply, step
from test_uigraph import saved

from doclens.core.guide.candidates import candidates
from doclens.core.guide.catalog import Catalog
from doclens.core.guide.match import Page, PageControl, PageTag, match, tagged, tags_for
from doclens.core.guide.plan import GUIDE_RULES, GuideEngine
from doclens.core.uigraph.model import Control, Screen, Step, UiGraph

ENTRIES = [
    entry("btnExport", "Export", selector="#btnExport"),
    entry("dlvFormat", "Format", selector="#format", area="export", description="File type"),
    entry("ctx:clip:unlink", "Unlink", menu_path=["Right-click a clip", "Unlink"]),
    entry("later", "Only in the docs", selector="#later"),
]


def control(name, role="button", options=(), **more):
    return Control(
        saved={**saved(name), "role": role, "kind": "control", **more}, options=tuple(options)
    )


def ui_graph():
    """start -export-> dialog, and start -right-click clip-> menu."""
    controls = {
        "export": control("Export"),
        "clip": control("Video clip", userContent=True),
        "format": control("Format", "combobox", ["MP4", "MOV"]),
        "wipe": control("Delete render files", parentPath=["Export", "Files"], title="For good"),
        "unlink": control("Unlink"),
        "unlink2": control("Unlink", parentPath=["Tracks"]),
        "row": control("… 4 KB"),
        "echo": control("Export", "option"),
    }
    screens = {
        "start": {"export", "clip", "unlink2"},
        "dialog": {"format", "wipe", "row", "echo"},
        "menu": {"export", "clip", "unlink2", "unlink"},
    }
    return UiGraph(
        app="fablecut",
        version="1.24.0",
        start="start",
        controls=controls,
        screens={k: Screen(name=k, controls=frozenset(v)) for k, v in screens.items()},
        steps=[
            Step(start="start", action="click", control="export", end="dialog"),
            Step(start="start", action="right-click", control="clip", end="menu"),
        ],
        known={"btnExport": ("export",), "dlvFormat": ("format",)},
    )


def catalog(embed=None, describe=None):
    return Catalog(ENTRIES, {}, ui_graph(), embed, describe)


def sets_value(control):
    """As FableCut's adapter does for Inspector fields: the value a control sets."""
    return f'sets the clip value "{control.label.lower()}"' if control.label != "Export" else None


def page(*keys, tags=(), share=False, extra=(), disabled=()):
    controls = ui_graph().controls
    here = [
        PageControl(
            key=k,
            role=controls[k].saved["role"],
            name=controls[k].label,
            disabled=k in disabled,
        )
        for k in keys
    ]
    return Page(version="1.24.0", controls=[*here, *extra], tags=list(tags), share=share)


# --- the catalogue --------------------------------------------------------------


def test_registry_entries_get_the_keys_of_the_graph():
    c = catalog()
    assert c.keys["btnExport"] == ("export",)
    # A menu item has no selector: the one behind a clip is meant, not its namesake.
    assert c.keys["ctx:clip:unlink"] == ("unlink",)
    assert "later" not in c.keys


def test_lists_say_what_they_offer():
    by_id = {e.ui_id: e for e in catalog().entries}
    assert by_id["dlvFormat"].description == "File type; offers: MP4, MOV"
    assert [e.ui_id for e in candidates(list(by_id.values()), "How do I make a MOV?", [])] == [
        "dlvFormat"
    ]


def test_controls_the_docs_do_not_list_come_from_the_graph():
    made = {e.ui_id: e for e in catalog().entries if e.source == "uigraph"}
    # Not the file row, whose name was cut out, nor the search result.
    assert set(made) == {"ui:clip", "ui:unlink2", "ui:wipe"}
    wipe = made["ui:wipe"]
    assert wipe.destructive and not made["ui:clip"].destructive
    assert wipe.menu_path == ["Export", "Delete render files"] and wipe.area == "files"
    assert wipe.description == "For good"


def test_the_app_can_say_what_value_a_control_sets():
    by_id = {e.ui_id: e for e in catalog(describe=sets_value).entries}
    # Before the options: the Controls list cuts long descriptions.
    assert (
        by_id["dlvFormat"].description
        == 'File type; sets the clip value "format"; offers: MP4, MOV'
    )
    assert by_id["ui:wipe"].description == 'For good; sets the clip value "delete render files"'
    assert by_id["btnExport"].description is None


def test_fablecuts_inspector_fields_name_their_value():
    from doclens.apps.fablecut.fields import value_of

    speed = control("Speed", "slider")
    speed.saved["locators"] = [{"by": "css", "value": 'input[data-k="speed"]', "matches": 1}]
    assert value_of(speed) == 'sets the clip value "speed"'
    assert value_of(control("Export")) is None


def test_without_a_graph_only_the_docs_count():
    c = Catalog(ENTRIES)
    assert c.entries == ENTRIES and c.keys == {}
    assert match(c, "btnExport", page("export")) is None


def test_meaning_finds_what_words_do_not():
    def embed(texts):
        return [[1.0, 0.0] if "Unlink" in t or "apart" in t else [0.0, 1.0] for t in texts]

    c = catalog(embed)
    question = "How do I take sound and picture apart?"
    assert candidates(c.entries, question, []) == []
    found = candidates(c.entries, question, [], limit=2, near=c.nearness(question))
    assert {e.label for e in found} == {"Unlink"}


# --- on the page ------------------------------------------------------------------


def test_a_control_on_the_page_is_matched_by_key():
    found = match(catalog(), "btnExport", page("export", "clip"))
    assert (found.by, found.on_screen, found.keys, found.route) == ("page", True, ("export",), ())


def test_of_several_kinds_on_the_page_the_one_the_step_names_is_meant():
    graph = ui_graph()
    graph.controls["title"] = control("Title clip", userContent=True)
    graph.known["timeline:clip"] = ("clip", "title")
    clips = Catalog([*ENTRIES, entry("timeline:clip", "Clip", selector=".clip")], {}, graph)
    at = page("export", "clip", extra=[PageControl(key="title", role="button", name="Title")])
    keys = lambda said: match(clips, "timeline:clip", at, said).keys  # noqa: E731
    assert keys("Click the title clip on the timeline.") == ("title",)
    assert keys("Click the video clip.") == ("clip",)
    assert keys("Click a clip.") == ("clip", "title")  # it names none of them apart


def test_one_that_is_not_on_the_page_gets_the_way_to_it():
    found = match(catalog(), "ctx:clip:unlink", page("export", "clip"))
    assert (found.by, found.on_screen) == ("graph", False)
    assert [(h.action, h.label) for h in found.route] == [("right-click", "Video clip")]
    assert match(catalog(), "later", page("export")) is None


def test_what_the_user_must_make_first_is_said():
    # No clip on the timeline: no way from here, but the way from the app's first screen
    # starts at one.
    found = match(catalog(), "ctx:clip:unlink", page("export"))
    assert (found.on_screen, found.needs) == (False, "Video clip")
    assert [(h.action, h.label) for h in found.route] == [("right-click", "Video clip")]
    # Not when what the way lacks is the app's own: then nothing is known.
    graph = ui_graph()
    graph.controls["clip"] = control("Video clip")
    assert match(Catalog(ENTRIES, {}, graph), "ctx:clip:unlink", page("export")) is None


def test_of_two_ways_the_one_spoken_of_is_taken():
    graph = ui_graph()
    graph.controls |= {
        "audio": control("Audio clip", userContent=True),
        "speed": control("Speed", "slider"),
    }
    graph.screens["start"] = Screen(name="start", controls=frozenset({"audio", "clip"}))
    graph.screens["inspector"] = Screen(
        name="inspector", controls=frozenset({"audio", "clip", "speed"})
    )
    graph.steps += [
        Step(start="start", action="click", control=c, end="inspector") for c in ("audio", "clip")
    ]
    c = Catalog(ENTRIES, {}, graph)
    here = page("clip", extra=[PageControl(key="audio", role="clickable", name="Audio clip")])

    def first(said):
        return match(c, "ui:speed", here, said).route[0].label

    assert first("How do I slow down a video clip?") == "Video clip"
    assert first("Make this audio slower") == "Audio clip"


def test_only_what_is_meant_is_joined_by_name():
    graph = ui_graph()
    graph.controls["unlink"] = control("Unlink", "textbox")  # a field, not a menu item
    graph.controls["format"] = control("Length", "slider", parentPath=["Inspector", "Audio"])
    inspector = dict(menu_path=["Inspector", "Template", "Length"], element_type="other")
    entries = [*ENTRIES, entry("insp:template:length", "Length", **inspector)]
    keys = Catalog(entries, {}, graph).keys
    assert "ctx:clip:unlink" not in keys
    assert "insp:template:length" not in keys  # the length of something else


def test_a_tag_wins_and_shows_the_way_too():
    tag = PageTag(id="t1", label="File type", key="format", open=False)
    found = tagged(catalog(), tag, page("export"))
    assert (found.by, found.tag, found.on_screen) == ("tag", "t1", False)
    assert [h.label for h in found.route] == ["Export"]


def test_which_step_a_tag_belongs_to():
    c, here = catalog(), page("export", "format")
    steps = [
        ("Click **Export**.", match(c, "btnExport", here)),
        ("Choose the file type.", None),
    ]

    def step_of(**about):
        tag = PageTag(id="t", **about)
        return next(iter(tags_for("How do I make a MOV?", steps, [tag])), None)

    assert step_of(label="My button", key="export") == 0  # it is that control
    assert step_of(label="File type", key="format") == 1  # the step says its name
    assert step_of(label="Type of audio file", key="format") is None
    assert step_of(label="x", task="Make a MOV", key="format") is None  # which of the two?
    only = tags_for("How do I make a MOV?", steps[1:], [PageTag(id="t", label="x", task="MOV")])
    assert only == {}  # one word of a question is too little
    tag = PageTag(id="t", label="x", task="make a MOV file")
    assert tags_for("How do I make a MOV file?", steps[1:], [tag]) == {0: tag}


# --- in the engine, and what a model gets to see -------------------------------------

ANSWER = reply("Press **Export** [1].", [1], [step("Press **Export** [1].", "btnExport")])


def ask(at, private=False):
    chat = ScriptedChat(ANSWER, ANSWER)
    engine = GuideEngine(
        FakeRetriever(SOURCES),
        chat,
        "FableCut",
        ENTRIES,
        catalog=catalog(),
        private=private,
    )
    guide = engine.guide("fablecut", "How do I export?", page=at)
    return guide, "\n".join(m.content for m in chat.calls[0])


LIVE = PageControl(key="zz9", role="button", name="Export to Mars")
TAG = PageTag(id="t1", label="Big blue one", key="export", open=True)


def test_a_cloud_model_is_told_nothing_about_the_page_unless_shared():
    bare = ask(None)[1]
    at = page("export", tags=[TAG], extra=[LIVE])
    guide, prompt = ask(at)
    assert prompt == bare
    assert guide.steps[0].match.tag == "t1"  # it is used all the same, on this computer


def test_sharing_or_a_local_model_shows_the_page():
    at = dict(tags=[TAG], extra=[LIVE], disabled=["export"])
    for prompt in (ask(page("export", share=True, **at))[1], ask(page("export", **at), True)[1]):
        assert 'on screen, disabled; the user calls it "Big blue one"' in prompt
        assert "page:zz9 | Export to Mars" in prompt


def test_a_control_only_the_page_has_can_be_chosen():
    chat = ScriptedChat(
        reply("Press **Export** [1].", [1], [step("Press **Export** to Mars [1].", "page:zz9")])
    )
    engine = GuideEngine(
        FakeRetriever(SOURCES), chat, "FableCut", ENTRIES, catalog=catalog(), private=True
    )
    guide = engine.guide("fablecut", "How do I export?", page=page("export", extra=[LIVE]))
    assert guide.steps[0].match.keys == ("zz9",) and guide.steps[0].match.on_screen


# --- when the model points at nothing ------------------------------------------------


def told(answer, steps=(), question="How do I export?", at=None, describe=sets_value):
    chat = ScriptedChat(reply(answer, [1], list(steps)), reply(answer, [1], list(steps)))
    engine = GuideEngine(
        FakeRetriever(SOURCES),
        chat,
        "FableCut",
        ENTRIES,
        catalog=catalog(describe=describe),
    )
    return engine.guide("fablecut", question, page=at)


def test_steps_are_taken_in_the_window_not_in_project_files():
    assert "Never tell the person to edit a project file or" in GUIDE_RULES


def test_the_one_control_an_answer_speaks_of_is_found_by_code():
    guide = told("Set `props.format` to MOV [1].", at=page("export"))
    (found,) = guide.steps
    assert (found.ui_id, found.origin, found.instruction) == (
        "dlvFormat",
        "page",
        "Use **Format**.",
    )
    assert [h.label for h in found.match.route] == ["Export"]  # with the way there


def test_a_step_that_names_it_gets_it():
    named = step("Choose `props.format` [1].", "none")
    guide = told("Choose it [1].", [step("Open the dialog [1].", "none"), named])
    assert [(s.ui_id, s.origin) for s in guide.steps] == [(None, "docs"), ("dlvFormat", "page")]


def test_the_question_counts_when_the_answer_names_nothing():
    guide = told("It is in the dialog [1].", question="Where is Format?")
    assert [s.ui_id for s in guide.steps] == ["dlvFormat"]


def test_only_when_exactly_one_fits():
    # Two controls are called Unlink; a clip is the user's own; deleting is never guessed.
    for question in ("Where is Unlink?", "Where is the video clip?", "Delete render files?"):
        assert told("It is somewhere [1].", question=question).steps == []
    # Two values spoken of.
    assert told("Set `props.format` and `props.unlink` [1].", question="How?").steps == []
    # Without the app's note, a value name says nothing.
    assert told("Set `props.format` [1].", question="How?", describe=None).steps == []


def test_not_when_a_step_points_already():
    guide = told("Press **Export** [1].", [step("Press **Export** [1].", "btnExport")])
    assert [(s.ui_id, s.origin) for s in guide.steps] == [("btnExport", "docs")]


def test_a_step_that_points_nowhere_gets_the_one_it_names():
    # Only the graph knows Speed, so the registry's names cannot find it.
    graph = ui_graph()
    graph.controls["speed"] = control("Speed", "slider")
    graph.screens["dialog"] = Screen(
        name="dialog", controls=graph.screens["dialog"].controls | {"speed"}
    )
    steps = [step("Press **Export** [1].", "btnExport"), step("Drag **Speed** [1].", "none")]
    chat = ScriptedChat(reply("Press **Export**, then drag **Speed** [1].", [1], steps))
    engine = GuideEngine(
        FakeRetriever(SOURCES), chat, "FableCut", ENTRIES, catalog=Catalog(ENTRIES, {}, graph)
    )
    guide = engine.guide("fablecut", "How do I export slower?", page=page("export"))
    found = [(s.ui_id, s.origin) for s in guide.steps]
    assert found == [("btnExport", "docs"), ("ui:speed", "page")]
    assert [h.label for h in guide.steps[1].match.route] == ["Export"]
