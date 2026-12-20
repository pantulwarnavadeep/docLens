"""Grading a UI map: a fault in the map must lower the score."""

from doclens.core.evals.uimap import Control, Truth, compare, render, same_name, totals

BOX = {"x": 10, "y": 10, "w": 50, "h": 20}


def element(name, **changes):
    return {
        "kind": "control",
        "name": name,
        "nameFrom": "text",
        "visible": True,
        "box": BOX,
        "role": "button",
        "nearbyText": "",
        "parentPath": [],
        **changes,
    }


def control(place, name, box=(10, 10, 50, 20)):
    return Control(place, "button", name, "button", box)


def grade(elements, places, controls, reacts=None):
    ui_map = {"elements": elements, "ms": 5, "omitted": {"overCap": 0}}
    truth = Truth({c.place: c for c in controls}, reacts or {})
    return compare("s", "desktop", ui_map, places, truth)


def test_a_full_map_scores_one():
    r = grade([element("Split")], ["0/1"], [control("0/1", "Split")])
    assert r.coverage == 1 and r.extra == 0 and not r.wrong_names and not r.wrong_boxes


def test_missing_and_wrongly_hidden_controls_lower_coverage():
    r = grade(
        [element("Split", visible=False)], ["0/1"], [control("0/1", "Split"), control("0/2", "Cut")]
    )
    assert r.coverage == 0
    assert len(r.missed) == 1 and "Cut" in r.missed[0]
    assert len(r.flagged_hidden) == 1 and r.hidden == 1


def test_wrong_name_and_wrong_place_are_reported():
    r = grade([element("Zoom")], ["0/1"], [control("0/1", "Split", (90, 10, 50, 20))])
    assert len(r.wrong_names) == 1 and len(r.wrong_boxes) == 1


def test_user_text_is_not_compared():
    r = grade([element("Clip", userContent=True)], ["0/1"], [control("0/1", "holiday.mp4")])
    assert r.names_compared == 0 and r.wrong_names == []


def test_names_match_without_icons_but_not_by_accident():
    assert same_name("✂ Split", "Split") and same_name("Split", "Split S")
    assert not same_name("Split", "Splitter") and not same_name("Zoom", "Split")
    assert not same_name("", "Split")


def test_names_with_the_users_text_cut_out():
    assert same_name("Delete “…”", "Delete “Main”") and same_name("… ▾", "holiday.mp4 ▾")
    assert not same_name("Delete “…”", "Rename “Main”")


def test_only_a_kept_tooltip_excuses_another_name():
    tip = "Ctrl-click: reset"
    r = grade(
        [element("Scale", title=tip), element("Scale")],
        ["0/1", "0/2"],
        [control("0/1", tip), control("0/2", tip)],
    )
    assert len(r.over_tooltip) == 1 and len(r.wrong_names) == 1


def test_controls_that_read_the_same_are_counted():
    three = [element("Lock"), element("Lock"), element("Lock", parentPath=["Track V1"])]
    r = grade(three, ["0/1", "0/2", "0/3"], [])
    assert len(r.look_alikes) == 2 and round(totals([r])["told_apart"], 2) == 0.33


def test_click_targets_that_are_in_no_list():
    r = grade(
        [element("Split")],
        ["0/1/0"],
        [control("0/1/0", "Split")],
        {
            "0/1": ("div bar", ["click"]),  # holds a listed control: it only passes clicks on
            "0/1/0/0": ("svg", ["click"]),  # part of one
            "0/2": ("span time", ["click"]),
        },
    )
    assert r.unlisted_clicks == ["span time (click)"]


def test_report_shows_the_total_and_the_faults():
    good = grade([element("Split")], ["0/1"], [control("0/1", "Split")])
    bad = grade([], [], [control("0/1", "Split")])
    assert totals([good, bad])["coverage"] == 0.5 and totals([good, bad])["worst_state"] == 0
    text = render([good, bad], {"app": "x"})
    assert "**1 of 2 visible controls captured (50.0%)" in text and 'button "Split"' in text
