"""FableCut's expected UI, read by parsers from the clone. No model writes it.

| Parser | Finds | Confidence |
|---|---|---|
| `index.html` controls | buttons, tabs, fields, dialogs | 0.9 id, 0.8 data-*, 0.6 position |
| `index.html` `#helpOverlay` | keyboard shortcuts | 0.9 |
| `app.js` menu builders | right-click menu items | 0.6 |
| `app.js` Inspector templates | Inspector sections | 0.7 |
| `controls.toml` | controls app.js builds at run time (track headers), reviewed by hand | 0.7 |

Command search (Ctrl/Cmd+K) lists the page's own buttons, tabs, settings,
Inspector sections and shortcuts at run time, so it adds no controls of its own.

An entry's label is its accessible name as the browser computes it from the
static markup (aria-label, then label or text, then title), shortened to the
settings label for Settings rows. `destructive.toml` decides which entries are
destructive.
"""

import html
import re
import tomllib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from lxml import html as lxml_html

from doclens.apps.fablecut.areas import GENERAL, classify_area
from doclens.apps.fablecut.sources import APP, Repo, SourceError
from doclens.core.registry import Registry
from doclens.core.registry.keys import looks_like_keys
from doclens.core.schemas import ElementType, UIEntry

HERE = Path(__file__).parent
CONTROLS_FILE = HERE / "controls.toml"
DESTRUCTIVE_FILE = HERE / "destructive.toml"

_AREA_BY_ID = {
    "timelinePanel": "timeline",
    "monitorPanel": "monitor",
    "scopesPanel": "color",
    "importUrlOverlay": "media",
    "projectsOverlay": "projects",
    "exportSetup": "export",
    "exportQueue": "export",
    "exportOverlay": "export",
    "settingsOverlay": "settings",
    "cmdkOverlay": "search",
}
_AREA_BY_CLASS = {"bin": "media", "inspector": "inspector"}
_TOPIC_AREA = {"topbar", "inspector"}
"""Containers holding controls for many areas: the control's own name decides."""
_TAB_BARS = {"sideTabs", "binTabs", "binSubTabs", "wsSwitch"}

_MENUS = {
    "showTrackCtxMenu": ("track", "Right-click an empty track header"),
    "showClipCtxMenu": ("clip", "Right-click a clip"),
    "showMediaMenu": ("media", "Right-click a media item in the Project bin"),
    "showSequenceMenu": ("sequence", "Right-click a sequence in the bin"),
    "showCompMenu": ("comp", "Right-click a composition in the bin"),
    "openProjectTabMenu": ("project-tab", "Right-click the Project tab"),
}
"""Menu builders in app.js and how a person opens each menu."""

_TOOLTIP_KEYS = re.compile(r"\(([^()]{1,24})\)")
_FUNCTION = re.compile(r"^function (\w+)\(", re.M)
_STRING = r'"(?:[^"\\]|\\.)*"|`(?:[^`\\]|\\.)*`'
_CONDITION = r"[^\"`,;]*?\?\s*"
_ITEM_CALL = re.compile(
    rf"\bitem\(\s*(?:{_CONDITION})?(?P<a>{_STRING})(?:\s*:\s*(?P<b>{_STRING}))?"
    rf"(?:\s*,\s*(?P<keys>{_STRING}))?"
)
_TEXT_ASSIGN = re.compile(rf"\.textContent\s*=\s*(?P<a>{_STRING})")
_INSPECTOR_HEAD = re.compile(r'class="insp-section"[^>]*>\s*<h3>([^<$]+)</h3>')
_INSPECTOR_ROW = re.compile(r'\brow\("([^"]+)"')
_DATA_ATTRIBUTE = re.compile(r'\b(data-[a-z][\w-]*)="([\w-]+)"')


def build_registry(repo: Repo) -> Registry:
    page = repo.read("index.html")
    script = repo.read("app.js")
    tree = lxml_html.fromstring(page)
    notes: list[str] = []
    entries = [
        *html_entries(repo, tree, notes),
        *shortcut_entries(repo, tree),
        *menu_entries(repo, script, notes),
        *inspector_entries(repo, script),
        *inspector_row_entries(repo, script, notes),
        *control_file_entries(repo, script),
    ]
    rules = load_destructive_rules()
    entries = [
        UIEntry.model_validate({**e.model_dump(), "destructive": rules.matches(e)}) for e in entries
    ]
    duplicates = [ui_id for ui_id, n in Counter(e.ui_id for e in entries).items() if n > 1]
    if duplicates:
        raise SourceError(f"registry ids are not unique: {', '.join(sorted(duplicates))}")
    return Registry(APP, repo.version, entries, notes)


