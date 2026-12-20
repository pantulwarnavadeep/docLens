"""Tags: marking an element by hand in the DevTools panel, and finding it again later."""

import json

import pytest

from doclens.core.evals.devtools import open_panel


@pytest.fixture
def send(browser, site, page):
    browser.worker.evaluate("() => chrome.storage.local.remove(['tags', 'healLog'])")
    return lambda message: browser.send(site, message)


@pytest.fixture
def panel(browser, send):
    with open_panel(browser) as opened:
        yield opened


def middle(page, css):
    box = page.locator(css).bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def tag(panel, css, label, **words):
    panel.pick(*middle(panel.page, css))
    panel.save(label, **words)


def statuses(panel, expected):
    """Wait for the panel to show these, since it looks again by itself after a reload."""
    body = (
        "const now = Object.fromEntries([...document.querySelectorAll('.tags > li[data-status]')]"
        ".map((li) => [li.querySelector('strong').textContent, li.dataset.status]));"
        "return JSON.stringify(now) === JSON.stringify(args[0])"
    )
    panel.wait(body, expected)
    return True


def test_five_tags_are_found_after_a_reload(browser, page, panel, send):
    wanted = {
        "Cut": "#split",
        "Ruler": "#ruler",
        "Mute second track": ".track-head[data-track=V2] button",
        "Opacity": "input[type=range]",
        "Bring in files": "#importLabel",
    }
    for label, css in wanted.items():
        tag(panel, f"{css} >> nth=0", label)
    panel.reload_page()
    assert statuses(panel, dict.fromkeys(wanted, "ready"))
    for state in send({"kind": "doclens:tag-list"})["tags"]:
        tip = send({"kind": "doclens:tag-show", "id": state["id"]})["drawn"]["tip"]
        on = (
            "([css, x, y]) => document.querySelector(css).contains(document.elementFromPoint(x, y))"
        )
        assert page.evaluate(on, [wanted[state["label"]], tip["x"], tip["y"]]), state


def test_picking_never_reaches_the_app(page, panel):
    page.evaluate("""() => {
      window.seen = [];
      for (const k of ['pointerdown', 'mousedown', 'mouseup', 'click', 'keydown'])
        document.addEventListener(k, (e) => seen.push(k), true);
    }""")
    panel.pick(*middle(page, "#open"))
    assert "Open dialog" in panel.form()
    assert page.evaluate("seen") == [] and not page.locator("#dialog").is_visible()
    panel.click("Cancel")
    page.click("#open")  # afterwards the page works as before
    assert page.evaluate("seen.length") > 0 and page.locator("#dialog").is_visible()


def test_escape_and_the_stop_button_end_picking(page, panel):
    for stop in (lambda: page.keyboard.press("Escape"), lambda: panel.click("Stop picking")):
        panel.click("Pick an element")
        panel.wait("return !!button('Stop picking', document)")
        stop()
        panel.wait("return !!button('Pick an element', document)")
        assert page.evaluate("document.querySelectorAll('doclens-guide').length") == 0


def test_a_click_the_page_makes_up_picks_nothing(page, panel):
    panel.click("Pick an element")
    panel.wait("return !!button('Stop picking', document)")
    page.evaluate(
        "document.querySelector('doclens-guide').click(); document.getElementById('split').click()"
    )
    page.wait_for_timeout(200)
    assert panel.run("return !!button('Stop picking', document)")
    panel.click("Stop picking")


def test_password_and_card_fields_cannot_be_tagged(page, panel):
    for css in ("input[type=password]", "[autocomplete=cc-number]"):
        panel.pick(*middle(page, css))
        assert "cannot be tagged" in panel.wait(
            "return document.querySelector('.error')?.textContent"
        )
        assert panel.run("return document.querySelector('.tag-form')") is None


def test_the_element_selected_in_elements_can_be_tagged(panel):
    # `inspect` is what a person does by clicking the element in the Elements panel.
    panel.run(
        "await new Promise((r) => chrome.devtools.inspectedWindow.eval("
        "'inspect(document.getElementById(\"lock\"))', r))"
    )
    panel.show()
    panel.click("Use the one selected in Elements")
    assert "Lock track" in panel.form()


