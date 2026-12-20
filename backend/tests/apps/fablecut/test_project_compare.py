"""Telling a changed FableCut project from one that was only loaded again."""

from doclens.apps.fablecut.explore import comparable


def project(*groups, start=0, revision=1):
    clips = [{"id": n, "start": start, "linkGroup": g} for n, g in enumerate(groups)]
    return {"revision": revision, "clips": clips}


def test_loading_again_is_no_change():
    before = comparable(project("lg_a", "lg_a", None, "lg_b"))
    assert comparable(project("lg_x", "lg_x", None, "lg_y", revision=7)) == before


def test_moving_or_unlinking_a_clip_is_a_change():
    before = comparable(project("lg_a", "lg_a", None))
    assert comparable(project("lg_a", "lg_a", None, start=1)) != before
    assert comparable(project("lg_a", None, None)) != before
    assert comparable(project("lg_a", "lg_b", None)) != before
