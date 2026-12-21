"""The extension's UI map, on a page whose every control is known."""

import json

import pytest

from doclens.core.evals.uimap import compare
from doclens.core.evals.uimap_live import places_of, read_truth


@pytest.fixture
def take(browser, site, page):
    def run(**options):
        reply = browser.send(site, {"kind": "doclens:map", **options})
        assert "map" in reply, reply
        return reply if options else reply["map"]

    return run


def named(ui_map, name):
    found = [e for e in ui_map["elements"] if e["name"] == name]
    assert len(found) == 1, (name, [e["name"] for e in ui_map["elements"]])
    return found[0]


def values(element, by):
    return [x["value"] for x in element["locators"] if x["by"] == by]


def test_every_control_chrome_knows_is_captured(page, take):
    ui_map = take()
    truth = read_truth(page)
    result = compare("fixture", "", ui_map, places_of(page, ui_map["elements"]), truth)
    names = {c.name for c in truth.controls.values()}
    # The answer key itself must see into shadow roots and the frame, or it proves nothing.
    assert {"In open shadow", "In nested shadow", "In frame", "Shadow in frame"} <= names
    # Left out on purpose, or beyond the page's own reach when checked by CSS path.
    allowed = {"Password", "Card number", "In closed shadow"}
    missed = [m for m in result.missed if not any(f'"{a}"' in m for a in allowed)]
    assert missed == [] and result.flagged_hidden == []
    assert result.wrong_names == [] and result.wrong_boxes == []
    assert result.captured >= 22


def test_names_and_where_they_come_from(take):
    ui_map = take()
    split = named(ui_map, "✂ Split")
    assert split["nameFrom"] == "text" and split["title"] == "Split at playhead (S)"
    assert named(ui_map, "Lock track")["nameFrom"] == "aria"
    position = named(ui_map, "Position X")
    assert position["role"] == "spinbutton" and position["nameFrom"] == "near"
    key = named(ui_map, "◆")
    assert key["nearbyText"] == "Position X"
    assert key["parentPath"][-1] == "Transform"
    assert named(ui_map, "Opacity")["role"] == "slider"
    scale = named(ui_map, "Scale")  # not its tooltip, which is only advice
    assert scale["nameFrom"] == "near" and scale["title"] == "Ctrl-click: reset"
    assert named(ui_map, "Animate in…")["role"] == "combobox"
    assert named(ui_map, "Custom chip")["role"] == "clickable"


def test_repeated_rows_are_told_apart(take):
    mutes = [e for e in take()["elements"] if e["name"] == "Mute"]
    assert [e["parentPath"][-1] for e in mutes] == ["Track V1", "Track V2"]


def test_a_unit_after_a_field_is_not_its_name(take):
    assert named(take(), "Below")["title"] == "Quieter counts as silence"


def test_fields_in_a_repeated_strip_keep_their_own_names(take):
    ui_map = take()
    for name in ("Track pan", "Track fader"):
        assert named(ui_map, name)["parentPath"][-1] == "Track A1"
    assert named(ui_map, "Bus fader")["parentPath"][-1] == "Bus B1"
    assert "My band" not in json.dumps(ui_map)  # a name the user gave the bus


def test_hidden_text_and_clocks_do_not_name_a_panel(take):
    ui_map = take()
    plain = named(ui_map, "Plain")
    assert plain["parentPath"] == ["Tools"] and plain["nearbyText"] != "Old title"
    assert named(ui_map, "Rewind")["parentPath"] == ["Tools"]


def test_text_far_away_is_not_nearby(take):
    ui_map = take()
    assert named(ui_map, "One")["nearbyText"] == "Far heading"
    assert named(ui_map, "Seven")["nearbyText"] == ""
    assert named(ui_map, "Save")["nearbyText"] != "+ Import"


def test_states(take):
    ui_map = take()
    assert named(ui_map, "Lock track")["state"] == {"pressed": True}
    assert named(ui_map, "Save")["state"] == {"disabled": True}
    assert named(ui_map, "Color")["state"] == {"selected": True}
    assert named(ui_map, "Loop")["state"] == {"checked": True}
    assert named(ui_map, "More options")["state"] == {"expanded": False}


def test_hidden_scrolled_and_covered_controls_are_flagged_not_dropped(take):
    ui_map = take()
    for name in ("Start export", "Folded"):
        e = named(ui_map, name)
        assert e["visible"] is False and e["box"] == {"x": 0, "y": 0, "w": 0, "h": 0}
    far = named(ui_map, "Far down")
    assert far["visible"] and not far["inViewport"] and not far["covered"]
    covered = named(ui_map, "Covered")
    assert covered["visible"] and covered["inViewport"] and covered["covered"]
    split = named(ui_map, "✂ Split")
    assert split["visible"] and split["inViewport"] and not split["covered"]