# --- index.html ---------------------------------------------------------------

_CONTROL_XPATH = (
    "//body//button | //body//select | //body//textarea | //body//summary"
    " | //body//input[not(@type='hidden') and not(@type='file')]"
)


def html_entries(repo: Repo, tree, notes: list[str]) -> list[UIEntry]:
    entries = []
    unnamed = 0
    ids: Counter[str] = Counter()
    for element in tree.xpath(_CONTROL_XPATH):
        if element.xpath("ancestor::*[@id='helpKeys']"):
            continue
        label = control_label(element, tree)
        if not label:
            unnamed += 1
            continue
        title = _squash(element.get("title") or "")
        description = title if title and _norm(title) != _norm(label) else None
        selector, confidence = control_selector(element, tree)
        ui_id = element.get("id") or _derived_id(element, label)
        ids[ui_id] += 1
        if ids[ui_id] > 1:  # two controls share a data attribute: number them in page order
            ui_id += f"-{ids[ui_id]}"
        dialog = _dialog_title(element)
        area = _area(element, label, description)
        entries.append(
            UIEntry(
                app=APP,
                version=repo.version,
                source_url=repo.blob("index.html", f"L{element.sourceline}"),
                ui_id=ui_id,
                label=label,
                element_type=_element_type(element),
                area=area,
                description=description,
                menu_path=[dialog, label] if dialog else None,
                shortcut=_tooltip_keys(title),
                expected_selector=selector,
                confidence=confidence,
                source="index.html",
            )
        )
    for overlay in tree.xpath("//body/div[contains(concat(' ', @class, ' '), ' overlay ')][@id]"):
        heading = overlay.xpath(".//h2")
        if not heading:
            continue
        label = _squash(heading[0].text_content())
        if not label:
            continue
        entries.append(
            UIEntry(
                app=APP,
                version=repo.version,
                source_url=repo.blob("index.html", f"L{overlay.sourceline}"),
                ui_id=overlay.get("id"),
                label=label,
                element_type=ElementType.DIALOG,
                area=_AREA_BY_ID.get(overlay.get("id"), GENERAL),
                expected_selector=f"#{overlay.get('id')}",
                confidence=0.9,
                source="index.html",
            )
        )
    if unnamed:
        notes.append(f"{unnamed} controls in index.html have no name in the markup (skipped)")
    return entries


def control_label(element, tree) -> str:
    """The accessible name the static markup gives, or "" if it gives none."""
    labelled_by = element.get("aria-labelledby")
    if labelled_by:
        parts = [_text(tree.get_element_by_id(i, None)) for i in labelled_by.split()]
        name = _squash(" ".join(p for p in parts if p))
        if name:
            return name
    name = _squash(element.get("aria-label") or "")
    if name:
        return name
    if element.tag in ("input", "select", "textarea"):
        row = element.xpath("ancestor::label[1]")
        if row:
            short = row[0].xpath(".//*[contains(@class, 'settings-label')]")
            name = _text(short[0] if short else row[0])
        elif element.get("id"):
            target = element.get("id")
            label = tree.xpath(f"//label[@for='{target}']")
            name = _text(label[0]) if label else ""
        if not name and element.get("type") in ("button", "submit"):
            name = element.get("value", "")
        name = _squash(name or "")
        return name or _short_title(element.get("title") or element.get("placeholder") or "")
    return _squash(_text(element)) or _short_title(element.get("title") or "")


def _short_title(title: str) -> str:
    """A tooltip's name part: "Selection tool (V) — move and trim clips" -> "Selection tool"."""
    title = _squash(title)
    short = re.split(r" — | \u2013 |: |\. ", title)[0]
    short = re.sub(r"\s*\([^()]*\)\s*$", "", short).strip()
    return short or title


def _text(element) -> str:
    """Visible text, leaving out form controls' own text and aria-hidden parts."""
    if element is None:
        return ""
    parts: list[str] = []

    def walk(node) -> None:
        if not isinstance(node.tag, str):
            return
        if node.get("aria-hidden") == "true" or node.tag in (
            "select",
            "option",
            "textarea",
            "script",
            "style",
            "svg",
        ):
            if node.tail:
                parts.append(node.tail)
            return
        if node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
        if node.tail and node is not element:
            parts.append(node.tail)

    walk(element)
    return _squash(" ".join(parts))


