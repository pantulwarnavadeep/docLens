"""Guide mode planning: candidate controls, the step schema and the step checks."""

from test_answer import SOURCES, FakeRetriever, ScriptedChat, ranked

from doclens.core.guide.candidates import candidates, fill, words
from doclens.core.guide.plan import NONE, GuideEngine, guide_schema, mentions_control
from doclens.core.schemas import UIEntry

URL = "https://github.com/ronak-create/FableCut/blob/v1.24.0/index.html#L1"


def entry(ui_id, label, *, selector=None, shortcut=None, description=None, **extra):
    return UIEntry(
        app="fablecut",
        version="1.24.0",
        source_url=URL,
        ui_id=ui_id,
        label=label,
        element_type=extra.pop("element_type", "button"),
        area=extra.pop("area", "timeline"),
        description=description,
        shortcut=shortcut,
        expected_selector=selector,
        confidence=0.9,
        source="test",
        **extra,
    )


SPLIT = entry("btnSplit", "✂ Split", selector="#btnSplit", shortcut="S")
SPLIT_KEY = entry(
    "key:editing:s",
    "Split clip(s) at the playhead",
    shortcut="S",
    element_type="shortcut",
    menu_path=["Keyboard shortcuts", "Editing"],
)
RIPPLE = entry(
    "ctx:clip:ripple-delete",
    "Ripple delete",
    element_type="menu_item",
    menu_path=["Right-click a clip", "Ripple delete"],
    destructive=True,
)
LOCK = entry(
    "track:lock",
    "Lock track",
    selector='.track-head[data-track="{track}"] .track-lock',
    description="Padlock in the track header",
)
EXPORT_BTN = entry("btnExport", "Export", selector="#btnExport", area="export")
ENTRIES = [EXPORT_BTN, LOCK, RIPPLE, SPLIT_KEY, SPLIT]


def guide_engine(chat, items=SOURCES, **kwargs):
    return GuideEngine(FakeRetriever(items), chat, "FableCut", ENTRIES, {"track": "V1"}, **kwargs)


def reply(answer, citations, steps, answerable=True):
    return {"answerable": answerable, "answer": answer, "citations": citations, "steps": steps}


def step(instruction, target, citations=(1,)):
    return {"instruction": instruction, "target": target, "citations": list(citations)}


# --- candidates --------------------------------------------------------------


def test_words_drop_stop_words_and_stem():
    assert words("How do I split the clips?") == {"split", "clip"}


def test_fill_replaces_known_placeholders_only():
    assert fill('.track-head[data-track="{track}"] {x}', {"track": "V1"}) == (
        '.track-head[data-track="V1"] {x}'
    )


def test_candidates_rank_label_matches_first_and_drop_unrelated():
    chosen = candidates(ENTRIES, "How do I split a clip?", [], {})
    ids = [e.ui_id for e in chosen]
    assert ids[:2] == ["btnSplit", "key:editing:s"] or set(ids[:2]) == {
        "btnSplit",
        "key:editing:s",
    }
    assert "btnExport" not in ids and "track:lock" not in ids


def test_candidates_keep_controls_named_in_the_excerpts():
    chosen = candidates(
        ENTRIES,
        "How do I remove a clip and close the gap?",
        ["Right-click the clip and choose Ripple delete."],
    )
    assert "ctx:clip:ripple-delete" in [e.ui_id for e in chosen]


def test_candidates_use_description_words_and_fill_labels():
    chosen = candidates(ENTRIES, "What does the padlock do?", [], {"track": "V1"})
    assert [e.ui_id for e in chosen] == ["track:lock"]


def test_candidates_respect_the_limit():
    assert len(candidates(ENTRIES, "split clip playhead export lock ripple", [], limit=2)) == 2


# --- schema and mention check ---------------------------------------------------


def test_schema_allows_only_listed_ids_and_none():
    schema = guide_schema(["btnSplit", "track:lock"])
    target = schema["properties"]["steps"]["items"]["properties"]["target"]
    assert target["enum"] == ["btnSplit", "track:lock", NONE]
    assert schema["additionalProperties"] is False


def test_mentions_control_by_label_word_or_whole_shortcut():
    assert mentions_control("Click **Split**.", SPLIT, {})
    assert mentions_control("Press **S**.", SPLIT, {})
    assert not mentions_control("Select the clips you want.", SPLIT, {})
    assert mentions_control("Click the padlock on **V1**: **Lock track**.", LOCK, {})


def test_mentions_control_whose_label_is_a_symbol():
    # Both models wrote this for FableCut's "+V" button and the target was dropped.
    add, help_ = entry("btnAddV", "+V", selector="#v"), entry("btnHelp", "?", selector="#h")
    assert mentions_control("Click the **+V** button in the track header.", add, {})
    assert mentions_control("Click **?** for help.", help_, {})
    assert not mentions_control("Click the button. Ready?", help_, {})


