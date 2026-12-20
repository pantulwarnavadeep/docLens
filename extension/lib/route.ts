// Where the cursor goes for a step: the control itself or, while that is hidden,
// the thing to click or right-click first (the registry's route to it). Nothing is
// clicked for the user; when they do it, the cursor moves on.

import { isRendered, isVisible, locate, type Located } from './locate';
import type { Step } from './messages';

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

export function destination(step: Step, doc: Document = document, scroll = true): Destination {
  const found = locate(step, doc, scroll);
  if (found.status === 'found' || found.status === 'text_only') return found;
  return onTheWay(step, doc, scroll) ?? found;
}
