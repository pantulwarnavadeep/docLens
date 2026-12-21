"""Resuming a guide eval: keep finished plans, never record an outage, never mix models."""

import argparse
import json

import pytest

from doclens import cli
from doclens.core.evals.guide import Plan, Task, load_plans, save_plans
from doclens.core.guide.plan import Guide, GuideStep
from doclens.core.llm.router import AllModelsFailed, Attempt

TASKS = [Task(i, "single", f"{i}?", (("x",),)) for i in ("one", "two", "three")]


class FakeEngine:
    candidates, top_k = 60, 6

    def __init__(self, outcomes):
        self.outcomes = outcomes
        self.asked = []

    def search(self, app, question):
        return [], None

    def guide_from(self, question, ranked, rewrite=None):
        self.asked.append(question)
        outcome = self.outcomes.pop(0) if self.outcomes else "ok"
        if isinstance(outcome, Exception):
            raise outcome
        guide = Guide(question, "answered", "text", [])
        guide.model, guide.steps = "m", [GuideStep(outcome, [])]
        return guide


class FakeRetriever:
    def retrieve(self, *args):
        return []


def args(**changes):
    values = {"app": "fablecut", "agent_weight": None, "model": "m", "replan": []}
    return argparse.Namespace(**{**values, "wait_quota": False, **changes})


@pytest.fixture
def run(monkeypatch, tmp_path):
    out = tmp_path / "plans.json"

    def go(outcomes=(), **changes):
        engine = FakeEngine(list(outcomes))
        monkeypatch.setattr(cli, "_retriever", lambda *a: FakeRetriever())
        monkeypatch.setattr(cli, "_engine", lambda *a, **k: (engine, ["m"]))
        monkeypatch.setattr("time.sleep", lambda s: None)
        try:
            cli._plan_tasks(args(**changes), tmp_path, TASKS, out)
        except cli.PlanningStopped:
            return engine, "stopped"
        return engine, "done"

    go.out = out
    return go


def outage():
    return AllModelsFailed([Attempt("m", "error: network")], transient=True)


def test_finished_plans_are_kept_and_skipped(run):
    save_plans({"one": Plan("answered", model="m", reason="mine")}, run.out)
    engine, state = run()
    plans = load_plans(run.out)
    assert state == "done" and engine.asked == ["two?", "three?"]
    assert plans["one"].reason == "mine" and len(plans) == 3


def test_an_outage_stops_the_run_and_is_not_saved(run):
    engine, state = run(["ok", outage()])
    assert state == "stopped" and list(load_plans(run.out)) == ["one"]
    engine, state = run()
    assert state == "done" and engine.asked == ["two?", "three?"]


def test_wait_quota_tries_the_same_task_again(run):
    engine, state = run([outage(), outage(), "ok"], wait_quota=True)
    assert state == "done" and engine.asked == ["one?"] * 3 + ["two?", "three?"]


def test_a_request_the_model_refuses_is_saved_as_failed(run):
    run([AllModelsFailed([Attempt("m", "error: 400")])])
    assert load_plans(run.out)["one"].status == "failed"


def test_replan_keeps_the_old_plan_until_the_new_one_is_made(run):
    save_plans({t.id: Plan("answered", model="m", reason="old") for t in TASKS}, run.out)
    run([outage()], replan=["two"])
    assert load_plans(run.out)["two"].reason == "old"
    engine, _ = run(replan=["two"])
    assert engine.asked == ["two?"] and load_plans(run.out)["two"].reason != "old"


def test_plans_of_another_model_are_refused(run):
    save_plans({"one": Plan("answered", model="other")}, run.out)
    with pytest.raises(ValueError, match="other"):
        run()


def test_a_crash_while_saving_leaves_the_old_file(monkeypatch, tmp_path):
    path = tmp_path / "plans.json"
    save_plans({"one": Plan("answered")}, path)

    def crash(*_):
        raise OSError("power cut")

    monkeypatch.setattr("os.replace", crash)
    with pytest.raises(OSError):
        save_plans({"one": Plan("answered"), "two": Plan("answered")}, path)
    assert list(json.loads(path.read_text(encoding="utf-8"))) == ["one"]
