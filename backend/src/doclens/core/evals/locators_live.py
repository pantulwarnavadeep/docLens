"""Save elements of a live page, change the page, and check what the extension finds.

The test keeps hold of the elements themselves, in the page's own world, so it knows
which one is which whatever happens to ids, labels and order. After a reload the
elements are new objects; there the same place in the page with the same content counts
as the same element, and anything else is left out and counted as unknown.

Every change is undone afterwards, so the walk through the app can go on.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from doclens.core.evals.locators import Answer

Send = Callable[[Mapping[str, Any]], dict[str, Any]]

_HELPERS = r"""
const at = (item) => {
  if (!item) return null;
  try {
    let root = document;
    for (const step of item[0]) {
      const host = root.querySelector(step);
      root = host.contentDocument || host.shadowRoot;
    }
    const all = root.querySelectorAll(item[1]);
    return all.length === 1 ? all[0] : null;
  } catch { return null; }
};
const placeOf = (e) => {
  const path = [];
  while (e) {
    if (e.parentElement) {
      path.unshift([...e.parentElement.children].indexOf(e));
      e = e.parentElement;
      continue;
    }
    const top = e.getRootNode();
    path.unshift([...top.children].indexOf(e));
    path.unshift(top.host ? 's' : 'f');
    e = top.host || (top.defaultView && top.defaultView.frameElement);
  }
  return path.join('/');
};
const standsAt = (place) => {
  let root = null;
  let e = null;
  for (const step of place.split('/')) {
    if (step === 'f') root = e ? e.contentDocument : document;
    else if (step === 's') root = e.shadowRoot;
    else { e = (root || e).children[Number(step)]; root = null; }
    if (!e && !root) return null;
  }
  return e;
};
const looks = (e) => [e.localName, e.id, e.getAttribute('type'), e.getAttribute('title'),
  e.getAttribute('aria-label'), (e.textContent || '').trim().slice(0, 80)].join('|');