def control_selector(element, tree) -> tuple[str, float]:
    """A CSS selector for the element and how far it can be trusted."""
    if element.get("id"):
        return f"#{element.get('id')}", 0.9
    anchor = element.xpath("ancestor::*[@id][1]")
    scope = f"#{anchor[0].get('id')} " if anchor else ""
    root = anchor[0] if anchor else tree
    attribute = _unique_data_attribute(element, root)
    if attribute:
        name, value = attribute
        return f'{scope}{element.tag}[{name}="{value}"]', 0.8
    # by position under the nearest element with an id
    steps = []
    node = element
    while node is not root and node.getparent() is not None:
        parent = node.getparent()
        same_tag = [c for c in parent if c.tag == node.tag]
        steps.append(f"{node.tag}:nth-of-type({same_tag.index(node) + 1})")
        node = parent
    path = " > ".join(reversed(steps))
    return (f"{scope.strip()} > {path}" if scope else path), 0.6


def _unique_data_attribute(element, root) -> tuple[str, str] | None:
    """A data-* attribute whose value no other element of this tag has under `root`."""
    for name, value in sorted(element.attrib.items()):
        if not name.startswith("data-") or not value or '"' in value:
            continue
        if len(root.xpath(f".//{element.tag}[@{name}=$v]", v=value)) == 1:
            return name, value
    return None


def _derived_id(element, label: str) -> str:
    anchor = element.xpath("ancestor::*[@id][1]")
    root = anchor[0] if anchor else element.getroottree().getroot()
    attribute = _unique_data_attribute(element, root)
    if attribute:
        name, value = attribute
        return f"{name[5:]}:{value}"
    prefix = anchor[0].get("id") if anchor else "page"
    return f"{prefix}:{_slug(label)[:40].strip('-')}"


def _element_type(element) -> ElementType:
    if element.tag == "select":
        return ElementType.DROPDOWN
    if element.tag == "textarea":
        return ElementType.TEXT_FIELD
    if element.tag == "input":
        kind = element.get("type", "text")
        if kind == "checkbox":
            return ElementType.CHECKBOX
        if kind == "range":
            return ElementType.SLIDER
        if kind in ("button", "submit", "reset"):
            return ElementType.BUTTON
        if kind in ("radio", "color"):
            return ElementType.OTHER
        return ElementType.TEXT_FIELD
    parent = element.getparent()
    if element.get("role") == "tab" or (parent is not None and parent.get("id") in _TAB_BARS):
        return ElementType.TAB
    return ElementType.BUTTON


def _dialog_title(element) -> str | None:
    overlay = element.xpath("ancestor::div[contains(concat(' ', @class, ' '), ' overlay ')][1]")
    if not overlay:
        return None
    heading = overlay[0].xpath(".//h2")
    return _squash(heading[0].text_content()) if heading else overlay[0].get("id")


def _area(element, label: str, description: str | None) -> str:
    container = GENERAL
    for ancestor in element.iterancestors():
        if ancestor.get("id") in _AREA_BY_ID:
            return _AREA_BY_ID[ancestor.get("id")]
        classes = set((ancestor.get("class") or "").split())
        hit = next((_AREA_BY_CLASS[c] for c in classes if c in _AREA_BY_CLASS), None)
        if hit:
            container = hit
            break
        if "topbar" in classes:
            break
    topic = classify_area((label,), description or "")
    if container == GENERAL or container in _TOPIC_AREA:
        return topic if topic != GENERAL else container
    return container


def _tooltip_keys(title: str) -> str | None:
    for match in _TOOLTIP_KEYS.finditer(title):
        if looks_like_keys(match.group(1)):
            return match.group(1)
    return None


# --- keyboard shortcuts ---------------------------------------------------------


