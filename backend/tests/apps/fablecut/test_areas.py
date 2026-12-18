import pytest

from doclens.apps.fablecut.areas import AREAS, GENERAL, classify_area


@pytest.mark.parametrize(
    ("breadcrumb", "area"),
    [
        (("Keyboard shortcuts", "Source monitor"), "monitor"),
        (("Keyboard shortcuts", "Tracking"), "motion"),  # not "tracks"
        (("Keyboard shortcuts", "Transcript"), "transcript"),
        (("Keyboard shortcuts", "Audio"), "audio"),
        (("FableCut manual", "project.json schema", "Color"), "color"),
        (("FableCut manual", "Export"), "export"),
    ],
)
def test_own_heading_decides(breadcrumb, area):
    # The text leans elsewhere; the heading still wins.
    assert classify_area(breadcrumb, "tracks clips trim split ripple timeline") == area


def test_without_a_matching_heading_the_text_decides():
    text = "Drag the volume line. Fades and crossfades use the mixer."
    assert classify_area(("FableCut README", "Features", "Editing"), text) == "audio"


def test_parent_headings_weigh_more_than_text():
    # "Export" in the path (3) beats one "clip" in the text (1).
    assert classify_area(("FableCut README", "Export", "Notes"), "a clip") == "export"


def test_weak_evidence_is_general():
    assert classify_area(("FableCut README", "Notes"), "It runs locally.") == GENERAL
    assert classify_area(("Notes",), "one clip") == GENERAL  # a score of 1 is not enough


def test_ties_go_to_the_area_listed_first():
    tied = classify_area(("Shapes and transforms",), "")
    assert tied == "inspector" and AREAS.index("inspector") < AREAS.index("motion")


def test_result_is_always_a_known_area():
    assert classify_area((), "") in AREAS