def test_frames_shadow_roots_and_plain_parts_can_be_tagged(page, panel, send):
    frame = page.frame_locator("#inner").locator("#inFrame").bounding_box()
    panel.pick(frame["x"] + 5, frame["y"] + 5)
    panel.save("In a frame")
    inner = page.locator("#openHost button").first.bounding_box()
    panel.pick(inner["x"] + 5, inner["y"] + 5)
    panel.save("In a shadow root")
    area = page.locator("#timelinePanel").bounding_box()
    panel.pick(area["x"] + 500, area["y"] + 3)
    assert "#timelinePanel" in panel.form()
    panel.save("The whole panel")
    panel.reload_page()
    page.frame_locator("#inner").locator("#inFrame").wait_for()
    labels = ["In a frame", "In a shadow root", "The whole panel"]
    assert statuses(panel, dict.fromkeys(labels, "ready"))
    tags = send({"kind": "doclens:tag-list"})["tags"]
    ring = send({"kind": "doclens:tag-show", "id": tags[0]["id"]})["drawn"]["ring"]
    assert abs(ring["x"] + 3 - frame["x"]) < 1.5 and abs(ring["y"] + 3 - frame["y"]) < 1.5


def test_parts_of_the_page_without_a_control_stay_out_of_the_map(send):
    kinds = {e["kind"] for e in send({"kind": "doclens:map"})["map"]["elements"]}
    assert "area" not in kinds


def test_a_tag_that_is_gone_is_not_moved_to_the_neighbour(page, panel):
    tag(panel, "nav button:nth-of-type(2)", "Second")
    page.evaluate("document.querySelectorAll('nav button')[1].remove()")
    panel.click("Check again")
    assert statuses(panel, {"Second": "lost"})
    panel.click("Show", "Second")
    assert "not in the page" in panel.wait("return document.querySelector('.error')?.textContent")


def test_a_hidden_control_is_said_to_be_hidden(page, panel):
    page.click("#open")
    tag(panel, "#start", "Start")
    panel.reload_page()
    assert statuses(panel, {"Start": "hidden"})
    panel.click("Show", "Start")
    assert "hidden now" in panel.wait("return document.querySelector('.error')?.textContent")


def test_the_panel_looks_again_when_the_mouse_comes_back(page, panel):
    page.click("#open")
    tag(panel, "#start", "Start")
    page.evaluate("document.getElementById('dialog').classList.add('hidden')")
    assert panel.tags() == {"Start": "ready"}
    panel.run("document.documentElement.dispatchEvent(new MouseEvent('mouseenter'))")
    assert statuses(panel, {"Start": "hidden"})


