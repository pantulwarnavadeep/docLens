"""The wording test: ways of asking, from the task file and from recordings."""

from pathlib import Path

from test_answer import SOURCES, FakeRetriever, ScriptedChat
from test_match import ENTRIES, catalog

from doclens.core.answer.rewrite import Rewriter
from doclens.core.evals.match import MatchTask, entries_for
from doclens.core.evals.wording import (
    Case,
    cases_from_file,
    cases_from_recording,
    probe,
    render,
    totals,
)
from doclens.core.guide.plan import GuideEngine

EVALS = Path(__file__).resolve().parents[3] / "evals" / "fablecut"
TASKS = [
    MatchTask("mov", "How do I make a MOV?", "away", (("btnExport",), ("dlvFormat",))),
    MatchTask("xml", "Premiere XML?", "none", ()),
]


def test_the_task_file_adds_other_ways_of_asking(tmp_path):
    other = tmp_path / "wording.toml"
    other.write_text('[[task]]\nid = "mov"\neveryday = "QuickTime please"\n', encoding="utf-8")
    cases = cases_from_file(other, TASKS)
    assert [(c.kind, c.question, c.want) for c in cases] == [
        ("original", "How do I make a MOV?", ("dlvFormat",)),  # the last control is the goal
        ("everyday", "QuickTime please", ("dlvFormat",)),
        ("not covered", "Premiere XML?", ()),
    ]


def test_the_fablecut_file_names_only_real_tasks():
    from doclens.core.evals.match import load_tasks

    tasks = load_tasks(EVALS / "match.toml")
    cases = cases_from_file(EVALS / "wording.toml", tasks)
    assert {c.kind for c in cases} == {"original", "everyday", "short", "not covered"}


def test_a_recording_gives_its_ways_of_asking_and_the_last_control():
    data = {
        "doclens": "recording",
        "controls": {"clip": {"userContent": True}, "insp": {}, "speed": {}},
        "tasks": [
            {
                "asked": ["slow mo", "slower clip"],
                "steps": [{"control": "clip"}, {"control": "speed"}],
            },
            {"asked": ["only my clip"], "steps": [{"control": "insp"}, {"control": "clip"}]},
            {"asked": ["nothing of the app"], "steps": [{"control": "clip"}]},
        ],
    }
    cases = cases_from_recording(data)
    assert [(c.task, c.question, c.want) for c in cases] == [
        ("recorded-1", "slow mo", ("key:speed",)),
        ("recorded-1", "slower clip", ("key:speed",)),
        ("recorded-2", "only my clip", ("key:insp",)),  # not the clip: it is the user's own
    ]


def test_a_key_stands_for_the_entries_that_have_it():
    c = catalog()
    assert entries_for("key:format", c) == ["dlvFormat"]
    assert entries_for("key:nowhere", c) == []


def test_probe_counts_offered_and_declined():
    chat = ScriptedChat({"goal": "pick the file type MOV", "queries": []}, "not json")
    engine = GuideEngine(
        FakeRetriever(SOURCES),
        None,
        "FableCut",
        ENTRIES,
        catalog=catalog(),
        rewriter=Rewriter(chat, "FableCut"),
    )
    cases = [
        Case("mov", "everyday", "QuickTime please", ("dlvFormat",)),
        Case("gone", "recorded", "where is it", ("key:nowhere",)),
    ]
    first, second = probe(cases, engine, "fablecut")
    assert first.rank is not None and first.rewrite == ("pick the file type MOV",)
    assert (second.rank, second.known) == (None, False)
    assert totals([first, second])["everyday"]["offered@40"] == 1
    text = render([first, second], {"app": "fablecut", "version": "1.24.0", "rewrite": "on"})
    assert "| everyday | 1 | 1 | 1 | 0 | 0 |" in text and "pick the file type MOV" in text