def shortcut_entries(repo: Repo, tree) -> list[UIEntry]:
    entries = []
    seen: Counter[str] = Counter()
    for group in tree.xpath('//*[@id="helpOverlay"]//section[contains(@class, "keys-sec")]'):
        section = _squash(group.findtext("h3", ""))
        for row in group.xpath(".//tr"):
            cells = row.xpath("./td")
            if len(cells) != 2 or not cells[0].xpath(".//kbd"):
                continue  # a mouse gesture, not a key
            keys = _squash(cells[0].text_content())
            action = _squash(cells[1].text_content())
            label = re.split(r" — |; |\. ", action)[0][:70]
            ui_id = f"key:{_slug(section)}:{_slug(keys) or 'keys'}"
            seen[ui_id] += 1
            if seen[ui_id] > 1:
                ui_id += f"-{seen[ui_id]}"
            entries.append(
                UIEntry(
                    app=APP,
                    version=repo.version,
                    source_url=repo.blob("index.html", f"L{row.sourceline}"),
                    ui_id=ui_id,
                    label=label,
                    element_type=ElementType.SHORTCUT,
                    area=classify_area((section,), action),
                    description=action if action != label else None,
                    menu_path=["Keyboard shortcuts", section],
                    shortcut=keys,
                    confidence=0.9,
                    source="index.html#helpOverlay",
                )
            )
    return entries


# --- app.js ---------------------------------------------------------------------


def menu_entries(repo: Repo, script: str, notes: list[str]) -> list[UIEntry]:
    entries = []
    unmapped = []
    for name, start, body in _functions(script):
        if 'className = "ctx-menu' not in body:
            continue
        if name not in _MENUS:
            unmapped.append(name)
            continue
        key, opened_by = _MENUS[name]
        seen = set()
        for pattern in (_ITEM_CALL, _TEXT_ASSIGN):
            for match in pattern.finditer(body):
                keys = _js_string(match.groupdict().get("keys") or "")
                shortcut = keys if keys and looks_like_keys(keys) else None
                for group in ("a", "b"):
                    label = _js_string(match.groupdict().get(group) or "")
                    if not label or label in seen:
                        continue
                    seen.add(label)
                    line = script.count("\n", 0, start + match.start()) + 1
                    entries.append(
                        UIEntry(
                            app=APP,
                            version=repo.version,
                            source_url=repo.blob("app.js", f"L{line}"),
                            ui_id=f"ctx:{key}:{_slug(label)}",
                            label=label,
                            element_type=ElementType.MENU_ITEM,
                            area=classify_area((label,), opened_by),
                            menu_path=[opened_by, label],
                            shortcut=shortcut,
                            confidence=0.6,
                            source="app.js menus",
                        )
                    )
    if unmapped:
        notes.append("menu builders without a known way to open them: " + ", ".join(unmapped))
    return entries


def inspector_entries(repo: Repo, script: str) -> list[UIEntry]:
    entries, seen = [], set()
    for match in _INSPECTOR_HEAD.finditer(script):
        label = _squash(html.unescape(match.group(1)))
        if label in seen:
            continue
        seen.add(label)
        line = script.count("\n", 0, match.start()) + 1
        entries.append(
            UIEntry(
                app=APP,
                version=repo.version,
                source_url=repo.blob("app.js", f"L{line}"),
                ui_id=f"insp:{_slug(label)}",
                label=label,
                element_type=ElementType.SECTION,
                area="inspector",
                menu_path=["Inspector", label],
                confidence=0.7,
                source="app.js inspector",
            )
        )
    return entries


def inspector_row_entries(repo: Repo, script: str, notes: list[str]) -> list[UIEntry]:
    """Labelled rows inside Inspector sections: `row("Gain", `<input data-k="gain" ...>`)`.

    A row belongs to the last section heading before it in the same function.
    """
    entries, seen, orphans = [], set(), 0
    for _, start, body in _functions(script):
        if "insp-section" not in body:
            continue
        marks = [(m.start(), "head", m) for m in _INSPECTOR_HEAD.finditer(body)]
        marks += [(m.start(), "row", m) for m in _INSPECTOR_ROW.finditer(body)]
        section = None
        for offset, kind, match in sorted(marks, key=lambda mark: mark[0]):
            if kind == "head":
                section = _squash(html.unescape(match.group(1)))
                continue
            label = _squash(html.unescape(match.group(1)))
            if section is None:
                orphans += 1
                continue
            ui_id = f"insp:{_slug(section)}:{_slug(label)}"
            if ui_id in seen:
                continue
            seen.add(ui_id)
            control = _DATA_ATTRIBUTE.search(body, match.end(), match.end() + 400)
            line = script.count("\n", 0, start + offset) + 1
            entries.append(
                UIEntry(
                    app=APP,
                    version=repo.version,
                    source_url=repo.blob("app.js", f"L{line}"),
                    ui_id=ui_id,
                    label=label,
                    element_type=ElementType.OTHER,
                    area="inspector",
                    menu_path=["Inspector", section, label],
                    expected_selector=(
                        f'#inspector [{control.group(1)}="{control.group(2)}"]' if control else None
                    ),
                    confidence=0.6,
                    source="app.js inspector rows",
                )
            )
    if orphans:
        notes.append(f"{orphans} Inspector rows sit outside a section heading (skipped)")
    return entries