def test_the_export_button_saves_a_file(browser, page, panel, tmp_path):
    tag(panel, "#split", "Cut")
    cdp = browser.context.new_cdp_session(page)
    cdp.send("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(tmp_path)})
    panel.click("Export")
    file = tmp_path / "doclens-tags-fablecut-9.9.9.json"
    for _ in range(200):
        if file.exists():
            break
        page.wait_for_timeout(25)
    cdp.send("Browser.setDownloadBehavior", {"behavior": "default"})
    cdp.detach()
    assert [t["label"] for t in json.loads(file.read_text(encoding="utf-8"))["tags"]] == ["Cut"]


def test_status_colours_survive_the_build(panel):
    tag(panel, "#split", "Cut")
    colour = "return getComputedStyle(row('Cut').querySelector(args[0])).color"
    assert panel.run(colour, ".status") != panel.run(colour, "strong")


def test_a_changed_element_is_healed_once_and_logged(browser, page, panel, send):
    tag(panel, "#split", "Cut")
    page.evaluate("document.getElementById('split').id = 'cutButton'")
    # Several looks at the same moment heal it once, and later ones keep the note.
    panel.run(
        "const tab = chrome.devtools.inspectedWindow.tabId;"
        "const message = { kind: 'doclens:relay', tab, message: { kind: 'doclens:tag-list' } };"
        "await Promise.all([1, 2, 3, 4].map(() => chrome.runtime.sendMessage(message)))"
    )
    panel.click("Check again")
    panel.wait("return row('Cut')?.innerText.includes('the tag was updated')")
    assert send({"kind": "doclens:tag-list"})["tags"][0]["healed"]
    stored = browser.worker.evaluate("() => chrome.storage.local.get(['tags', 'healLog'])")
    assert len(stored["healLog"]) == 1 and stored["healLog"][0]["element"] == "Cut"
    assert "#cutButton" in json.dumps(stored["tags"]["fablecut"]["9.9.9"])


def test_edit_and_remove(panel, send):
    tag(panel, "#split", "Cut", task="split a clip", notes="or press S")
    panel.click("Edit", "Cut")
    panel.form()
    panel.fill("Split", "split a clip", "key S")
    panel.click("Save changes")
    panel.wait("return !!row('Split')")
    (state,) = send({"kind": "doclens:tag-list"})["tags"]
    assert (state["label"], state["task"], state["notes"]) == ("Split", "split a clip", "key S")
    panel.click("Remove", "Split")
    assert panel.tags() == {"Split": "ready"}  # asks first
    panel.click("Remove this tag", "Split")
    assert statuses(panel, {})


def test_export_and_import_bring_the_tags_back(panel, send):
    tag(panel, "#split", "Cut", notes="mine")
    tag(panel, "#ruler", "Ruler")
    file = send({"kind": "doclens:tag-export"})["file"]
    assert (file["app"], file["version"], len(file["tags"])) == ("fablecut", "9.9.9", 2)
    for label in ("Cut", "Ruler"):
        panel.click("Remove", label)
        panel.click("Remove this tag", label)
    assert statuses(panel, {})
    panel.import_file(json.dumps(file))
    assert statuses(panel, {"Cut": "ready", "Ruler": "ready"})
    panel.import_file(json.dumps(file))  # the same ones again are not doubled
    panel.wait("return document.querySelector('[role=status]')?.textContent.includes('Imported 2')")
    assert len(panel.tags()) == 2


def test_bad_files_are_refused_and_change_nothing(panel, send):
    tag(panel, "#split", "Cut")
    file = send({"kind": "doclens:tag-export"})["file"]
    broken = json.loads(json.dumps(file))
    broken["tags"][0]["saved"]["locators"] = [{"by": "script", "value": "x", "matches": 1}]
    cases = {
        "not json": "not JSON",
        "[]": "not an object",
        json.dumps({"some": "file"}): "not a DocLens tags file",
        json.dumps({**file, "app": "other"}): "another app",
        json.dumps(broken): "tag 1: saved: locators 1: by",
    }
    for text, says in cases.items():
        assert says in send({"kind": "doclens:tag-import", "json": text})["error"]
    assert send({"kind": "doclens:tag-export"})["file"] == file


def test_unknown_fields_of_a_file_are_dropped(panel, send):
    tag(panel, "#split", "Cut")
    file = send({"kind": "doclens:tag-export"})["file"]
    file["tags"][0]["extra"] = file["tags"][0]["saved"]["extra"] = "<img src=x onerror=alert(1)>"
    assert send({"kind": "doclens:tag-import", "json": json.dumps(file)})["count"] == 1
    assert "extra" not in json.dumps(send({"kind": "doclens:tag-export"}))


def test_tags_belong_to_a_version_and_can_be_copied(browser, page, panel, send):
    tag(panel, "#split", "Cut")
    browser.worker.evaluate("""async () => {
      const { tags } = await chrome.storage.local.get('tags');
      await chrome.storage.local.set({ tags: { fablecut: { '9.9.8': tags.fablecut['9.9.9'] } } });
    }""")
    panel.click("Check again")
    assert statuses(panel, {}) and "Version 9.9.8 has 1 tag" in panel.text()
    panel.click("Copy to this version")
    assert statuses(panel, {"Cut": "ready"})


def test_tags_hold_no_private_text(panel):
    tag(panel, ".clip", "A clip")
    tag(panel, "[aria-label=Search]", "Search box")
    stored = json.dumps(panel.run("return chrome.storage.local.get('tags')")).lower()
    assert "a clip" in stored
    for secret in ("hunter2", "typed-by-user", "written-by-user", "holiday", "my band"):
        assert secret not in stored
