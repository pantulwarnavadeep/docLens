"""A recipe as a guide: the same steps a model's answer gives, so the extension shows them
the same way, but written beforehand. No model is asked.

Each step is made as a model's step is (`make_step`), so it gets the control's label,
selector, shortcut and the way to it. With the page, `place` finds each control there, and
each check gets the controls it looks for, as found on that page.
"""

from doclens.core.guide.match import Page, match
from doclens.core.guide.plan import Expect, Guide, GuideEngine, GuideStep, Seen, make_step
from doclens.core.recipes.model import Check, Recipe


def guide_for(engine: GuideEngine, recipe: Recipe, question: str, page: Page | None) -> Guide:
    by_id = {entry.ui_id: entry for entry in engine.entries}
    steps: list[GuideStep] = []
    for step in recipe.steps:
        if step.action == "keys":
            made = GuideStep(step.say, [], shortcut=step.keys)
        else:
            made = make_step(engine.targets, step.say, [], by_id.get(step.control or ""))
        if step.then and page:
            made.expect = _expect(engine, step.then, page, step.say)
        steps.append(made)
    if page:
        engine.place(question, steps, page)
    text = recipe.goal if not recipe.needs else f"{recipe.goal}. First you need {recipe.needs}."
    return Guide(question, "answered", text, [], steps=steps, recipe=recipe.id)


def _expect(engine: GuideEngine, check: Check, page: Page, said: str) -> Expect | None:
    """The check, with each control as it would be found on this page. A control the UI
    graph does not know cannot be looked for, so it is left out; with none left, no check."""
    labels = {entry.ui_id: engine.targets.label(entry) for entry in engine.entries}

    def seen(ids: tuple[str, ...]) -> list[Seen]:
        found = ((i, match(engine.catalog, i, page, said)) for i in ids)
        return [Seen(labels.get(i) or i, m) for i, m in found if m is not None and m.keys]

    expect = Expect(seen(check.shows), seen(check.hides))
    return expect if expect.shows or expect.hides else None
