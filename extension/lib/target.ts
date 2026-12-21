// Where a step's control is, by what the server matched it with (core/guide/match.py): its
// key on this page or the user's tag, else its saved description, else the last thing on
// the way to it that can be used now. Everything is looked up in the map, never guessed.

import type { PageMatch } from './messages';
import type { LiveMap } from './uimap/live';
import { Finder, type Found, type Saved } from './uimap/resolve';
import { openAt } from './uimap/screen';
import { drawnFor } from './uimap/snapshot';
import type { UiElement, UiMap } from './uimap/types';

export type Place =
  | { at: 'control'; by: 'key' | 'tag' | 'healed'; element: Element; scrolled: boolean; disabled: boolean }
  | { at: 'opener'; element: Element; label: string; action: string; css: string };

/** Elements found again although they had changed. */
export type OnHeal = (saved: Saved, found: Found) => void;

export class Targeter {
  /** Looking for a saved element weighs the whole map, so once for each map. */
  private finder: Finder | null = null;
  private finderFor: UiMap | null = null;
  private readonly told = new Set<string>();

  constructor(
    private readonly live: LiveMap,
    private readonly healed: OnHeal,
    /** The user's tags by id. */
    private readonly tags: ReadonlyMap<string, Saved>,
  ) {}

  /** `look`: take a new map and scroll if needed. Otherwise the last map will do for a
   * moment, and the page stays where it is. */
  find(match: PageMatch, look: boolean): Place | null {
    const map = look ? this.live.take().map : this.live.recent();
    return this.control(match, map, look) ?? this.opener(match, map, look);
  }

  private control(match: PageMatch, map: UiMap, look: boolean): Place | null {
    const tag = match.tag ? this.tags.get(match.tag) : undefined;
    if (tag) {
      // Only a tag can be on a part of the page that is no control.
      const areas = tag.kind === 'area' ? this.live.take(true).map : map;
      const e = this.saved(tag, areas);
      const element = e && this.shown(e, look);
      if (e && element) return { at: 'control', by: 'tag', disabled: e.state.disabled === true, ...element };
    }
    for (const key of match.keys) {
      const e = openAt(map, key);
      const element = e && this.shown(e, look);
      if (e && element) return { at: 'control', by: 'key', disabled: e.state.disabled === true, ...element };
    }
    // A sort of the user's things has no description of its own, and any clip would fit.
    if (match.saved && !match.saved.userContent) {
      const e = this.saved(match.saved, map);
      const element = e && this.shown(e, look);
      if (e && element) return { at: 'control', by: 'healed', disabled: e.state.disabled === true, ...element };
    }
    return null;
  }

  private opener(match: PageMatch, map: UiMap, look: boolean): Place | null {
    // The furthest one that can be used: what came before it has been done.
    for (const hop of [...match.route].reverse()) {
      const e = openAt(map, hop.key) ?? (hop.saved.userContent ? null : this.saved(hop.saved, map));
      const element = e && this.shown(e, look);
      if (!e || !element) continue;
      const css = e.locators.find((l) => l.by === 'css')?.value ?? '';
      return { at: 'opener', element: element.element, label: hop.label, action: hop.action, css };
    }
    return null;
  }

  private saved(saved: Saved, map: UiMap): UiElement | null {
    if (map !== this.finderFor) [this.finder, this.finderFor] = [new Finder(map), map];
    const found = this.finder!.find(saved);
    const e = found.element;
    if (!e || !e.visible || e.covered) return null;
    const about = `${saved.role}|${saved.name}`;
    if (found.changes && !this.told.has(about)) {
      this.told.add(about);
      this.healed(saved, found);
    }
    return e;
  }

  /** The element to draw on, brought into view first if that is allowed. */
  private shown(e: UiElement, scroll: boolean): { element: Element; scrolled: boolean } | null {
    const element = this.live.element(e.id);
    if (!element) return null;
    const drawn = drawnFor(element);
    if (e.inViewport) return { element: drawn, scrolled: false };
    if (!scroll) return null;
    drawn.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
    const box = drawn.getBoundingClientRect();
    return box.width >= 1 && box.height >= 1 ? { element: drawn, scrolled: true } : null;
  }
}
