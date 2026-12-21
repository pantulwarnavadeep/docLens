// Build the UI map. Controls that are hidden, scrolled away or covered are in it
// and marked so; what is left out is counted.

import { isSensitive } from '../locate';
import { countMatches, locatorsFor, scopeOf, startPaths } from './locators';
import { FIELD, hasOwnCursor, Namer, NATIVE, roleOf } from './names';
import {
  containsDeep,
  frameDocument,
  hitDeep,
  isFrame,
  isOverlay,
  originOf,
  parentOf,
  shadowOf,
  styleOf,
} from './tree';
import type { AppUi, Box, ElementState, Kind, UiElement, UiMap } from './types';

/** More than a dense editor has; only a runaway page is cut. */
export const MAX_ELEMENTS = 1500;
/** Our own cursor's element. */
export const OVERLAY = 'doclens-guide';

const HEADING = 'h1,h2,h3,h4,h5,h6,legend,[role="heading"]';
const DIALOG = 'dialog,[role="dialog"],[role="alertdialog"]';
const NO_AREA = 'html,head,head *,body,script,style,template,noscript,datalist,option,optgroup,label';
const NO_BOX: Box = { x: 0, y: 0, w: 0, h: 0 };
const NO_UI: AppUi = { userContent: [], userNames: [], labels: [], rows: [], selectedClass: [] };

type About = Omit<UiElement, 'id' | 'locators'>;

export interface Snapshot {
  map: UiMap;
  /** From a snapshot id to its element. */
  byId: Map<string, Element>;
}

/** A part of the page that is no control, but has something to be found by. */
function isArea(e: Element): boolean {
  const html = e.namespaceURI === 'http://www.w3.org/1999/xhtml';
  return html && e.matches('[id],[aria-label]') && !e.matches(NO_AREA) && !e.closest(NATIVE);
}

function kindOf(e: Element, ui: AppUi): Kind | null {
  if (isFrame(e)) return 'frame';
  if (e.localName === 'canvas') return 'canvas';
  if (e.matches(DIALOG)) return 'dialog';
  if (e.matches(NATIVE) || ui.userContent.some((u) => e.matches(u.selector))) return 'control';
  if (ui.labels.some((l) => e.matches(l.selector))) return 'control';
  if (e.matches(HEADING)) return 'heading';
  if (e.hasAttribute('tabindex') && (e as HTMLElement).tabIndex >= 0) return 'control';
  if (!hasOwnCursor(e)) return null;
  // Parts of a button are the button; a label stands for its field, which is listed itself.
  if (e.parentElement?.closest(`${NATIVE},label`)) return null;
  return e.localName === 'label' && (e as HTMLLabelElement).control ? null : 'control';
}

function stateOf(e: Element, ui: AppUi): ElementState {
  const aria = (name: string) => {
    const v = e.getAttribute(`aria-${name}`);
    return v === null ? undefined : v === 'true';
  };
  const input = e as HTMLInputElement;
  const toggle = e.localName === 'input' && (input.type === 'checkbox' || input.type === 'radio');
  const details = e.localName === 'summary' ? e.closest('details') : null;
  const state: ElementState = {
    disabled: e.matches(':disabled') || aria('disabled') || undefined,
    expanded: details ? details.open : aria('expanded'),
    checked: toggle ? input.checked : aria('checked'),
    selected: aria('selected') ?? (ui.selectedClass.some((c) => e.classList.contains(c)) || undefined),
    pressed: aria('pressed'),
  };
  return Object.fromEntries(Object.entries(state).filter(([, v]) => v !== undefined));
}

function isDrawn(e: Element): boolean {
  const r = e.getBoundingClientRect();
  if (r.width < 1 || r.height < 1 || e.closest('[inert]')) return false;
  return e.checkVisibility({ opacityProperty: true, visibilityProperty: true });
}

