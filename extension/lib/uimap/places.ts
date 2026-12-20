// From an element of the page to the control the map has there.

import { isSensitive } from '../locate';
import type { Snapshot } from './snapshot';
import { parentOf } from './tree';
import type { UiElement } from './types';

export interface Place {
  element: Element;
  about: UiElement;
}

export class Places {
  private readonly places = new Map<Element, Place>();

  constructor({ map, byId }: Snapshot) {
    for (const about of map.elements) {
      const element = byId.get(about.id)!;
      this.places.set(element, { element, about });
    }
  }

  /** The control at an element, or what else is there: a button's icon is the button.
   * Null for password and payment fields. */
  around(hit: Element): Place | null {
    let area: Place | null = null;
    for (let e: Element | null = hit; e; e = parentOf(e)) {
      const field = e.localName === 'label' ? (e as HTMLLabelElement).control : null;
      if (isSensitive(e) || (field && isSensitive(field))) return null;
      const found = this.places.get(e) ?? (field && this.places.get(field));
      if (!found) continue;
      if (found.about.kind !== 'area') return found;
      area ??= found;
    }
    return area;
  }
}
