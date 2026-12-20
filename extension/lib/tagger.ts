// The page's side of the DevTools panel: pick an element, keep its tag, and find the
// tagged elements again in the page as it is now.

import type { AppPage } from './apps';
import { isSensitive } from './locate';
import type { Picked, PickEvent, TagExport, TagList, TagReply, TagState } from './messages';
import { Picker, type Aim } from './picker';
import { Pointer } from './pointer';
import { changeTags, loadTags, merge, tagFrom, tagsFromFile, type Tag } from './tags';
import { logHeals, type Heal } from './uimap/heal-log';
import type { LiveMap } from './uimap/live';
import { Finder, type Saved } from './uimap/resolve';
import { distance, drawnFor, type Snapshot } from './uimap/snapshot';
import { parentOf } from './uimap/tree';
import type { UiElement } from './uimap/types';

const UNKNOWN = 'unknown';

interface Place {
  element: Element;
  about: UiElement;
}

/** From the elements of the page to what the map says about them. */
class Places {
  private readonly places = new Map<Element, Place>();

  constructor({ map, byId }: Snapshot) {
    for (const about of map.elements) {
      const element = byId.get(about.id)!;
      this.places.set(element, { element, about });
    }
  }

  /** The control at an element, or what else is there: a button's icon is the button. */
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

/** button “Export”, or its place in the page when it has no name. */
function wordsFor(e: Saved | UiElement): string {
  const css = e.locators.find((l) => l.by === 'css')?.value ?? '';
  return `${e.role} ${e.name ? `“${e.name}”` : css}`;
}

export class Tagger {
  private picker: Picker | null = null;
  private pointer: Pointer | null = null;
  private version: Promise<string> | null = null;
  private looking: Promise<unknown> = Promise.resolve();
  /** Tags that were renewed since the page was loaded. */
  private readonly renewed = new Set<string>();

  constructor(
    private readonly app: AppPage,
    private readonly live: LiveMap,
    /** Takes the guide's own cursor off the page. */
    private readonly hideGuide: () => void,
  ) {}

  startPicking(report: (event: PickEvent) => void): void {
    this.stopPicking();
    this.hide();
    const places = new Places(this.live.take(true));
    const aim = (hit: Element): Aim | null => {
      const at = places.around(hit);
      return at && { element: drawnFor(at.element), name: wordsFor(at.about) };
    };
    const end = (event: PickEvent) => {
      this.picker = null;
      report(event);
    };
    this.picker = new Picker({
      aim,
      picked: (hit) => end({ kind: 'doclens:picked', ...this.take(hit) }),
      cancelled: () => end({ kind: 'doclens:picked', cancelled: true }),
    });
  }

  stopPicking(): void {
    this.picker?.stop();
    this.picker = null;
  }

  /** What to keep of the element at `hit`, if it can be told from all others. */
  take(hit: Element | null): { picked: Picked } | { error: string } {
    if (!hit) return { error: 'There is no element there.' };
    const snap = this.live.take(true);
    const at = new Places(snap).around(hit);
    if (!at) {
      return { error: 'This cannot be tagged: it is a password or payment field, or it has no name or id to go by.' };
    }
    const finder = new Finder(snap.map);
    const saved = finder.save(at.about);
    if (finder.find(saved).element?.id !== at.about.id) {
      return { error: `This ${at.about.role} cannot be told from others like it, so its tag could end up on another.` };
    }
    return { picked: { saved, words: wordsFor(saved), name: saved.name } };
  }

  /** The tags of this version, each looked up in the page as it is now. One look at a time,
   * or two would heal and log the same change. */
  list(): Promise<TagList> {
    const next = this.looking.then(() => this.look());
    this.looking = next.catch(() => undefined);
    return next;
  }

