"""Grading the match eval: only where the cursor ends up counts."""

import pytest
from test_match import catalog

from doclens.core.evals.guide import Plan
from doclens.core.evals.match import (
    MatchTask,
    Result,
    Shown,
    best_rank,
    entries_for,
    load_tasks,
    render,
    totals,
)

HERE = MatchTask("a", "q", "here", (("x", "y"),), ok=("z",))
AWAY = MatchTask("b", "q", "away", (("x",),))
NONE = MatchTask("c", "q", "none", ())


def shown(status="pointed", landed=("x",), first="pointed", ui_id="x", clicked=()):
    return Shown(ui_id, "Do it.", first, "page", list(clicked), status, "key", list(landed))


def result(task, *steps, status="answered"):
    return Result(task, Plan(status), list(steps), ranks=[1] * len(task.want))


def test_the_cursor_has_to_be_on_a_wanted_control():
    assert result(HERE, shown(landed=["y"])).success
    assert not result(HERE, shown(landed=["z"])).success  # allowed, but not the one
    assert result(HERE, shown(landed=["z"]), shown()).success
    # The plan names the right control, but the cursor is elsewhere.
    lost = result(HERE, shown(landed=[]))
    assert not lost.success and len(lost.wrong) == 1
    assert not result(HERE, shown(), shown(landed=[])).success


def test_keys_count_only_for_a_wanted_shortcut():
    assert result(HERE, shown("keys", [], "keys", "y")).success
    assert not result(HERE, shown("keys", [], "keys", "other")).success


def test_not_on_screen_has_to_be_said():
    assert result(AWAY, shown(first="opener", clicked=["File"])).success
    assert not result(AWAY, shown(first="pointed")).success
    assert not result(HERE, shown(first="opener")).success
    assert not result(AWAY, shown("not_found", [], "not_found")).success  # no way there


def test_a_way_that_leads_nowhere_is_a_failure():
    stuck = shown("opener", [], "opener", clicked=["Menu", "Menu"])
    assert not result(HERE, shown(), stuck).success


def test_what_the_docs_do_not_cover_has_no_steps():
    assert result(NONE, status="not_in_docs").success
    assert not result(NONE, shown()).success


def test_expected_controls_in_the_catalogue():
    c = catalog()
    assert entries_for("btnExport", c) == ["btnExport"]
    assert entries_for("css:#panel #Export", c) == ["btnExport"]
    assert entries_for("css:#nowhere", c) == []
    assert entries_for("css:.red", c, {"css:.red": "Export"}) == ["btnExport"]
    assert best_rank(["css:#nowhere", "btnExport"], ["later", "btnExport"], c) == 2
    assert best_rank(["css:#nowhere"], ["later"], c) is None


def test_the_report_counts_every_group():
    results = [
        result(HERE, shown()),
        result(AWAY, shown(first="opener", clicked=["File"])),
        result(NONE, status="not_in_docs"),
        result(HERE, shown(landed=[])),
    ]
    rows = totals(results)
    assert rows["whole tasks right"] == "3 of 4 (75.0%)"
    assert rows["match accuracy (the cursor gets to the right control)"] == "2 of 3 (66.7%)"
    assert rows["cursor on a wrong control"].startswith("1 of 3")
    assert "x: File → x" in render(results, {})


def test_the_fablecut_tasks():
    from pathlib import Path

    tasks = load_tasks(Path(__file__).parents[3] / "evals" / "fablecut" / "match.toml")
    assert len(tasks) == 40
    assert sum(t.where == "away" for t in tasks) == 21


@pytest.mark.parametrize(
    "task",
    [
        'where = "here"\nwant = []',
        'where = "there"\nwant = [["x"]]',
        'where = "none"\nwant = [["x"]]',
    ],
)
def test_tasks_that_make_no_sense(tmp_path, task):
    file = tmp_path / "t.toml"
    file.write_text(f'[[task]]\nid = "a"\nquestion = "q"\n{task}\n')
    with pytest.raises(ValueError, match="task a"):
        load_tasks(file)