# --- engine ----------------------------------------------------------------------


def test_guide_returns_steps_with_filled_selectors():
    chat = ScriptedChat(
        reply(
            "Press **S** to split at the playhead [1].",
            [1],
            [
                step("Move the playhead, then press **S** [1].", "key:editing:s"),
                step("Or click **Split** in the toolbar.", "btnSplit"),
            ],
        )
    )
    guide = guide_engine(chat).guide("fablecut", "How do I split a clip?")
    assert guide.status == "answered" and guide.grounded and guide.tries == 1
    first, second = guide.steps
    # The shortcut has a button, so the cursor gets the button and the keys go beside it.
    assert first.ui_id == "btnSplit" and first.selector == "#btnSplit" and first.shortcut == "S"
    assert second.ui_id == "btnSplit" and second.selector == "#btnSplit"
    assert "btnSplit" in guide.candidates
    sent = chat.calls[0][1].content
    assert "Controls (id | label" in sent and "btnSplit | ✂ Split | button" in sent


def test_guide_fills_track_placeholder_in_selector_and_label():
    chat = ScriptedChat(
        reply(
            "Click **Lock track** [1].",
            [1],
            [step("Click **Lock track** in the V1 header [1].", "track:lock")],
        )
    )
    items = ranked((["Keyboard shortcuts", "Tracks"], "Lock track: the padlock.", "user"))
    guide = guide_engine(chat, items).guide("fablecut", "How do I lock the padlock track?")
    (only,) = guide.steps
    assert only.selector == '.track-head[data-track="V1"] .track-lock'


def test_unknown_target_is_retried_then_shown_as_text_only():
    bad = reply("Press **S** [1].", [1], [step("Press **S** [1].", "btnMadeUp")])
    chat = ScriptedChat(bad, bad)
    guide = guide_engine(chat).guide("fablecut", "How do I split a clip?")
    assert guide.tries == 2
    assert "btnMadeUp" in guide.reason
    assert guide.steps[0].ui_id is None and guide.steps[0].selector is None


def test_step_that_does_not_name_its_control_loses_the_cursor():
    wrong = reply("Press **S** [1].", [1], [step("Press **S** [1].", "btnExport")])
    chat = ScriptedChat(wrong, wrong)
    guide = guide_engine(chat).guide("fablecut", "How do I split a clip and export?")
    assert "does not name that control" in guide.reason
    assert guide.steps[0].ui_id is None


def test_second_try_fixes_the_step():
    chat = ScriptedChat(
        reply("Press **S** [1].", [1], [step("Press **S** [1].", "btnExport")]),
        reply("Press **S** [1].", [1], [step("Press **S** [1].", "key:editing:s")]),
    )
    guide = guide_engine(chat).guide("fablecut", "How do I split a clip and export?")
    assert guide.tries == 2 and guide.steps[0].ui_id == "btnSplit"
    assert "Your reply has problems" in chat.calls[1][-1].content


def test_bold_terms_in_steps_are_grounded():
    chat = ScriptedChat(
        reply("Press **S** [1].", [1], [step("Then press **Ctrl+Shift+Q** [1].", NONE)]),
        reply("Press **S** [1].", [1], [step("Then press **S** [1].", NONE)]),
    )
    guide = guide_engine(chat).guide("fablecut", "How do I split a clip?")
    assert guide.tries == 2 and guide.grounded
    assert "Ctrl+Shift+Q" in chat.calls[1][-1].content


def test_step_citations_count_as_answer_citations():
    chat = ScriptedChat(
        reply("Split, then delete.", [], [step("Press **⇧+Del** [1].", "ctx:clip:ripple-delete")])
    )
    guide = guide_engine(chat).guide("fablecut", "How do I ripple delete a clip?")
    assert guide.citations == [1]
    assert guide.steps[0].destructive is True
    assert guide.steps[0].menu_path == ["Right-click a clip", "Ripple delete"]


def test_not_in_docs_has_no_steps_and_low_score_skips_the_model():
    chat = ScriptedChat(reply("The docs do not cover DVDs.", [], [], answerable=False))
    guide = guide_engine(chat).guide("fablecut", "How do I burn a DVD?")
    assert guide.status == "not_in_docs" and guide.steps == []
    low = ranked((["x"], "unrelated", "user"), score=0.001)
    silent = ScriptedChat()
    assert guide_engine(silent, low).guide("fablecut", "dvd?").status == "not_in_docs"
    assert silent.calls == []


def test_too_many_steps_is_a_problem():
    many = [step(f"Press **S** [1] ({n}).", "key:editing:s") for n in range(9)]
    chat = ScriptedChat(
        reply("Press **S** [1].", [1], many), reply("Press **S** [1].", [1], many[:1])
    )
    guide = guide_engine(chat).guide("fablecut", "How do I split a clip?")
    assert guide.tries == 2 and len(guide.steps) == 1