def test_under_a_pinned_column_is_scrolled_away_not_covered(page, take):
    page.evaluate("""() => {
      const row = document.createElement('div');
      row.style.cssText = 'display:flex;width:200px;overflow:auto;position:fixed;right:0;bottom:0';
      const wide = 'flex:none;width:150px';
      row.innerHTML = `<button style="${wide}">First in row</button>
        <button style="flex:none;width:60px">Under the pinned</button>
        <button style="${wide};position:sticky;right:0">Pinned</button>`;
      document.getElementById('timelinePanel').append(row);
    }""")
    under = named(take(), "Under the pinned")
    assert under["visible"] and not under["inViewport"] and not under["covered"]
    page.evaluate("document.querySelector('[style*=overflow]').scrollLeft = 999")
    assert named(take(), "Under the pinned")["inViewport"]


def test_a_file_field_is_shown_as_its_label(page, take):
    field = named(take(), "+ Import")
    box = page.locator("#importLabel").bounding_box()
    assert field["tag"] == "input" and field["visible"] and not field["covered"]
    assert abs(field["box"]["x"] - box["x"]) < 1 and abs(field["box"]["w"] - box["width"]) < 1


def test_shadow_roots_and_frames(page, take):
    ui_map = take()
    assert named(ui_map, "In open shadow")["scope"] == ["#openHost"]
    assert len(named(ui_map, "In nested shadow")["scope"]) == 2
    assert named(ui_map, "In closed shadow")["scope"] == ["#closedHost"]
    inside = named(ui_map, "In frame")
    assert inside["scope"] == ["#inner"] and inside["visible"] and not inside["covered"]
    real = page.frame_locator("#inner").locator("#inFrame").bounding_box()
    assert abs(inside["box"]["x"] - real["x"]) < 1 and abs(inside["box"]["y"] - real["y"]) < 1
    assert len(named(ui_map, "Shadow in frame")["scope"]) == 2
    foreign = [e for e in ui_map["elements"] if e["kind"] == "frame" and e["name"] == "Other site"]
    assert len(foreign) == 1 and ui_map["omitted"]["foreignFrames"] == 1


def test_private_text_never_leaves_the_page(take):
    reply = take(maxChars=20000)
    everything = json.dumps(reply, ensure_ascii=False)
    for secret in ("hunter2", "4111", "typed-by-user", "written-by-user", "spoken-by-user"):
        assert secret not in everything
    assert "holiday" not in everything.lower() and "4242" not in everything
    assert "Password" not in everything and "Card number" not in everything
    assert reply["map"]["omitted"]["sensitive"] == 2
    assert named(reply["map"], "Clip")["userContent"] is True
    assert named(reply["map"], "Duplicate “…”")
    # A control inside the user's thing knows what it is in, not what that is called.
    assert named(reply["map"], "✕")["nearbyText"] == "Clip"
    assert named(reply["map"], "… ▾")
    assert named(reply["map"], "↻")["nearbyText"] == "… is offline"


def test_locators_in_order_and_how_sure_they_are(take):
    ui_map = take()
    save = named(ui_map, "Save")
    assert [x["by"] for x in save["locators"]][:2] == ["role", "testid"]
    assert values(save, "testid") == ["save-button"]
    assert values(named(ui_map, "✂ Split"), "css") == ["#split"]
    assert values(named(ui_map, "Color"), "css") == ['button[data-tab="color"]']
    deletes = [e for e in ui_map["elements"] if e["name"] == "Delete"]
    assert [x["matches"] for e in deletes for x in e["locators"] if x["by"] == "role"] == [2, 2]
    assert len({values(e, "css")[0] for e in deletes}) == 2
    assert values(named(ui_map, "In open shadow"), "xpath") == []


def test_a_change_gives_a_new_revision_and_shows_the_dialog(page, take):
    first, again = take(), take()
    assert again["revision"] == first["revision"]
    page.click("#open")
    after = take()
    assert after["revision"] == first["revision"] + 1
    start = named(after, "Start export")
    assert start["visible"] and start["parentPath"][-1] == "Export"


def test_short_form_fits_its_budget_and_puts_usable_controls_first(take):
    full = take(maxChars=20000)["compact"]
    lines = full["text"].splitlines()
    assert full["left"] == 0 and len(lines) == full["shown"]
    hidden = [i for i, line in enumerate(lines) if "[hidden]" in line]
    assert hidden and min(hidden) > max(i for i, x in enumerate(lines) if "✂ Split" in x)
    assert any('button "Delete"' in x and x.endswith("x2") for x in lines)
    small = take(maxChars=500)["compact"]
    assert len(small["text"]) <= 500 and small["left"] >= small["usableLeft"] > 0
    assert full["usableLeft"] == 0


def test_a_canvas_gets_the_apps_word_for_it(take):
    ruler = named(take(), "Time ruler")
    assert ruler["kind"] == "canvas" and ruler["nameFrom"] == "app"


def test_an_unknown_page_gives_no_map(browser, site):
    browser.page.goto(f"{site}/frame.html")
    reply = browser.send(site, {"kind": "doclens:map"})
    assert reply == {"error": "this page is not a known app"}
