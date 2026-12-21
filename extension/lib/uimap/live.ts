// Takes snapshots and counts UI changes between them. The map itself is always built
// fresh: some state, such as `checked`, changes without any event to listen for.

import { OVERLAY, snapshot, type Snapshot } from './snapshot';
import { frameDocument, isFrame, shadowOf } from './tree';
import type { AppUi, UiMap } from './types';

const WATCH: MutationObserverInit = { subtree: true, childList: true, attributes: true, characterData: true };
const EVENTS = ['scroll', 'resize', 'input', 'change', 'toggle', 'transitionend'];

export class LiveMap {
  private revision = 0;
  private changed = true;
  private last: Snapshot | null = null;
  private withAreas = false;
  private taken = 0;
  private watched = new WeakSet<Node>();
  private observer = new MutationObserver((records) => this.note(records));

  constructor(
    private readonly app: string | null,
    private readonly ui: AppUi,
  ) {
    const changed = () => {
      this.changed = true;
    };
    for (const kind of EVENTS) window.addEventListener(kind, changed, { capture: true, passive: true });
  }

  /** `areas`: also the parts of the page that are no controls. */
  take(areas = false): Snapshot {
    this.watch(document);
    this.note(this.observer.takeRecords());
    if (this.changed) this.revision++;
    this.changed = false;
    this.last = snapshot(this.app, this.ui, document, this.revision, areas);
    this.withAreas = areas;
    this.taken = performance.now();
    return this.last;
  }

  /** The last map if the page has not changed since, or else a new one. While the page
   * keeps changing (playback), making maps takes at most a tenth of the time. */
  recent(): UiMap {
    this.note(this.observer.takeRecords());
    if (this.last && !this.withAreas) {
      const { map } = this.last;
      if (!this.changed || performance.now() - this.taken < 10 * map.ms) return map;
    }
    return this.take().map;
  }

  /** The map of the last snapshot. */
  get map(): UiMap | null {
    return this.last?.map ?? null;
  }

  /** The element behind an id of the last snapshot, if it is still in the page. */
  element(id: string): Element | null {
    const e = this.last?.byId.get(id);
    return e?.isConnected ? e : null;
  }

  private note(records: MutationRecord[]): void {
    const ours = (n: Node) => (n as Element).localName === OVERLAY;
    const real = records.some((r) => !ours(r.target) && ![...r.addedNodes, ...r.removedNodes].some(ours));
    if (real) this.changed = true;
  }

  private watch(root: Document | ShadowRoot): void {
    if (!this.watched.has(root)) {
      this.watched.add(root);
      this.observer.observe(root, WATCH);
    }
    for (const e of Array.from(root.querySelectorAll('*'))) {
      if (e.localName === OVERLAY) continue;
      const inside = isFrame(e) ? frameDocument(e) : shadowOf(e);
      if (inside) this.watch(inside);
    }
  }
}
