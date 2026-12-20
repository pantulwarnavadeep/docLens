"""Guide eval grading: matching steps in order, honest misses, wrong cursors, the drawn
cursor check, and oracle and model metrics kept apart."""

import json

import pytest

from doclens.core.evals.guide import (
    Plan,
    StepOutcome,
    Task,
    TaskResult,
    load_tasks,
    oracle_plans,
    render,
    summarise,
    write_json,
)
from doclens.core.evals.guide_live import RING_PAD, drawn_on
from doclens.core.schemas import UIEntry

SPLIT = Task("split", "single", "How do I split?", (("btnSplit", "key:editing:s"),), ("btnHome",))
EXPORT = Task("range", "dialog", "q?", (("btnExport",), ("exportRangeSel",)), follow=("btnExport",))
DVD = Task("dvd", "unsupported", "DVD?", ())
CANVAS = Task("ruler", "canvas", "ruler?", (), ("btnHome",))
ANSWERED = Plan("answered", model="m", tries=1, requests=1, plan_s=40.0, retrieve_s=1.0)


def pointed(ui_id, on_target=True, available=True, method="selector"):
    return StepOutcome(
        ui_id, "x", "pointed", method=method, on_target=on_target, available=available
    )


def missing(ui_id, available=False):
    return StepOutcome(ui_id, "x", "not_found", available=available)


def test_load_tasks_validates(tmp_path):
    path = tmp_path / "guide.toml"
    path.write_text(
        '[[task]]\nid = "a"\nquestion = "q?"\nsteps = [["x"], ["y", "z"]]\nviewport = [800, 600]\n'
        '[[task]]\nid = "b"\nkind = "unsupported"\nquestion = "q?"\n',
        encoding="utf-8",
    )
    first, second = load_tasks(path)
    assert first.kind == "single" and first.steps == (("x",), ("y", "z"))
    assert first.viewport == (800, 600) and second.steps == ()
    bad = {
        'kind = "weird"\nsteps = [["x"]]': "unknown kind",
        'kind = "unsupported"\nsteps = [["x"]]': "expects no steps",
        "steps = []": "no expected steps",
        "steps = [[]]": "empty step group",
    }
    for body, message in bad.items():
        path.write_text(f'[[task]]\nid = "a"\nquestion = "q"\n{body}\n', encoding="utf-8")
        with pytest.raises(ValueError, match=message):
            load_tasks(path)


def test_steps_match_in_order():
    in_order = TaskResult(EXPORT, ANSWERED, [pointed("btnExport"), pointed("exportRangeSel")])
    assert in_order.matched() == [0, 1] and in_order.success
    reversed_ = TaskResult(EXPORT, ANSWERED, [pointed("exportRangeSel"), pointed("btnExport")])
    assert reversed_.matched() == [1, None] and not reversed_.success


def test_unavailable_control_must_draw_no_cursor():
    honest = TaskResult(EXPORT, ANSWERED, [pointed("btnExport"), missing("exportRangeSel")])
    assert honest.success
    # The cursor drawn although the control is not there: on_target False.
    liar = TaskResult(
        EXPORT,
        ANSWERED,
        [pointed("btnExport"), pointed("exportRangeSel", on_target=False, available=False)],
    )
    assert liar.wrong_cursor and not liar.success


def test_available_control_must_be_pointed_on_target():
    assert not TaskResult(SPLIT, ANSWERED, [missing("btnSplit", available=True)]).success
    assert not TaskResult(SPLIT, ANSWERED, [pointed("btnSplit", on_target=False)]).success
    keys = StepOutcome("key:editing:s", "x", "keys", available=None)
    assert TaskResult(SPLIT, ANSWERED, [keys]).success


def test_a_cursor_on_an_unlisted_control_fails_the_task():
    result = TaskResult(SPLIT, ANSWERED, [pointed("btnExport"), pointed("btnSplit")])
    assert [s.ui_id for s in result.wrong] == ["btnExport"] and not result.success
    allowed = TaskResult(SPLIT, ANSWERED, [pointed("btnHome"), pointed("btnSplit")])
    assert allowed.success
    text = StepOutcome(None, "Drag the clip.", "text_only")
    assert TaskResult(SPLIT, ANSWERED, [text, pointed("btnSplit")]).success


def test_unsupported_and_canvas():
    assert TaskResult(DVD, Plan("not_in_docs"), []).success
    assert not TaskResult(DVD, ANSWERED, [StepOutcome(None, "x", "text_only")]).success
    assert TaskResult(
        CANVAS, ANSWERED, [StepOutcome(None, "Click the ruler.", "text_only")]
    ).success
    assert not TaskResult(CANVAS, ANSWERED, [pointed("btnSplit")]).success
    assert not TaskResult(CANVAS, Plan("not_in_docs"), []).success


def test_an_opener_is_a_cursor_but_not_a_pointed_control():
    opener = StepOutcome("exportRangeSel", "x", "opener", on_target=True, available=False)
    shown = TaskResult(EXPORT, ANSWERED, [pointed("btnExport"), opener], start=opener)
    assert shown.success and opener.cursor and not opener.drew
    off = StepOutcome("exportRangeSel", "x", "opener", on_target=False, available=False)
    assert not TaskResult(EXPORT, ANSWERED, [pointed("btnExport"), off]).success
    # The control was there, so showing the way to it is a miss.
    late = StepOutcome("exportRangeSel", "x", "opener", on_target=True, available=True)
    assert not TaskResult(EXPORT, ANSWERED, [pointed("btnExport"), late]).success