const everything = (root = document, out = []) => {
  for (const e of root.querySelectorAll('*')) {
    out.push(e);
    if (e.shadowRoot) everything(e.shadowRoot, out);
  }
  return out;
};
"""

_HOLD = (
    "(items) => {"
    + _HELPERS
    + """
  window.__held = items.map(at);
  window.__touched = new Set();
  return window.__held.map((e) => e && [placeOf(e), looks(e)]);
}"""
)
_HOLD_AGAIN = (
    "(ids) => {"
    + _HELPERS
    + """
  window.__touched = new Set();
  window.__held = ids.map((id) => {
    const e = id && standsAt(id[0]);
    return e && looks(e) === id[1] ? e : null;
  });
}"""
)
_GRADE = (
    "([found, saved]) => {"
    + _HELPERS
    + """
  return window.__held.map((e, i) => {
    const byCss = at(saved[i]);
    return {
      truth: !e ? 'unknown' : e.isConnected ? 'here' : 'gone',
      same: !!e && at(found[i]) === e,
      css: !byCss ? 'none' : byCss === e ? 'right' : 'wrong',
      touched: window.__touched.has(i),
    };
  });
}"""
)

_CHANGES = {
    # What a new build may do: other ids and data attributes, with the references to them.
    "ids": """
  const refs = ['for', 'aria-labelledby', 'aria-controls', 'aria-describedby'];
  for (const e of everything()) {
    for (const a of [...e.attributes]) {
      const named = a.name === 'id' || a.name === 'name' || a.name.startsWith('data-');
      if (!(named || refs.includes(a.name)) || !a.value) continue;
      if (e === document.documentElement || e === document.body) continue;
      if (keep.includes(a.name) || keep.includes(a.value)) continue;
      const before = a.value;
      const after = before.split(/\\s+/).map((v) => (keep.includes(v) ? v : `v2-${v}`)).join(' ');
      e.setAttribute(a.name, after);
      undo.push(() => e.setAttribute(a.name, before));
    }
  }""",
    # A box around each control, and a new control of the same sort before the first one.
    "moved": """
  const parents = new Set();
  held.forEach((e) => {
    if (!e || !e.parentNode || /^(tr|td|th|option|summary|li)$/.test(e.localName)) return;
    const parent = e.parentNode;
    // Not inside a label: that would make the label speak for the new control.
    if (!parents.has(parent) && !parent.closest?.('label')) {
      parents.add(parent);
      const extra = document.createElement(e.localName);
      extra.hidden = true;
      extra.textContent = 'Something new';
      parent.insertBefore(extra, parent.firstChild);
      undo.push(() => extra.remove());
    }
    const box = document.createElement('div');
    box.style.display = 'contents';
    e.replaceWith(box);
    box.append(e);
    undo.push(() => box.replaceWith(e));
  });""",
    # Every third control gets another label altogether.
    "reworded": """
  held.forEach((e, i) => {
    if (!e || i % 3) return;
    const text = [...e.childNodes].find((n) => n.nodeType === 3 && /\\p{L}{2}/u.test(n.nodeValue));
    const label = e.getAttribute('aria-label');
    if (!text && !label) return;
    window.__touched.add(i);
    if (text) {
      const before = text.nodeValue;
      text.nodeValue = `Reworded ${i}`;
      undo.push(() => { text.nodeValue = before; });
    }
    if (label) {
      e.setAttribute('aria-label', `Reworded ${i}`);
      undo.push(() => e.setAttribute('aria-label', label));
    }
  });""",
    # Every fourth control is taken out, with its label.
    "removed": """
  held.forEach((e, i) => {
    if (!e || i % 4 || !e.isConnected) return;
    for (const gone of new Set([e, ...(e.labels || [])])) {
      if (!gone.isConnected) continue;
      const mark = document.createComment('');
      gone.replaceWith(mark);
      undo.push(() => mark.replaceWith(gone));
    }
  });""",
}
# Moving an element takes the focus and the scroll position from it; both are given back
# last (the undo runs backwards), or Escape would no longer reach an open dialog.
_START = """
  const held = window.__held;
  const focused = document.activeElement;
  const scrolled = everything().filter((e) => e.scrollTop || e.scrollLeft)
    .map((e) => [e, e.scrollLeft, e.scrollTop]);
  const undo = (window.__undo = [() => {
    if (focused && focused !== document.body) focused.focus({ preventScroll: true });
    for (const [e, x, y] of scrolled) e.scrollTo({ left: x, top: y, behavior: 'instant' });
  }]);"""
_UNDO = "() => { for (const step of window.__undo.reverse()) step(); window.__undo = []; }"

SCENARIOS: Mapping[str, tuple[str, ...]] = {
    "Ids and data attributes renamed": ("ids",),
    "Controls wrapped, new ones added": ("moved",),
    "Both of these": ("ids", "moved"),
    "A third of the labels reworded": ("reworded",),
    "A quarter of the controls removed": ("removed",),
}


@dataclass
class Kept:
    """What was saved in one state, and what tells the elements apart."""

    saved: list[dict[str, Any]]
    ids: list[list[str] | None]


def _where(element: Mapping[str, Any] | None) -> list[Any] | None:
    if element is None:
        return None
    return [element["scope"], next(x["value"] for x in element["locators"] if x["by"] == "css")]


def keep(page: Any, send: Send) -> Kept:
    """Save every visible control and canvas of the page as it is now."""
    ui_map = send({"kind": "doclens:map"})["map"]
    wanted = [e for e in ui_map["elements"] if e["visible"] and e["kind"] in ("control", "canvas")]
    saved = send({"kind": "doclens:save", "ids": [e["id"] for e in wanted]})["saved"]
    return Kept(saved, page.evaluate(_HOLD, [_where(e) for e in saved]))


def check(page: Any, send: Send, kept: Kept) -> list[tuple[Answer, bool]]:
    """Look for the saved elements in the page as it is now. True: the change was to this one."""
    found = send({"kind": "doclens:find", "saved": kept.saved})["found"]
    where = [_where(f.get("element")) for f in found]
    facts = page.evaluate(_GRADE, [where, [_where(s) for s in kept.saved]])
    return [
        (
            Answer(
                f'{s["role"]} "{s["name"]}" in {" > ".join(s["parentPath"]) or "the page"}',
                fact["truth"],
                f["status"],
                fact["same"],
                fact["css"],
                "healed" in f,
            ),
            fact["touched"],
        )
        for s, f, fact in zip(kept.saved, found, facts, strict=True)
    ]


def check_changed(
    page: Any, send: Send, kept: Kept, changes: Iterable[str], keep_marks: Sequence[str]
) -> list[tuple[Answer, bool]]:
    """Change the page, look for the saved elements, and put the page back."""
    steps = "".join(_CHANGES[c] for c in changes)
    try:
        page.evaluate("(keep) => {" + _HELPERS + _START + steps + "}", list(keep_marks))
        return check(page, send, kept)
    finally:
        page.evaluate(_UNDO)


def check_again(page: Any, send: Send, kept: Kept) -> list[tuple[Answer, bool]]:
    """Look for the saved elements in a page that was loaded anew."""
    page.evaluate(_HOLD_AGAIN, kept.ids)
    return check(page, send, kept)
