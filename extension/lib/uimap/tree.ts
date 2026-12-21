// Moving around a page that may hold shadow roots and frames.

type ShadowApi = { dom?: { openOrClosedShadowRoot?: (e: Element) => ShadowRoot | null } };

/** Our own elements: the cursor and step card, and the ask bar. Never part of the page. */
export const OVERLAYS = new Set(['doclens-guide', 'doclens-ask']);

export function isOverlay(node: Node): boolean {
  return OVERLAYS.has((node as Element).localName);
}

/** The page's own topmost element at a point, looking through our overlays. */
export function pageAt(doc: Document, x: number, y: number): Element | null {
  return doc.elementsFromPoint(x, y).find((e) => !isOverlay(e)) ?? null;
}

/** Built-in elements that a page may attach a shadow root to. */
const SHADOW_TAGS = new Set(
  'article aside blockquote body div footer h1 h2 h3 h4 h5 h6 header main nav p section span'.split(' '),
);

/** An element's shadow root; extensions can also read closed ones (chrome.dom, Chrome 88+). */
export function shadowOf(element: Element): ShadowRoot | null {
  if (element.shadowRoot) return element.shadowRoot;
  if (!element.localName.includes('-') && !SHADOW_TAGS.has(element.localName)) return null;
  try {
    return (globalThis as { chrome?: ShadowApi }).chrome?.dom?.openOrClosedShadowRoot?.(element) ?? null;
  } catch {
    return null; // not a host
  }
}

/** The document in a frame, or null when it belongs to another site. */
export function frameDocument(frame: Element): Document | null {
  try {
    return (frame as HTMLIFrameElement).contentDocument;
  } catch {
    return null;
  }
}

export const isFrame = (e: Element) => e.localName === 'iframe' || e.localName === 'frame';

const view = (e: Element) => e.ownerDocument.defaultView ?? window;
export const styleOf = (e: Element) => view(e).getComputedStyle(e);

function frameAround(e: Element): Element | null {
  try {
    return view(e).frameElement;
  } catch {
    return null;
  }
}

/** The element around this one, going out through shadow roots and frames. */
export function parentOf(element: Element): Element | null {
  if (element.parentElement) return element.parentElement;
  const root = element.getRootNode() as ShadowRoot;
  return root.host ?? frameAround(element);
}

export function containsDeep(outer: Element, inner: Element): boolean {
  for (let e: Element | null = inner; e; e = parentOf(e)) if (e === outer) return true;
  return false;
}

/** Where a frame's own (0, 0) is, in the coordinates of the document holding it. */
function frameOrigin(frame: Element): { x: number; y: number } {
  const r = frame.getBoundingClientRect();
  const s = styleOf(frame);
  const px = (v: string) => Number.parseFloat(v) || 0;
  return {
    x: r.x + px(s.borderLeftWidth) + px(s.paddingLeft),
    y: r.y + px(s.borderTopWidth) + px(s.paddingTop),
  };
}

/** The top window's position of an element's own document. */
export function originOf(element: Element): { x: number; y: number } {
  let x = 0;
  let y = 0;
  for (let frame = frameAround(element); frame; frame = frameAround(frame)) {
    const o = frameOrigin(frame);
    x += o.x;
    y += o.y;
  }
  return { x, y };
}

/** The innermost element drawn at a point of the top window. */
export function hitDeep(x: number, y: number, doc: Document): Element | null {
  let hit = pageAt(doc, x, y);
  while (hit) {
    let inner: Element | null;
    if (isFrame(hit)) {
      const o = frameOrigin(hit);
      x -= o.x;
      y -= o.y;
      inner = frameDocument(hit)?.elementFromPoint(x, y) ?? null;
    } else {
      inner = shadowOf(hit)?.elementFromPoint(x, y) ?? null;
    }
    if (!inner || inner === hit) return hit;
    hit = inner;
  }
  return null;
}
