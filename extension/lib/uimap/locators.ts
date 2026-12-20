// Several ways to find an element again, best first. resolve.ts uses them.

import { squash } from './names';
import { parentOf } from './tree';
import type { Locator, UiElement } from './types';

type Root = Document | ShadowRoot;

/** Ids and data values that look made up at run time do not last. */
const generated = (v: string) => /\d{4,}/.test(v) || (/\d/.test(v) && /^[a-z]{0,3}[_-]?[a-z0-9]{7,}$/i.test(v));

const only = (root: Root, css: string) => {
  try {
    return root.querySelectorAll(css).length === 1;
  } catch {
    return false;
  }
};

let anchors = new WeakMap<Element, string | null>();

/** Forget what was unique: call before each snapshot. */
export function startPaths(): void {
  anchors = new WeakMap();
}

function anchor(e: Element, root: Root): string | null {
  let found = anchors.get(e);
  if (found === undefined) anchors.set(e, (found = findAnchor(e, root)));
  return found;
}

/** A short selector that fits only this element, without counting siblings, or null. */
function findAnchor(e: Element, root: Root): string | null {
  if (e.id && !generated(e.id)) {
    const css = `#${CSS.escape(e.id)}`;
    if (only(root, css)) return css;
  }
  const marks = Array.from(e.attributes).filter(
    (a) => (a.name.startsWith('data-') || a.name === 'name') && a.value && a.value.length <= 40 && !generated(a.value),
  );
  marks.sort((a, b) => Number(/test/.test(b.name)) - Number(/test/.test(a.name)));
  for (const a of marks) {
    const css = `${e.localName}[${a.name}="${CSS.escape(a.value)}"]`;
    if (only(root, css)) return css;
  }
  return null;
}

/** 1 for the first child with its tag, 2 for the next, and so on. */
function place(e: Element): number {
  let n = 1;
  for (let s = e.previousElementSibling; s; s = s.previousElementSibling) if (s.localName === e.localName) n++;
  return n;
}

export function cssPath(e: Element): string {
  const root = e.getRootNode() as Root;
  const steps: string[] = [];
  for (let at: Element | null = e; at; at = at.parentElement) {
    const fixed = anchor(at, root);
    if (fixed) return [fixed, ...steps].join(' > ');
    if (at.localName === 'html') return ['html', ...steps].join(' > ');
    steps.unshift(`${at.localName}:nth-of-type(${place(at)})`);
  }
  return steps.join(' > '); // up to the edge of a shadow root
}

function xpath(e: Element): string {
  const steps: string[] = [];
  for (let at: Element | null = e; at; at = at.parentElement) {
    if (at.id && !at.id.includes('"') && !generated(at.id) && only(e.ownerDocument, `#${CSS.escape(at.id)}`)) {
      return [`//*[@id="${at.id}"]`, ...steps].join('/');
    }
    steps.unshift(`*[local-name()="${at.localName}"][${place(at)}]`);
  }
  return `/${steps.join('/')}`;
}

/** CSS of the shadow hosts and frames around an element, outermost first. */
export function scopeOf(e: Element): string[] {
  const scope: string[] = [];
  for (let at: Element | null = e; at; at = parentOf(at)) {
    if (at.parentElement) continue;
    const outer = parentOf(at);
    if (outer) scope.unshift(cssPath(outer));
  }
  return scope;
}

export function locatorsFor(e: Element, about: Omit<UiElement, 'id' | 'locators'>): Locator[] {
  const list: Locator[] = [];
  const add = (by: Locator['by'], value: string | undefined, role?: string) => {
    if (value) list.push({ by, value, ...(role ? { role } : {}), matches: 0 });
  };
  const named = !about.userContent && about.nameFrom !== 'near';
  if (named) add('role', about.name, about.role);
  add('testid', about.testId);
  add('aria', about.ariaLabel);
  if (named) add('text', about.text ?? (about.nameFrom === 'text' ? about.name : ''));
  add('css', cssPath(e));
  if (!(e.getRootNode() as ShadowRoot).host) add('xpath', xpath(e)); // XPath stops at shadow roots
  add('near', about.nearbyText, about.role);
  return list;
}

/** How many elements of the map each locator fits, so the sure ones can be told apart. */
export function countMatches(elements: UiElement[]): void {
  const seen = new Map<string, number>();
  const key = (l: Locator) => `${l.by}|${l.role ?? ''}|${squash(l.value).toLowerCase()}`;
  const all = elements.flatMap((e) => e.locators);
  for (const l of all) seen.set(key(l), (seen.get(key(l)) ?? 0) + 1);
  // A CSS path or XPath fits one element of its own document, shadow root or frame.
  for (const l of all) l.matches = l.by === 'css' || l.by === 'xpath' ? 1 : (seen.get(key(l)) ?? 1);
}
