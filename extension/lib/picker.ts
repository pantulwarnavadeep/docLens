// Lets the user pick an element by clicking it. The page gets none of the mouse or key
// events meanwhile, so picking "Delete" deletes nothing and an open menu stays open.

import { OVERLAY } from './uimap/snapshot';
import { hitDeep, originOf, parentOf, styleOf } from './uimap/tree';

const STYLE = `
:host { all: initial; }
.catch { position: fixed; inset: 0; z-index: 2147483647; cursor: crosshair; }
.ring { position: fixed; border: 2px solid #d97706; background: rgba(217, 119, 6, .15);
  box-sizing: border-box; pointer-events: none; display: none; }
.name { position: fixed; padding: 3px 7px; border-radius: 4px; background: #111827; color: #f9fafb;
  font: 12px/1.4 system-ui, sans-serif; pointer-events: none; display: none; max-width: 360px; }
`;

const SWALLOWED = [
  ...['pointerdown', 'pointerup', 'mousedown', 'mouseup', 'click', 'dblclick', 'auxclick', 'contextmenu'],
  ...['touchstart', 'touchend', 'dragstart', 'keydown', 'keypress', 'keyup'],
];

export interface Aim {
  /** What is ringed. */
  element: Element;
  name: string;
}

export interface PickerOptions {
  /** What would be picked at an element of the page, or null. */
  aim: (hit: Element) => Aim | null;
  picked: (hit: Element | null) => void;
  cancelled: () => void;
}

export class Picker {
  private readonly host = document.createElement(OVERLAY);
  private readonly cover = document.createElement('div');
  private readonly ring = document.createElement('div');
  private readonly name = document.createElement('div');
  private readonly ends = new AbortController();

  constructor(private readonly options: PickerOptions) {
    const root = this.host.attachShadow({ mode: 'closed' });
    const style = document.createElement('style');
    style.textContent = STYLE;
    this.cover.className = 'catch';
    this.ring.className = 'ring';
    this.name.className = 'name';
    this.cover.append(this.ring, this.name);
    root.append(style, this.cover);
    document.documentElement.append(this.host);
    const how = { capture: true, passive: false, signal: this.ends.signal };
    for (const kind of SWALLOWED) window.addEventListener(kind, (e) => this.swallow(e), how);
    window.addEventListener('pointermove', (e) => this.hover(e), how);
    window.addEventListener('wheel', (e) => this.scroll(e), how);
  }

  stop(): void {
    this.ends.abort();
    this.host.remove();
  }

  private swallow(e: Event): void {
    e.stopImmediatePropagation();
    e.preventDefault();
    if (!e.isTrusted) return; // the page cannot pick for the user
    if (e.type === 'keydown' && (e as KeyboardEvent).key === 'Escape') {
      this.stop();
      this.options.cancelled();
    }
    if (e.type === 'click') {
      const hit = this.under(e as MouseEvent);
      this.stop();
      this.options.picked(hit);
    }
  }

  private under(e: MouseEvent): Element | null {
    this.cover.style.pointerEvents = 'none';
    const hit = hitDeep(e.clientX, e.clientY, document);
    this.cover.style.pointerEvents = '';
    return hit;
  }

  private hover(e: PointerEvent): void {
    e.stopImmediatePropagation();
    const hit = this.under(e);
    const aim = hit && this.options.aim(hit);
    this.ring.style.display = this.name.style.display = aim ? 'block' : 'none';
    if (!aim) return;
    const r = aim.element.getBoundingClientRect();
    const o = originOf(aim.element);
    const [x, y] = [r.x + o.x, r.y + o.y];
    Object.assign(this.ring.style, { left: `${x}px`, top: `${y}px`, width: `${r.width}px`, height: `${r.height}px` });
    this.name.textContent = aim.name;
    const below = y + r.height + 30 < window.innerHeight;
    Object.assign(this.name.style, {
      left: `${Math.max(4, Math.min(x, window.innerWidth - 364))}px`,
      top: `${below ? y + r.height + 4 : Math.max(4, y - 28)}px`,
    });
  }

  /** The cover is over every panel, so scrolling is passed on to the one below it. */
  private scroll(e: WheelEvent): void {
    e.stopImmediatePropagation();
    e.preventDefault();
    for (let p = this.under(e); p; p = parentOf(p)) {
      const s = styleOf(p);
      const down = /auto|scroll/.test(s.overflowY) && p.scrollHeight > p.clientHeight;
      const across = /auto|scroll/.test(s.overflowX) && p.scrollWidth > p.clientWidth;
      if (!down && !across) continue;
      p.scrollBy({ left: e.deltaX, top: e.deltaY, behavior: 'instant' });
      return;
    }
  }
}
