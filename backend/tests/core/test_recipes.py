"""Recipes: their file, their checks against the registry, and the guide they make."""

import json
from dataclasses import asdict

import pytest
from pydantic import ValidationError
from test_answer import SOURCES, FakeRetriever, ScriptedChat
from test_match import ENTRIES, catalog, page

from doclens.core.guide.plan import GuideEngine
from doclens.core.recipes.model import Check, Recipe, RecipeBook, RecipeStep, load, problems
from doclens.core.recipes.play import guide_for
from doclens.core.serve.api import guide_json

EXPORT = {
    "id": "export-video",
    "goal": "Export the project as a video file",
    "asks": ["How do I export?", "save my video as mp4"],
    "steps": [
        {"say": "Click Export.", "control": "btnExport", "then": {"shows": ["dlvFormat"]}},
        {"say": "Pick the format.", "control": "dlvFormat", "action": "choose"},
    ],
}

TOML = """
app = "fablecut"
version = "1.24.0"

[[recipes]]
id = "export-video"
goal = "Export the project as a video file"
asks = ["How do I export?"]

[[recipes.steps]]
say = "Click Export."
control = "btnExport"
then = { shows = ["dlvFormat"] }

[[recipes.steps]]
say = "Press Ctrl+E to start."
action = "keys"
keys = "Ctrl+E"
"""


def engine():
    # No replies: a recipe must never ask the model.
    return GuideEngine(
        FakeRetriever(SOURCES), ScriptedChat(), "FableCut", ENTRIES, catalog=catalog()
    )


def test_a_file_of_recipes_is_read(tmp_path):
    path = tmp_path / "fablecut.toml"
    path.write_text(TOML, encoding="utf-8")
    book = load(path)
    assert (book.app, book.version) == ("fablecut", "1.24.0")
    recipe = book.get("export-video")
    assert recipe is not None and recipe.steps[0].then == Check(shows=("dlvFormat",))
    assert recipe.steps[1].keys == "Ctrl+E" and recipe.checked is None
    assert book.get("nothing") is None


@pytest.mark.parametrize(
    "step",
    [
        {"say": "Click it."},  # a click names its control
        {"say": "Press the keys.", "action": "keys"},  # keys say which
        {"say": "Click it.", "control": "btnExport", "then": {}},  # a check checks something
        {"say": "", "control": "btnExport"},
        {"say": "Click it.", "control": "btnExport", "colour": "red"},
    ],
)
def test_a_step_that_cannot_be_followed_is_refused(step):
    with pytest.raises(ValidationError):
        RecipeStep.model_validate(step)


def test_a_recipe_has_ways_to_ask_and_steps_and_a_plain_id():
    with pytest.raises(ValidationError):
        Recipe.model_validate({**EXPORT, "asks": []})
    with pytest.raises(ValidationError):
        Recipe.model_validate({**EXPORT, "steps": []})
    with pytest.raises(ValidationError):
        Recipe.model_validate({**EXPORT, "id": "Export Video"})
    with pytest.raises(ValidationError, match="used twice"):
        RecipeBook(app="fablecut", version="1", recipes=(Recipe(**EXPORT), Recipe(**EXPORT)))


def test_controls_the_registry_lacks_are_named():
    bad = {
        **EXPORT,
        "id": "bad",
        "steps": [{"say": "Click it.", "control": "btnGone", "then": {"hides": ["dlvGone"]}}],
    }
    book = RecipeBook(app="fablecut", version="1", recipes=(Recipe(**EXPORT), Recipe(**bad)))
    known = {e.ui_id for e in ENTRIES}
    assert problems(book, known) == {
        "bad": ["step 1: no control 'btnGone'", "step 1: no control 'dlvGone'"]
    }


def test_a_recipe_guides_without_a_model():
    guide = guide_for(engine(), Recipe(**EXPORT), "how do I export", page("export"))
    assert (guide.status, guide.recipe, guide.model) == ("answered", "export-video", None)
    assert guide.text == "Export the project as a video file"
    first, second = guide.steps
    assert (first.ui_id, first.label, first.instruction) == ("btnExport", "Export", "Click Export.")
    assert first.match is not None and first.match.keys == ("export",) and first.match.on_screen
    # Its check looks for the format control, the way the page would find it.
    assert first.expect is not None and [s.label for s in first.expect.shows] == ["Format"]
    assert first.expect.shows[0].match.keys == ("format",) and first.expect.hides == []
    assert second.ui_id == "dlvFormat" and second.expect is None


def test_the_reply_carries_the_recipe_and_its_checks():
    reply = guide_json(guide_for(engine(), Recipe(**EXPORT), "how do I export", page("export")))
    sent = json.loads(json.dumps(reply))
    assert sent["recipe"] == "export-video" and sent["status"] == "answered"
    assert sent["steps"][0]["expect"]["shows"][0]["label"] == "Format"
    assert sent["steps"][0]["expect"]["shows"][0]["match"]["keys"] == ["format"]


def test_a_check_on_controls_the_graph_does_not_know_is_left_out():
    recipe = Recipe(
        **{
            **EXPORT,
            "steps": [
                {"say": "Click Export.", "control": "btnExport", "then": {"shows": ["later"]}}
            ],
        }
    )
    guide = guide_for(engine(), recipe, "export", page("export"))
    assert guide.steps[0].expect is None


def test_keys_and_what_is_needed_first():
    recipe = Recipe(
        **{
            **EXPORT,
            "needs": "a clip on the timeline",
            "steps": [{"say": "Press Ctrl+E.", "action": "keys", "keys": "Ctrl+E"}],
        }
    )
    guide = guide_for(engine(), recipe, "export", None)
    assert (
        guide.text == "Export the project as a video file. First you need a clip on the timeline."
    )
    assert (guide.steps[0].shortcut, guide.steps[0].ui_id) == ("Ctrl+E", None)
    assert asdict(guide.steps[0])["expect"] is None
