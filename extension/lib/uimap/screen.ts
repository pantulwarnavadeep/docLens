// A screen: what can be used or read at one moment, as a set of keys. Two moments with the
// same keys are the same screen, which is how a UI graph knows that it has been there.

import { Finder, type Saved } from './resolve';
import type { UiElement, UiMap } from './types';

export interface Screen {
  /** Stands for exactly this set of keys. */
  id: string;
  keys: string[];
  /** What to keep of the elements whose keys were not known yet. */
  fresh: Record<string, Saved>;
}

/** cyrb53, a public-domain string hash of 53 bits. */
function hash(text: string): string {
  let a = 0xdeadbeef;
  let b = 0x41c6ce57;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    a = Math.imul(a ^ c, 2654435761);
    b = Math.imul(b ^ c, 1597334677);
  }
  a = Math.imul(a ^ (a >>> 16), 2246822507) ^ Math.imul(b ^ (b >>> 13), 3266489909);
  b = Math.imul(b ^ (b >>> 16), 2246822507) ^ Math.imul(a ^ (a >>> 13), 3266489909);
  return (4294967296 * (2097151 & b) + (a >>> 0)).toString(36);
}

/** The nearest thing with a fixed id: the element itself or what is around it. */
function home(e: UiElement): string {
  const path = e.locators.find((l) => l.by === 'xpath')?.value ?? '';
  return [...e.scope, /^\/\/\*\[@id="([^"]+)"\]/.exec(path)?.[1] ?? ''].join(' ');
}

/** Numbers that count or measure something: "instances (3)", "2 min ago". Not "A1". */
const COUNTS = /(?<![\p{L}\d])\d[\d.,:×]*/gu;

/** A key for every element: the same for the same control in another state, session or
 * project. So it is not made from the place in the page, which shifts when a menu opens,
 * nor from the name of the panel around it, which can be a size or a date.
 * The user's own things differ from project to project, so all of a sort share one key:
 * "a video clip". */
export function keysOf(map: UiMap): Map<UiElement, string> {
  const seen = new Map<string, number>();
  const keys = new Map<UiElement, string>();
  for (const e of map.elements) {
    if (e.userContent) {
      keys.set(e, hash(['user', e.role, e.name].join('|')));
      continue;
    }
    const about = [home(e), e.role, e.name.replace(COUNTS, '#')].join('|');
    // Hidden ones count too, or the second of two would become the first.
    const n = seen.get(about) ?? 0;
    seen.set(about, n + 1);
    keys.set(e, hash(`${about}|${n}`));
  }
  return keys;
}

/** Shown and not under something else. It may have to be scrolled to. */
export const isOpen = (e: UiElement) => e.visible && !e.covered;

/** The first element with this key that can be used now. */
export function openAt(map: UiMap, key: string): UiElement | null {
  for (const [e, k] of keysOf(map)) if (k === key && isOpen(e)) return e;
  return null;
}

export function screenOf(map: UiMap, known: ReadonlySet<string> = new Set()): Screen {
  const finder = new Finder(map);
  const fresh: Record<string, Saved> = {};
  const keys = new Set<string>();
  for (const [e, key] of keysOf(map)) {
    if (!isOpen(e)) continue;
    if (!keys.has(key) && !known.has(key)) fresh[key] = finder.save(e);
    keys.add(key);
  }
  const sorted = [...keys].sort();
  return { id: hash(sorted.join()), keys: sorted, fresh };
}