def control_file_entries(repo: Repo, script: str) -> list[UIEntry]:
    data = tomllib.loads(CONTROLS_FILE.read_text(encoding="utf-8"))
    entries = []
    for item in data["control"]:
        anchor = item["anchor"]
        at = script.find(anchor)
        if at < 0:
            raise SourceError(f"controls.toml: {anchor!r} is no longer in app.js")
        line = script.count("\n", 0, at) + 1
        entries.append(
            UIEntry(
                app=APP,
                version=repo.version,
                source_url=repo.blob("app.js", f"L{line}"),
                ui_id=item["ui_id"],
                label=item["label"],
                element_type=ElementType(item["type"]),
                area=item["area"],
                description=item.get("description"),
                expected_selector=item.get("selector"),
                confidence=0.7,
                source="controls.toml",
            )
        )
    return entries


def selector_defaults() -> dict[str, str]:
    """Values for `{name}` placeholders in selectors, such as the track to look at."""
    return dict(tomllib.loads(CONTROLS_FILE.read_text(encoding="utf-8")).get("defaults", {}))


def _functions(script: str):
    """(name, start offset, body) of each top-level function (body ends at a line "}")."""
    for match in _FUNCTION.finditer(script):
        end = script.find("\n}\n", match.end())
        end = len(script) if end < 0 else end + 2
        yield match.group(1), match.start(), script[match.start() : end]


def _js_string(literal: str) -> str:
    if len(literal) < 2:
        return ""
    text = literal[1:-1]
    if literal[0] == "`":
        text = re.sub(r"\s*\(\$\{[^}]*\}\)", "", text)  # "Find timeline instances (${uses})"
        if "${" in text:
            return ""  # built from data, not a fixed label
    text = re.sub(r"<[^>]+>", "", text.replace('\\"', '"'))
    return _squash(html.unescape(text))


# --- destructive rules ------------------------------------------------------------


@dataclass(frozen=True)
class DestructiveRules:
    destructive: tuple[re.Pattern[str], ...]
    safe: tuple[re.Pattern[str], ...]

    def matches(self, entry: UIEntry) -> bool:
        text = f"{entry.label} {entry.description or ''}"
        if any(p.search(text) for p in self.safe):
            return False
        return any(p.search(text) for p in self.destructive)


def load_destructive_rules(path: Path = DESTRUCTIVE_FILE) -> DestructiveRules:
    data = tomllib.loads(path.read_text(encoding="utf-8"))

    def compile_all(key: str) -> tuple[re.Pattern[str], ...]:
        return tuple(re.compile(rule["pattern"], re.I) for rule in data.get(key, []))

    return DestructiveRules(compile_all("destructive"), compile_all("safe"))


# --- helpers ------------------------------------------------------------------------


def _squash(text: str) -> str:
    return " ".join(text.split())


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# --- what the CLI needs ---------------------------------------------------------------


def registry_for(root: Path) -> Registry:
    from doclens.apps.fablecut.sources import open_repo

    return build_registry(open_repo(root))


def coverage_docs(root: Path) -> tuple[str, list[tuple[str, str]]]:
    """User documentation that names controls, as (url, markdown), and what it covers."""
    from doclens.apps.fablecut.sources import open_repo, readme_units
    from doclens.core.schemas import Audience

    units = [u for u in readme_units(open_repo(root)) if u.audience == Audience.USER]
    note = (
        f"Tasks are list items in the user sections of README.md ({len(units)} sections). "
        "CLAUDE.md is written for agents, the changelog records changes, and the Studio "
        "guide covers a different app, so none of them is counted."
    )
    return note, [(u.url, u.markdown) for u in units]


def live_skip(entry: UIEntry) -> str | None:
    """Why an entry cannot be checked on a freshly opened, empty project."""
    if entry.source == "app.js inspector rows":
        return "shown only for a selected clip"
    if entry.ui_id == "timeline:clip":
        return "an empty project has no clip"
    return None