def test_cursor_rates_count_supported_questions_only():
    text = StepOutcome(None, "Select it.", "text_only")
    keys = StepOutcome("key:editing:s", "x", "keys")
    results = [
        TaskResult(SPLIT, ANSWERED, [pointed("btnSplit")], start=pointed("btnSplit")),
        TaskResult(SPLIT, ANSWERED, [text, pointed("btnSplit")], start=text),
        TaskResult(SPLIT, ANSWERED, [keys], start=keys),
        TaskResult(SPLIT, Plan("not_in_docs"), []),  # declined: no cursor either
        TaskResult(DVD, Plan("not_in_docs"), []),
    ]
    s = summarise(results, "model")
    assert s.cursor_at_start == 1 / 4 and s.cursor_ever == 2 / 4
    assert "Cursor shown as soon as" in render(results, {"app": "x"}, "model")


def test_model_summary():
    results = [
        TaskResult(SPLIT, ANSWERED, [pointed("btnSplit"), pointed("btnExport")]),
        TaskResult(EXPORT, ANSWERED, [pointed("btnExport"), missing("exportRangeSel")]),
        TaskResult(DVD, Plan("not_in_docs", requests=1), []),
        TaskResult(SPLIT, Plan("not_in_docs"), []),
    ]
    s = summarise(results, "model")
    assert s.tasks == 4 and s.success == 0.5
    assert s.identification == 3 / 4  # split, export and range found; the rejected split not
    assert s.step_correctness == 3 / 4
    assert s.cursor_accuracy == 1.0 and s.honesty == 1.0
    assert s.pointing_recall == 1.0  # the unavailable range step is graded by honesty instead
    assert s.rejection == 1.0 and s.false_rejections == 1
    assert s.requests == 3 and s.latency_plan_s["median"] == 40.0
    assert s.success_by_kind == {"single": "0/2", "dialog": "1/1", "unsupported": "1/1"}


def test_oracle_summary_leaves_plan_metrics_out():
    s = summarise(
        [TaskResult(SPLIT, Plan("answered", model="oracle"), [pointed("btnSplit")])], "oracle"
    )
    assert s.identification is None and s.step_correctness is None and s.rejection is None
    assert s.cursor_accuracy == 1.0
    text = render([], {"app": "fablecut"}, "oracle")
    assert "oracle plans (extension only)" in text and "| Control identification" in text


def test_report_and_json(tmp_path):
    results = [TaskResult(EXPORT, ANSWERED, [pointed("btnExport"), missing("exportRangeSel")])]
    results[0].steps[0].user_action = "clicked where the cursor pointed"
    text = render(results, {"app": "fablecut"}, "model")
    assert "| range | dialog | pass | 2/2 expected |" in text
    assert "exportRangeSel: not_found (unavailable)" in text and "[user: clicked" in text
    path = tmp_path / "g.json"
    write_json(results, {"app": "f"}, "model", path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["summary"]["success"] == 1.0 and data["results"][0]["matched"] == [0, 1]


def test_plan_from_json_ignores_unknown_fields():
    plan = Plan.from_json({"status": "answered", "model": "x", "grounded": True, "steps": []})
    assert plan.status == "answered" and plan.model == "x"


# --- the drawn cursor ---------------------------------------------------------------

BOX = {"x": 100.0, "y": 50.0, "width": 40.0, "height": 20.0}


def drawn(shown=True, tip=(120, 60), ring=None):
    ring = ring or {
        "x": BOX["x"] - RING_PAD,
        "y": BOX["y"] - RING_PAD,
        "width": BOX["width"] + 2 * RING_PAD,
        "height": BOX["height"] + 2 * RING_PAD,
    }
    return {"shown": shown, "tip": {"x": tip[0], "y": tip[1]}, "ring": ring}


def test_drawn_cursor_on_the_box():
    assert drawn_on(drawn(), BOX)


def test_hidden_cursor_fails():
    # The first build found the right element but never drew the cursor.
    assert not drawn_on(drawn(shown=False), BOX)


def test_tip_outside_or_ring_elsewhere_fails():
    assert not drawn_on(drawn(tip=(10, 10)), BOX)
    assert not drawn_on(drawn(ring={"x": 0, "y": 0, "width": 46, "height": 26}), BOX)
    assert not drawn_on({}, BOX)
    assert not drawn_on({"shown": True}, BOX)


# --- oracle plans -----------------------------------------------------------------------


def entry(ui_id, label, selector=None, shortcut=None):
    return UIEntry(
        app="fablecut",
        version="1.24.0",
        source_url="https://example.test/x",
        ui_id=ui_id,
        label=label,
        element_type="shortcut" if shortcut and not selector else "button",
        area="timeline",
        shortcut=shortcut,
        expected_selector=selector,
        confidence=0.9,
        source="test",
    )


def test_oracle_plans_take_the_first_control_of_each_step():
    entries = [
        entry("btnSplit", "Split", "#btnSplit"),
        entry("key:editing:s", "Split clip", shortcut="S"),
        entry("track:lock", "Lock {track}", '[data-track="{track}"] .lock'),
    ]
    lock = Task("lock", "multi", "q?", (("btnSplit",), ("track:lock",)))
    plans = oracle_plans([SPLIT, lock, DVD], entries, {"track": "V1"})
    assert [s["ui_id"] for s in plans["split"].steps] == ["btnSplit"]
    second = plans["lock"].steps[1]
    assert second["selector"] == '[data-track="V1"] .lock' and second["label"] == "Lock V1"
    assert plans["dvd"].status == "not_in_docs" and plans["dvd"].steps == []
    with pytest.raises(ValueError, match="not in the registry"):
        oracle_plans([Task("x", "single", "q?", (("nope",),))], entries, {})