  private async look(): Promise<TagList> {
    const version = await this.appVersion();
    const { [version]: tags = [], ...others } = await loadTags(this.app.app);
    const finder = new Finder(this.live.take(true).map);
    const healed = new Map<string, { before: string; after: Saved }>();
    const heals: Heal[] = [];
    const states = tags.map((tag): TagState => {
      const { id, label, task, notes, saved } = tag;
      const found = finder.find(saved);
      if (found.healed && found.changes) {
        healed.set(id, { before: JSON.stringify(saved), after: found.healed });
        this.renewed.add(id);
        const at = new Date().toISOString();
        heals.push({ at, app: this.app.app, element: label, score: found.score, changes: found.changes });
      }
      const e = found.element;
      const status = !e ? (found.status as 'unsure' | 'lost') : distance(e) === 0 ? 'ready' : 'hidden';
      const now = e ?? saved;
      return { id, label, task, notes, words: wordsFor(now), where: now.parentPath, status, healed: this.renewed.has(id) };
    });
    if (healed.size > 0) {
      await changeTags(this.app.app, version, (now) =>
        now.map((t) => {
          const change = healed.get(t.id);
          // Unless it was changed in another tab meanwhile.
          return change && JSON.stringify(t.saved) === change.before ? { ...t, saved: change.after } : t;
        }),
      );
      await logHeals(heals);
    }
    const counts = Object.entries(others).filter(([, t]) => t.length > 0);
    return {
      app: this.app.title,
      version,
      tags: states,
      others: Object.fromEntries(counts.map(([v, t]) => [v, t.length])),
    };
  }

  /** Point at a tagged element. */
  async show(id: string): Promise<TagReply> {
    const tag = await this.tag(id);
    const found = new Finder(this.live.take(true).map).find(tag.saved).element;
    const element = found && this.live.element(found.id);
    this.hide();
    this.hideGuide();
    if (!found || !element) return { error: 'It is not in the page now.' };
    if (!found.visible) return { error: 'It is hidden now. Open the panel, menu or dialog it is in.' };
    const drawn = drawnFor(element);
    if (distance(found) > 0) drawn.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
    this.pointer = new Pointer();
    return { ok: true, drawn: this.pointer.pointAt(drawn, [tag.label, tag.notes].filter(Boolean).join('\n'), false) };
  }

  hide(): void {
    this.pointer?.clear();
    this.pointer = null;
  }

  async save(tag: unknown): Promise<TagReply> {
    const checked = tagFrom(tag);
    await this.change((tags) => merge(tags, [checked]));
    return { ok: true };
  }

  /** Change what the user wrote; the element stays. */
  async edit(id: string, words: Pick<Tag, 'label' | 'task' | 'notes'>): Promise<TagReply> {
    const { label, task, notes } = words;
    return this.save({ ...(await this.tag(id)), label, task, notes });
  }

  async remove(id: string): Promise<TagReply> {
    await this.change((tags) => tags.filter((t) => t.id !== id));
    return { ok: true };
  }

  async export(): Promise<TagExport> {
    const version = await this.appVersion();
    const tags = (await loadTags(this.app.app))[version] ?? [];
    return { file: { doclens: 'tags', format: 1, app: this.app.app, version, tags } };
  }

  /** Tags from a file join this version's, whichever version they were made with. */
  async import(json: string): Promise<TagReply> {
    const { tags } = tagsFromFile(json, this.app.app);
    await this.change((now) => merge(now, tags));
    return { ok: true, count: tags.length };
  }

  /** Bring the tags of another version here. Those this version has stay as they are. */
  async copyFrom(version: string): Promise<TagReply> {
    const old = (await loadTags(this.app.app))[version] ?? [];
    await this.change((now) => merge(old, now));
    return { ok: true, count: old.length };
  }

  private async change(how: (tags: Tag[]) => Tag[]): Promise<void> {
    return changeTags(this.app.app, await this.appVersion(), how);
  }

  private async tag(id: string): Promise<Tag> {
    const tags = (await loadTags(this.app.app))[await this.appVersion()] ?? [];
    const tag = tags.find((t) => t.id === id);
    if (!tag) throw new Error('This tag is gone.');
    return tag;
  }

  /** The app's version, as the page's own server gives it. */
  private async appVersion(): Promise<string> {
    this.version ??= this.askVersion();
    const version = await this.version;
    if (version === UNKNOWN) this.version = null; // ask again next time
    return version;
  }

  private async askVersion(): Promise<string> {
    try {
      const response = await fetch(new URL(this.app.versionUrl, location.origin));
      const { version } = (await response.json()) as { version?: unknown };
      if (response.ok && typeof version === 'string' && /^\w[\w.+-]{0,39}$/.test(version)) return version;
    } catch {
      // the server does not say
    }
    return UNKNOWN;
  }
}
