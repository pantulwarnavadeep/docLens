"""Finding saved elements again. Taking the wrong one is the failure that matters most."""

import pytest

from doclens.core.evals import locators_live as live
from doclens.core.evals.locators import Tally

MARKS = ["timelinePanel", "ruler", "data-id", "data-track", "data-strip"]


@pytest.fixture
def send(browser, site, page):
    def run(message):
        reply = browser.send(site, message)
        assert "reason" not in reply, reply
        return reply

    return run


@pytest.fixture
def save(send):
    def run(name, n=0):
        elements = send({"kind": "doclens:map"})["map"]["elements"]
        ids = [e["id"] for e in elements if e["name"] == name]
        return send({"kind": "doclens:save", "ids": [ids[n]]})["saved"][0]

    return run


@pytest.fixture
def find(send):
    def run(saved, **options):
        return send({"kind": "doclens:find", "saved": [saved], **options})["found"][0]

    return run


def css(found):
    return next(x["value"] for x in found["element"]["locators"] if x["by"] == "css")


def test_everything_is_found_after_a_reload(page, send):
    kept = live.keep(page, send)
    page.reload()
    page.frame_locator("#inner").locator("#inFrame").wait_for()
    tally = Tally("reload")
    tally.add("page", (a for a, _ in live.check_again(page, send, kept)))
    # The closed shadow root is beyond the check's own reach, not the extension's.
    assert tally.faults == {} and tally.here >= 40 and tally.unknown <= 1


@pytest.mark.parametrize("name", live.SCENARIOS)
def test_no_change_leads_to_a_wrong_element(page, send, name):
    kept = live.keep(page, send)
    before = page.content()
    tally = Tally(name)
    changes = live.SCENARIOS[name]
    tally.add("page", (a for a, _ in live.check_changed(page, send, kept, changes, MARKS)))
    assert tally.wrong == 0, tally.faults
    assert tally.here > 25 and tally.right / tally.here > 0.6, tally.faults
    assert page.content() == before


def test_a_new_id_is_healed_and_logged_with_before_and_after(browser, page, save, find):
    saved = save("✂ Split")
    page.evaluate("document.getElementById('split').id = 'cutButton'")
    found = find(saved, log=True)
    assert found["status"] == "found" and css(found) == "#cutButton"
    change = next(c for c in found["changes"] if c["by"] == "css")
    assert change == {"by": "css", "before": "#split", "after": "#cutButton"}
    log = browser.worker.evaluate("async () => (await chrome.storage.local.get('healLog')).healLog")
    assert log[-1]["app"] == "fablecut" and change in log[-1]["changes"]
    again = find(found["healed"])
    assert again["status"] == "found" and "changes" not in again


def test_nothing_is_healed_when_nothing_changed(save, find):
    found = find(save("✂ Split"))
    assert found["status"] == "found" and found["score"] == 1 and "healed" not in found


def test_a_reworded_button_is_found_by_its_id(page, save, find):
    saved = save("✂ Split")
    page.evaluate("document.getElementById('split').firstChild.nodeValue = 'Cut here'")
    assert css(find(saved)) == "#split"


def test_the_neighbour_that_moves_up_is_not_taken(page, save, find):
    saved = save("Two")
    page.evaluate("document.querySelectorAll('nav button')[1].remove()")
    assert find(saved)["status"] == "lost"


def test_the_same_button_of_another_track_is_not_taken(page, save, find):
    saved = save("Mute")
    page.evaluate("document.querySelector('.track-head[data-track=V1]').remove()")
    assert find(saved)["status"] == "lost"


def test_twins_are_told_apart_until_one_goes(page, save, find):
    saved = save("Delete", 1)
    assert saved["twin"] == {"n": 2, "of": 2}
    page.evaluate("document.querySelectorAll('.dup')[1].id = 'second'")
    assert css(find(saved)) == "#second"
    page.evaluate("document.getElementById('second').remove()")
    assert find(saved)["status"] != "found"


def test_the_first_of_two_elsewhere_is_not_the_first_of_two_here(page, save, find):
    saved = save("Knob")
    page.evaluate("document.querySelector('[data-track=V8]').remove()")
    page.evaluate("document.querySelector('[data-track=V9]').lastElementChild.remove()")
    assert find(saved)["status"] != "found"


def test_found_in_a_shadow_root_and_a_frame(page, save, find):
    for name in ("In nested shadow", "In closed shadow", "Shadow in frame"):
        assert find(save(name))["score"] == 1


def test_saved_elements_hold_no_private_text(send):
    send({"kind": "doclens:map"})
    text = str(send({"kind": "doclens:save"})).lower()
    for secret in ("hunter2", "typed-by-user", "written-by-user", "holiday", "my band"):
        assert secret not in text
