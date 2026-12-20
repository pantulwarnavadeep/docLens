"""The guide tasks cover every kind and name real controls of the registry's FableCut."""

import os
from collections import Counter
from pathlib import Path

import pytest

from doclens.apps.fablecut.registry import build_registry, selector_defaults
from doclens.apps.fablecut.sources import open_repo
from doclens.core.evals.guide import KINDS, load_tasks, oracle_plans

TASKS = Path(__file__).resolve().parents[4] / "evals" / "fablecut" / "guide.toml"
FRESH = TASKS.with_name("guide-fresh.toml")


def test_task_file_covers_every_kind():
    tasks = load_tasks(TASKS)
    kinds = Counter(task.kind for task in tasks)
    assert set(kinds) == set(KINDS)
    assert kinds["single"] == 20 and kinds["unsupported"] >= 5 and len(tasks) >= 45
    assert all(task.question.endswith("?") for task in tasks)
    for task in tasks:
        assert set(task.follow) <= {i for group in task.steps for i in group}, task.id


@pytest.mark.skipif(not os.environ.get("FABLECUT_REPO"), reason="needs a FableCut clone")
@pytest.mark.parametrize("path", [TASKS, FRESH], ids=lambda p: p.stem)
def test_every_task_control_is_in_the_registry(path):
    registry = build_registry(open_repo(Path(os.environ["FABLECUT_REPO"])))
    by_id = {entry.ui_id: entry for entry in registry.entries}
    tasks = load_tasks(path)
    named = [(t.id, i) for t in tasks for i in (*(i for g in t.steps for i in g), *t.also_ok)]
    assert [pair for pair in named if pair[1] not in by_id] == []
    for task in tasks:  # the user never clicks a destructive control
        assert not any(by_id[i].destructive for i in task.follow), task.id
    plans = oracle_plans(tasks, registry.entries, selector_defaults())
    for task in tasks:
        for step in plans[task.id].steps:
            assert step["selector"] or step["shortcut"] or step["menu_path"], (task.id, step)
            assert "{" not in (step["selector"] or "")
