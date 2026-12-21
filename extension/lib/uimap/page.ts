// What the local DocLens server is told about the page: which controls can be used now, by
// key. The user's own names were already cut out of the map, and values are never in it.

import type { PageControl, PageState, PageTag } from '../messages';
import { isOpen, keysOf } from './screen';
import type { UiElement, UiMap } from './types';

/** The server refuses longer texts (core/guide/match.py). */
const MAX_TEXT = 300;
const short = (text: string | undefined) => (text ?? '').slice(0, MAX_TEXT);

function about(e: UiElement, key: string): PageControl {
  return {
    key,
    role: short(e.role),
    name: short(e.name),
    title: short(e.title),
    near: short(e.nearbyText),
    panels: e.parentPath.slice(-20).map(short),
    kind: e.kind as PageControl['kind'],
    disabled: e.state.disabled === true,
  };
}

/** `map`: without areas, so that its keys are those of the UI graph. */
export function pageOf(map: UiMap, version: string, tags: PageTag[]): Omit<PageState, 'share'> {
  const controls = new Map<string, PageControl>();
  for (const [e, key] of keysOf(map)) if (isOpen(e) && !controls.has(key)) controls.set(key, about(e, key));
  return { version, controls: [...controls.values()], tags };
}
