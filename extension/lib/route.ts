// Where the cursor goes for a step: the control itself or, while that is hidden,
// the thing to click or right-click first. What the server matched on this page comes
// first; then the registry's selector and its route. Nothing is
// clicked for the user; when they do it, the cursor moves on.

import { isRendered, isVisible, locate, type Located } from './locate';
import type { Step } from './messages';
import type { Targeter } from './target';

export type Destination =
  | Exclude<Located, { status: 'not_found' }>
  | { status: 'opener'; element: Element; label: string; action: string; selector: string }
  | { status: 'not_found'; reason: string; /** The user must do something first. */ needed?: boolean };

/** The first thing on the route that still has to be done, if it can be shown. */
function onTheWay(step: Step, doc: Document, scroll: boolean): Destination | null {
  const view = doc.defaultView ?? window;
  for (const part of step.reach ?? []) {
    if (part.done && doc.querySelector(part.done)) continue;
    if (part.selector) {
      const there = Array.from(doc.querySelectorAll(part.selector)).filter((e) => isRendered(e, view));
      let element = there.find((e) => isVisible(e, view));
      if (!element && scroll && there[0]) {
        there[0].scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
        if (isVisible(there[0], view)) element = there[0];
      }
      if (element) {
        return { status: 'opener', element, label: part.label, action: part.action, selector: part.selector };
      }
    }
    return part.missing ? { status: 'not_found', reason: part.missing, needed: true } : null;
  }
  return closedSection(step, doc, view);
}

/** The control is in a folded <details>: its summary opens it. */
function closedSection(step: Step, doc: Document, view: Window): Destination | null {
  if (!step.selector) return null;
  const summary = doc.querySelector(step.selector)?.closest('details:not([open])')?.querySelector('summary');
  if (!summary || !isVisible(summary, view)) return null;
  const label = summary.textContent?.trim() || 'this section';
  return { status: 'opener', element: summary, label, action: 'click', selector: cssPath(summary) };
}

function cssPath(summary: Element): string {
  const id = summary.parentElement?.id;
  return id ? `#${CSS.escape(id)} > summary` : 'summary';
}

function matched(step: Step, targeter: Targeter, scroll: boolean): Destination | null {
  const place = step.match && targeter.find(step.match, scroll);
  if (!place) return null;
  const { element } = place;
  if (place.at === 'opener') {
    return { status: 'opener', element, label: place.label, action: place.action, selector: place.css };
  }
  const { by: method, scrolled, disabled } = place;
  return { status: 'found', method, element, ambiguous: false, labelMatch: true, scrolled, disabled };
}

export function destination(
  step: Step,
  targeter: Targeter | null = null,
  scroll = true,
  doc: Document = document,
): Destination {
  const there = targeter && matched(step, targeter, scroll);
  if (there) return there;
  const found = locate(step, doc, scroll);
  if (found.status === 'found' || found.status === 'text_only') return found;
  return onTheWay(step, doc, scroll) ?? needed(step) ?? found;
}

/** The way to the control starts at something the user has not made yet. */
function needed(step: Step): Destination | null {
  const thing = step.match?.needs?.trim().toLowerCase();
  if (!thing) return null;
  const a = /^[aeiou]/.test(thing) ? 'an' : 'a';
  return { status: 'not_found', reason: `First add ${a} ${thing}: there is none here yet`, needed: true };
}
