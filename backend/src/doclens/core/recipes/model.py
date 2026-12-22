"""What a recipe is, and how a file of them is read and checked against the app's controls.

A recipe is one task the docs describe: its goal, the ways people ask for it, and its steps.
Each step names the control to use by its id in the app's catalog (the registry's, or a
`ui:` id the UI graph gave a control the docs do not name) and may say what is true once it is
done (`then`): which controls have come on screen and which have gone. The extension uses
that to see that a step worked and to move on by itself.

Recipes are kept in `data/recipes/<app>.toml`, on this computer only: their steps retell the
app's docs, which are for the user's own use (decision 164). `doclens recipe-eval` plays each
on a scratch copy of the app and writes which worked to `data/recipes/<app>.checked.json`.
"""

import tomllib
from collections.abc import Collection
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Action = Literal["click", "right-click", "type", "choose", "drag", "keys"]
Id = Annotated[str, Field(min_length=1, max_length=100)]
"""A control's id in the app's catalog, such as "btnExport" or "ui:1zj1h5m1qfc"."""
Text = Annotated[str, Field(min_length=1, max_length=300)]
Slug = Annotated[str, Field(min_length=1, max_length=60, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Check(_Strict):
    """What is true once a step is done."""

    shows: tuple[Id, ...] = ()
    """Controls that are on screen now."""
    hides: tuple[Id, ...] = ()
    """Controls that are not on screen any more."""

    @model_validator(mode="after")
    def _says_something(self) -> "Check":
        if not self.shows and not self.hides:
            raise ValueError("a check names at least one control that shows or hides")
        return self


class RecipeStep(_Strict):
    say: Text
    """What the card tells the user, such as "Click Export at the top right"."""
    control: Id | None = None
    """None: nothing to point at, such as a key to press."""
    action: Action = "click"
    keys: Annotated[str, Field(min_length=1, max_length=40)] | None = None
    """For `keys`: what to press, such as "Ctrl+K"."""
    then: Check | None = None

    @model_validator(mode="after")
    def _whole(self) -> "RecipeStep":
        if self.action == "keys" and not self.keys:
            raise ValueError("a keys step says which keys")
        if self.action != "keys" and self.control is None:
            raise ValueError(f"a {self.action} step names its control")
        return self


class Recipe(_Strict):
    id: Slug
    goal: Text
    """What it does, as the answer says it: "Export the project as a video file"."""
    asks: tuple[Text, ...] = Field(min_length=1, max_length=30)
    """Ways people ask for it, in their own words."""
    steps: tuple[RecipeStep, ...] = Field(min_length=1, max_length=15)
    needs: Text | None = None
    """What has to be there first, such as "a clip on the timeline"."""
    sources: tuple[Annotated[str, Field(max_length=300)], ...] = ()
    """The doc pages it retells."""
    start: Literal["empty", "clips"] = "empty"
    """What the scratch app starts with when the recipe is checked: a new project, or one
    with a video, a picture, a sound and a title on the timeline."""
    setup: tuple[Annotated[str, Field(max_length=200)], ...] = ()
    """What the user has done before asking, when it is checked: click:<css>,
    rightclick:<css> or key:<key>."""


class RecipeBook(_Strict):
    app: Slug
    version: Annotated[str, Field(min_length=1, max_length=40)]
    """The app version the recipes were written for."""
    recipes: tuple[Recipe, ...] = ()

    @model_validator(mode="after")
    def _ids_once(self) -> "RecipeBook":
        ids = [r.id for r in self.recipes]
        twice = sorted({i for i in ids if ids.count(i) > 1})
        if twice:
            raise ValueError(f"recipe ids used twice: {', '.join(twice)}")
        return self

    def get(self, recipe: str) -> Recipe | None:
        return next((r for r in self.recipes if r.id == recipe), None)


def recipe_file(data_dir: Path, app: str) -> Path:
    return data_dir / "recipes" / f"{app}.toml"


def load(path: Path) -> RecipeBook:
    with path.open("rb") as file:
        return RecipeBook.model_validate(tomllib.load(file))


def problems(book: RecipeBook, known: Collection[str]) -> dict[str, list[str]]:
    """Recipe id -> what is wrong with it: controls the app's catalog does not have."""
    found: dict[str, list[str]] = {}
    for recipe in book.recipes:
        wrong: list[str] = []
        for n, step in enumerate(recipe.steps, 1):
            named = [step.control] if step.control else []
            if step.then:
                named += [*step.then.shows, *step.then.hides]
            wrong += [f"step {n}: no control {c!r}" for c in named if c not in known]
        if wrong:
            found[recipe.id] = wrong
    return found