/** What is drawn for a control: itself or, for a field hidden behind its label, the label. */
export function drawnFor(e: Element): Element {
  if (e.localName !== 'input') return e;
  const r = e.getBoundingClientRect();
  if (r.width > 1 && r.height > 1 && styleOf(e).opacity !== '0') return e;
  return Array.from((e as HTMLInputElement).labels ?? []).find(isDrawn) ?? e;
}

function boxOf(e: Element): Box {
  const r = e.getBoundingClientRect();
  const o = originOf(e);
  const round = (n: number) => Math.round(n * 10) / 10;
  return { x: round(r.x + o.x), y: round(r.y + o.y), w: round(r.width), h: round(r.height) };
}

/** The part of a box left after the window and the scrolling panels around it cut it. */
function shownPart(e: Element, box: Box, view: { w: number; h: number }): Box {
  let [x1, y1] = [Math.max(0, box.x), Math.max(0, box.y)];
  let [x2, y2] = [Math.min(view.w, box.x + box.w), Math.min(view.h, box.y + box.h)];
  let fixed = styleOf(e).position === 'fixed';
  for (let p = parentOf(e); p; p = parentOf(p)) {
    const s = styleOf(p);
    // A fixed element is not cut by the panels it is written in.
    if (isFrame(p) || (!fixed && (s.overflowX !== 'visible' || s.overflowY !== 'visible'))) {
      const b = boxOf(p);
      [x1, y1] = [Math.max(x1, b.x), Math.max(y1, b.y)];
      [x2, y2] = [Math.min(x2, b.x + b.w), Math.min(y2, b.y + b.h)];
    }
    fixed = isFrame(p) ? s.position === 'fixed' : fixed || s.position === 'fixed';
  }
  return { x: x1, y: y1, w: x2 - x1, h: y2 - y1 };
}

const SPOTS = [0.5, 0.2, 0.8];

/** Does `over` stay in place (a pinned column or header) while `e` scrolls under it? */
function isPinnedOver(over: Element, e: Element): boolean {
  for (let p: Element | null = over; p && !containsDeep(p, e); p = parentOf(p)) {
    if (styleOf(p).position !== 'sticky') continue;
    for (let panel = parentOf(p); panel; panel = parentOf(panel)) {
      const { overflowX, overflowY } = styleOf(panel);
      const scrolls = (how: string, all: number, part: number) => /auto|scroll/.test(how) && all > part;
      if (
        scrolls(overflowX, panel.scrollWidth, panel.clientWidth) ||
        scrolls(overflowY, panel.scrollHeight, panel.clientHeight)
      ) {
        return containsDeep(panel, e);
      }
    }
  }
  return false;
}

/** What lies over the part of an element that is in view. Under something `pinned` it
 * comes into view by scrolling, like anything else that is scrolled away. */
function coverOf(e: Element, part: Box, doc: Document): 'none' | 'pinned' | 'other' {
  const ignoresMouse = styleOf(e).pointerEvents === 'none';
  const over = new Set<Element>();
  for (const fx of SPOTS) {
    for (const fy of SPOTS) {
      const hit = hitDeep(part.x + part.w * fx, part.y + part.h * fy, doc);
      if (!hit) continue;
      if (containsDeep(e, hit) || (ignoresMouse && containsDeep(hit, e))) return 'none';
      over.add(hit);
    }
  }
  return over.size > 0 && [...over].every((o) => isPinnedOver(o, e)) ? 'pinned' : 'other';
}

