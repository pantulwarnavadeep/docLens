// Find a step's control in the live page (decision 77, plan section 8).
//
// Order: the registry's CSS selector, then a unique accessible-name match among
// interactive elements, then the shortcut, else nothing. Coordinates are never
// guessed. Input values are never read, and password, payment and one-time-code
// fields are never targeted.

import type { Step } from './messages';
import { pageAt } from './uimap/tree';

export type Located =
  | {
      status: 'found';
      method: 'selector' | 'name' | 'key' | 'tag' | 'healed';
      element: Element;
      ambiguous: boolean;
      labelMatch: boolean;
      /** It was off screen or covered, and was scrolled into view. */
      scrolled: boolean;
      /** Greyed out. */
      disabled?: boolean;
    }
  | { status: 'keys'; keys: string }
  | { status: 'not_found'; reason: string }
  | { status: 'text_only'; reason: string };

const SENSITIVE = [
  'input[type="password"]',
  '[autocomplete^="cc-"]',
  '[autocomplete="current-password"]',
  '[autocomplete="new-password"]',
  '[autocomplete="one-time-code"]',
].join(', ');

const INTERACTIVE = [
  'button',
  'a[href]',
  'input',
  'select',
  'textarea',
  'summary',
  '[role="button"]',
  '[role="tab"]',
  '[role="menuitem"]',
  '[role="checkbox"]',
  '[role="switch"]',
  '[role="option"]',
].join(', ');

export function normalise(text: string): string {
  return text
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .trim();
}

export function isSensitive(element: Element): boolean {
  return element.matches(SENSITIVE);
}

/** Laid out and not hidden by style: it could be seen if it were in view. */
export function isRendered(element: Element, view: Window = window): boolean {
  const rect = element.getBoundingClientRect();
  if (rect.width < 1 || rect.height < 1) return false;
  if (element.closest('[hidden], [inert]')) return false;
  const style = view.getComputedStyle(element);
  return style.visibility !== 'hidden' && style.display !== 'none' && style.opacity !== '0';
}

/** Is the element itself what is drawn at its centre (not covered, not scrolled away)? */
export function isOnTop(element: Element, doc: Document = document): boolean {
  const rect = element.getBoundingClientRect();
  const view = doc.defaultView ?? window;
  const x = rect.left + rect.width / 2;
  const y = rect.top + rect.height / 2;
  if (x < 0 || y < 0 || x >= view.innerWidth || y >= view.innerHeight) return false;
  const hit = pageAt(doc, x, y);
  if (!hit) return false;
  if (hit === element || element.contains(hit)) return true;
  // An element that ignores the mouse is never hit itself; its parent is.
  return hit.contains(element) && view.getComputedStyle(element).pointerEvents === 'none';
}

/** Rendered, in view and on top: the cursor can point at it. */
export function isVisible(element: Element, view: Window = window): boolean {
  return isRendered(element, view) && isOnTop(element, element.ownerDocument);
}

/** A simple accessible name. Never an input's value. */
export function accessibleName(element: Element): string {
  const aria = element.getAttribute('aria-label');
  if (aria) return aria;
  const labelledBy = element.getAttribute('aria-labelledby');
  const doc = element.ownerDocument;
  if (labelledBy) {
    const text = labelledBy
      .split(/\s+/)
      .map((id) => doc.getElementById(id)?.textContent ?? '')
      .join(' ')
      .trim();
    if (text) return text;
  }
  const tag = element.tagName;
  if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') {
    if (element.id) {
      const label = doc.querySelector(`label[for="${CSS.escape(element.id)}"]`);
      if (label?.textContent?.trim()) return label.textContent;
    }
    const wrapping = element.closest('label');
    if (wrapping?.textContent?.trim()) return wrapping.textContent;
    return element.getAttribute('placeholder') ?? element.getAttribute('title') ?? '';
  }
  const text = (element as HTMLElement).innerText?.trim() || element.textContent?.trim();
  if (text) return text;
  return element.getAttribute('title') ?? '';
}

/** The visible text without shortcut hints, such as "Disable clip" for
 * <button><span>Disable clip</span><kbd>Shift+E</kbd></button>. */
export function nameWithoutKeys(element: Element): string {
  if (element.getAttribute('aria-label')) return accessibleName(element);
  const copy = element.cloneNode(true) as Element;
  copy.querySelectorAll('kbd').forEach((k) => k.remove());
  return copy.textContent?.trim() || accessibleName(element);
}

/** Does the element's name or tooltip carry the registry label? */
export function labelMatches(element: Element, label: string): boolean {
  const want = normalise(label);
  if (!want) return true;
  const name = normalise(accessibleName(element));
  const title = normalise(element.getAttribute('title') ?? '');
  return name.includes(want) || title.includes(want) || (name.length >= 3 && want.includes(name));
}

function scrollToCentre(element: Element): void {
  element.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
}

/**
 * The step's control in the page, or why not. With `scroll`, a control that is
 * rendered but off screen or covered is scrolled into view once and checked again.
 */
export function locate(step: Step, doc: Document = document, scroll = true): Located {
  if (!step.ui_id) return { status: 'text_only', reason: 'no control for this step' };
  const view = doc.defaultView ?? window;
  const found = (
    method: 'selector' | 'name',
    element: Element,
    ambiguous: boolean,
    scrolled: boolean,
  ): Located => ({
    status: 'found',
    method,
    element,
    ambiguous,
    scrolled,
    labelMatch: method === 'name' || !step.label || labelMatches(element, step.label),
  });

  // 1. The registry selector.
  let byselector: Element[] = [];
  if (step.selector) {
    try {
      byselector = Array.from(doc.querySelectorAll(step.selector)).filter((e) => !isSensitive(e));
    } catch {
      byselector = []; // a selector this page cannot parse
    }
  }
  const shownBySelector = byselector.filter((e) => isVisible(e, view));
  if (shownBySelector[0]) return found('selector', shownBySelector[0], shownBySelector.length > 1, false);

  // 2. A unique exact accessible-name match (shortcut hints ignored).
  // Only for controls with no selector: when a control with one is missing or covered,
  // a namesake is another control (FableCut has "Export" in the header and in the dialog).
  const byname: Element[] = [];
  if (!step.selector && step.label && step.element_type !== 'shortcut') {
    const want = normalise(step.label);
    if (want.length >= 2) {
      for (const e of Array.from(doc.querySelectorAll(INTERACTIVE))) {
        if (isSensitive(e) || !isRendered(e, view)) continue;
        if (normalise(nameWithoutKeys(e)) === want || normalise(accessibleName(e)) === want) byname.push(e);
      }
    }
  }
  const shownByName = byname.filter((e) => isOnTop(e, doc));
  if (shownByName.length === 1 && shownByName[0]) return found('name', shownByName[0], false, false);

  // 3. Rendered but off screen or covered: scroll it into view, then check again.
  if (scroll) {
    const offscreen = byselector.find((e) => isRendered(e, view)) ?? (byname.length === 1 ? byname[0] : undefined);
    if (offscreen) {
      scrollToCentre(offscreen);
      if (isVisible(offscreen, view)) {
        return found(byselector.includes(offscreen) ? 'selector' : 'name', offscreen, false, true);
      }
    }
  }

  // 4. The keys, else nothing: coordinates are never guessed.
  if (step.shortcut) return { status: 'keys', keys: step.shortcut };
  if (byselector.length > 0 || byname.length > 0) {
    return { status: 'not_found', reason: 'the control is not on screen right now' };
  }
  return { status: 'not_found', reason: 'the control was not found on this page' };
}
