"""What is really on the page, read from Chrome itself to check the extension's UI map.

Three Chrome DevTools Protocol sources, none of them used by the extension:

- the accessibility tree says which elements are controls, and what they are called;
- a DOM snapshot says which are laid out, and where;
- the event listeners say what else reacts to a click.

Elements are compared by their place in the page (child numbers from the top, through
shadow roots and frames), so a match never depends on names or selectors.
"""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from doclens.core.evals.uimap import Control, Truth

CONTROL_ROLES = frozenset(
    "button link tab menuitem menuitemcheckbox menuitemradio checkbox radio switch option slider "
    "spinbutton textbox searchbox combobox listbox treeitem scrollbar ColorWell Date DateTime "
    "InputTime MenuListPopup PopUpButton ToggleButton DisclosureTriangle "
    "DisclosureTriangleGrouped".lower().split()
)
CLICK_EVENTS = frozenset({"click", "mousedown", "pointerdown", "dblclick", "contextmenu"})

# The same place, worked out in the page for an element of the UI map: its scope and
# CSS path are followed from the top document. Null: closed shadow root, or not found.
_PLACES = """(items) => items.map(([scope, css]) => {
  try {
    let root = document;
    for (const step of scope) {
      const host = root.querySelector(step);
      root = host.contentDocument || host.shadowRoot;
    }
    const all = root.querySelectorAll(css);
    if (all.length !== 1) return null;
    const path = [];
    for (let e = all[0]; e; ) {
      if (e.parentElement) {
        path.unshift([...e.parentElement.children].indexOf(e));
        e = e.parentElement;
        continue;
      }
      const top = e.getRootNode();
      path.unshift([...top.children].indexOf(e));
      if (top.host) { path.unshift('s'); e = top.host; }
      else {
        e = top.defaultView && top.defaultView.frameElement;
        if (e) path.unshift('f');
      }
    }
    return path.join('/');
  } catch { return null; }
})"""


@dataclass
class _Node:
    place: str
    tag: str
    box: tuple[float, float, float, float] | None
    shown: bool
    attributes: dict[str, str] = field(default_factory=dict)


def places_of(page: Any, elements: list[Mapping[str, Any]]) -> list[str | None]:
    """Where each element of a UI map is, by its own CSS locator."""
    items = [
        [e["scope"], next(x["value"] for x in e["locators"] if x["by"] == "css")] for e in elements
    ]
    return page.evaluate(_PLACES, items)


def read_truth(page: Any) -> Truth:
    cdp = page.context.new_cdp_session(page)
    try:
        cdp.send("Accessibility.enable")
        nodes = _laid_out(cdp)
        controls: dict[str, Control] = {}
        for frame in _frames(cdp.send("Page.getFrameTree")["frameTree"]):
            tree = cdp.send("Accessibility.getFullAXTree", {"frameId": frame})["nodes"]
            for ax in tree:
                role = str((ax.get("role") or {}).get("value", "")).lower()
                node = nodes.get(ax.get("backendDOMNodeId"))
                if ax.get("ignored") or role not in CONTROL_ROLES or node is None:
                    continue
                if node.shown and node.box and node.tag != "doclens-guide":
                    name = str((ax.get("name") or {}).get("value") or "")
                    controls[node.place] = Control(node.place, role, name, node.tag, node.box)
        root = cdp.send("DOM.getDocument", {"depth": 0})["root"]
        handle = cdp.send("DOM.resolveNode", {"backendNodeId": root["backendNodeId"]})["object"]
        listeners = cdp.send(
            "DOMDebugger.getEventListeners",
            {"objectId": handle["objectId"], "depth": -1, "pierce": True},
        )["listeners"]
        reacts: dict[str, set[str]] = defaultdict(set)
        tags = {}
        for listener in listeners:
            node = nodes.get(listener.get("backendNodeId"))
            if listener["type"] in CLICK_EVENTS and node and node.shown and node.box:
                reacts[node.place].add(listener["type"])
                mark = node.attributes.get("id") or node.attributes.get("class") or ""
                tags[node.place] = f"{node.tag} {mark}".strip()
        return Truth(controls, {p: (tags[p], sorted(kinds)) for p, kinds in reacts.items()})
    finally:
        cdp.detach()


def _frames(tree: Mapping[str, Any]) -> list[str]:
    below = [f for child in tree.get("childFrames", []) for f in _frames(child)]
    return [tree["frame"]["id"], *below]


def _places(cdp: Any) -> dict[int, str]:
    """Backend node id -> place, for every element, also in closed shadow roots and frames."""
    out: dict[int, str] = {}

    def visit(node: Mapping[str, Any], place: str) -> None:
        if node["nodeType"] == 1:
            out[node["backendNodeId"]] = place
        children = [c for c in node.get("children", []) if c["nodeType"] == 1]
        for n, child in enumerate(children):
            visit(child, f"{place}/{n}".lstrip("/"))
        for root in node.get("shadowRoots", []):
            visit(root, f"{place}/s")
        if "contentDocument" in node:
            visit(node["contentDocument"], f"{place}/f")

    visit(cdp.send("DOM.getDocument", {"depth": -1, "pierce": True})["root"], "")
    return out


def _laid_out(cdp: Any) -> dict[int, _Node]:
    """Every element by its backend node id, with its place, box and whether it is shown."""
    places = _places(cdp)
    shot = cdp.send("DOMSnapshot.captureSnapshot", {"computedStyles": ["opacity", "visibility"]})
    strings, documents = shot["strings"], shot["documents"]
    text = lambda i: strings[i] if i >= 0 else ""  # noqa: E731
    clear: set[str] = set()
    """Places of see-through elements: nothing inside them is seen either."""
    out: dict[int, _Node] = {}
    for document in documents:
        nodes, layout = document["nodes"], document["layout"]
        for i, bounds, styles in zip(
            layout["nodeIndex"], layout["bounds"], layout["styles"], strict=True
        ):
            place = places.get(nodes["backendNodeId"][i])
            if place is None:  # text, or a pseudo-element
                continue
            opacity, visibility = (text(s) for s in styles)
            if opacity == "0":
                clear.add(place)
            pairs = nodes["attributes"][i]
            keep = {
                text(k): text(v)
                for k, v in zip(pairs[::2], pairs[1::2], strict=True)
                if text(k) in ("id", "class")
            }
            box = tuple(bounds) if bounds[2] >= 1 and bounds[3] >= 1 else None
            tag = text(nodes["nodeName"][i]).lower()
            out[nodes["backendNodeId"][i]] = _Node(place, tag, box, visibility == "visible", keep)
    for node in out.values():
        parts = node.place.split("/")
        if any("/".join(parts[:n]) in clear for n in range(1, len(parts) + 1)):
            node.shown = False
    return out