function describe(
  e: Element,
  kind: Kind,
  frameShown: boolean,
  ctx: { namer: Namer; ui: AppUi; doc: Document; view: { w: number; h: number } },
): About {
  const drawn = drawnFor(e);
  const visible = frameShown && isDrawn(drawn);
  const box = visible ? boxOf(drawn) : NO_BOX;
  const part = visible ? shownPart(drawn, box, ctx.view) : NO_BOX;
  const cover = part.w >= 1 && part.h >= 1 ? coverOf(drawn, part, ctx.doc) : 'pinned';
  const inViewport = cover !== 'pinned';
  const nearbyText = kind === 'control' || kind === 'canvas' ? ctx.namer.near(e) : '';
  const named = ctx.namer.name(e, kind, nearbyText);
  const about: About = {
    kind,
    role: kind === 'frame' ? 'frame' : kind === 'area' ? (e.getAttribute('role') ?? 'area') : roleOf(e),
    ...named,
    tag: e.localName,
    state: stateOf(e, ctx.ui),
    visible,
    inViewport,
    covered: cover === 'other',
    box,
    parentPath: ctx.namer.parentPath(e, nearbyText),
    nearbyText,
    scope: scopeOf(e),
  };
  const testId = e.getAttribute('data-testid') ?? e.getAttribute('data-test-id');
  if (testId) about.testId = testId;
  if (named.userContent) return about; // its text, label and tooltip are the user's
  const ariaLabel = ctx.namer.attribute(e, 'aria-label');
  if (ariaLabel) about.ariaLabel = ariaLabel;
  const title = ctx.namer.attribute(e, 'title').slice(0, 160);
  if (title && title !== named.name) about.title = title;
  if (kind === 'control' && named.nameFrom !== 'text' && !e.matches(FIELD)) {
    const text = ctx.namer.text(e, { hidden: !visible }).slice(0, 80);
    if (text && text !== named.name) about.text = text;
  }
  return about;
}

/** Number the elements that read the same, in page order. */
function countTwins(found: About[]): void {
  const groups = new Map<string, About[]>();
  for (const a of found) {
    const reads = JSON.stringify([a.kind, a.role, a.name, a.title, a.nearbyText, a.parentPath]);
    const group = groups.get(reads);
    if (group) group.push(a);
    else groups.set(reads, [a]);
  }
  for (const group of groups.values()) {
    if (group.length > 1) group.forEach((a, i) => (a.twin = { n: i + 1, of: group.length }));
  }
}

/** 0 can be used now, 1 is covered, 2 is scrolled away, 3 is hidden. */
export const distance = (a: About) => (!a.visible ? 3 : !a.inViewport ? 2 : a.covered ? 1 : 0);

export function snapshot(
  app: string | null = null,
  ui: AppUi = NO_UI,
  doc: Document = document,
  revision = 0,
  areas = false,
): Snapshot {
  const started = performance.now();
  startPaths();
  const view = { w: doc.defaultView?.innerWidth ?? 0, h: doc.defaultView?.innerHeight ?? 0 };
  const ctx = { namer: new Namer(ui, doc), ui, doc, view };
  const omitted = { sensitive: 0, overCap: 0, foreignFrames: 0 };
  const found: { element: Element; about: About }[] = [];

  const walk = (root: ParentNode, frameShown: boolean) => {
    for (const e of Array.from(root.querySelectorAll('*'))) {
      if (isOverlay(e)) continue;
      if (isSensitive(e)) {
        omitted.sensitive++;
        continue;
      }
      const kind = kindOf(e, ui) ?? (areas && isArea(e) ? 'area' : null);
      if (kind) found.push({ element: e, about: describe(e, kind, frameShown, ctx) });
      const shadow = shadowOf(e);
      if (shadow) walk(shadow, frameShown);
      if (isFrame(e)) {
        const inside = frameDocument(e);
        if (inside) walk(inside, frameShown && isDrawn(e));
        else omitted.foreignFrames++;
      }
    }
  };
  walk(doc, true);

  countTwins(found.map((f) => f.about));
  found.sort((a, b) => distance(a.about) - distance(b.about)); // page order stays inside each group
  omitted.overCap = Math.max(0, found.length - MAX_ELEMENTS);
  const byId = new Map<string, Element>();
  const elements = found.slice(0, MAX_ELEMENTS).map(({ element, about }, i) => {
    const id = `e${i + 1}`;
    byId.set(id, element);
    return { id, ...about, locators: locatorsFor(element, about) };
  });
  countMatches(elements);
  const url = doc.location.origin + doc.location.pathname; // the rest may hold user data
  const ms = Math.round(performance.now() - started);
  return { map: { app, url, revision, viewport: view, elements, omitted, ms }, byId };
}
