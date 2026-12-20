"""Grading found elements: a wrong one must never be counted as found."""

from doclens.core.evals.locators import Answer, Tally, render


def answer(truth="here", status="found", same=True, css="right", healed=False):
    return Answer('button "Cut" in Tools', truth, status, same, css, healed)


def tally(*answers):
    t = Tally("Ids renamed")
    t.add("Export dialog", answers)
    return t


def test_right_wrong_and_missing_are_kept_apart():
    t = tally(answer(), answer(same=False), answer(status="lost"), answer(status="unsure"))
    assert (t.here, t.right, t.wrong, t.lost, t.unsure) == (4, 1, 1, 1, 1)


def test_an_element_that_is_gone_should_not_be_found():
    t = tally(answer("gone", same=False, css="wrong"), answer("gone", "lost", False, "none"))
    assert (t.here, t.gone, t.wrong, t.css_wrong) == (0, 2, 1, 1)
    assert "2 elements were gone; 1 were rightly not found." in render([t], {})


def test_what_cannot_be_checked_is_counted_but_not_graded():
    t = tally(answer("unknown", same=False))
    assert t.unknown == 1 and t.here == 0 and t.faults == {}
    assert "1 could not be checked" in render([t], {})


def test_repaired_needs_the_right_element_and_new_locators():
    t = tally(
        answer(css="none", healed=True),
        answer(css="none", same=False, healed=True),
        answer(css="wrong"),
        answer(),
    )
    assert (t.broken, t.repaired) == (3, 1)


def test_the_report_names_what_went_wrong():
    text = render([tally(answer(same=False), answer())], {"app": "x"})
    assert "| Ids renamed | 2 | 1 (50.0%) | 1 (50.0%) |" in text
    assert '- wrong: button "Cut" in Tools — 1 times, first: Export dialog' in text
