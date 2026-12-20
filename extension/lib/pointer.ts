// The fake cursor: an overlay drawn over the page, never part of it.
//
// It lives in a closed shadow root, ignores the mouse (pointer-events: none), and
// shows text only through textContent, so model output can never become HTML in
// the page. While pointing it follows the target every frame, so scrolling,
// resizing and layout changes keep it on the control.

import type { Drawn } from './messages';
import { originOf } from './uimap/tree';

const STYLE = `
:host { all: initial; }
.layer { position: fixed; inset: 0; pointer-events: none; z-index: 2147483647;
  font: 13px/1.4 system-ui, sans-serif; }
.ring { position: fixed; border: 2px solid #2563eb; border-radius: 6px;
  box-shadow: 0 0 0 4px rgba(37, 99, 235, .25); transition: all .25s ease; display: none; }
.ring.danger { border-color: #dc2626; box-shadow: 0 0 0 4px rgba(220, 38, 38, .25); }
.cursor { position: fixed; width: 22px; height: 22px; transition: left .45s ease, top .45s ease;
  display: none; filter: drop-shadow(0 1px 2px rgba(0,0,0,.5)); }
.bubble { position: fixed; max-width: 320px; padding: 8px 10px; border-radius: 8px;
  background: #111827; color: #f9fafb; display: none; white-space: pre-wrap; }
.bubble.top { left: 50%; top: 16px; transform: translateX(-50%); }
.keys { display: inline-block; margin-left: 6px; padding: 1px 6px; border-radius: 4px;
  background: #f9fafb; color: #111827; font-weight: 600; }
`;

const ARROW =
  '<svg viewBox="0 0 22 22" width="22" height="22"><path d="M3 2 L3 18 L7.5 13.5 L10.5 20 ' +
  'L13 19 L10 12.5 L16.5 12.5 Z" fill="#2563eb" stroke="#fff" stroke-width="1.5"/></svg>';

/** The arrow's tip inside its 22x22 box (the path starts at 3,2). */
const TIP = { x: 3, y: 2 };

export class Pointer {
  private host: HTMLElement;
  private ring: HTMLDivElement;
  private cursor: HTMLDivElement;
  private bubble: HTMLDivElement;
  private target: Element | null = null;
  private frame = 0;

  constructor(private doc: Document = document) {
    this.host = doc.createElement('doclens-guide');
    const root = this.host.attachShadow({ mode: 'closed' });
    const style = doc.createElement('style');
    style.textContent = STYLE;
    const layer = doc.createElement('div');
    layer.className = 'layer';
    this.ring = doc.createElement('div');
    this.ring.className = 'ring';
    this.cursor = doc.createElement('div');
    this.cursor.className = 'cursor';
    this.cursor.innerHTML = ARROW; // a constant, never model text
    this.bubble = doc.createElement('div');
    this.bubble.className = 'bubble';
    layer.append(this.ring, this.cursor, this.bubble);
    root.append(style, layer);
    doc.documentElement.append(this.host);
    // Start in the middle, so the first move is seen as a move.
    const view = doc.defaultView ?? window;
    this.cursor.style.left = `${view.innerWidth / 2}px`;
    this.cursor.style.top = `${view.innerHeight / 2}px`;
  }

  /** Move the cursor to the element and keep it there. Returns what was drawn. */
  pointAt(element: Element, text: string, danger: boolean, keys: string | null = null): Drawn {
    this.stopFollowing();
    this.target = element;
    this.ring.classList.toggle('danger', danger);
    this.ring.style.display = 'block';
    this.cursor.style.display = 'block';
    void this.cursor.getBoundingClientRect(); // lay out the start position, so the move animates
    this.bubble.classList.remove('top');
    this.setText(text, keys);
    this.follow();
    return this.drawn();
  }

  /** Where the ring and the arrow's tip are placed now (the arrow animates there). */
  drawn(): Drawn {
    const px = (value: string) => Number.parseFloat(value) || 0;
    const view = this.doc.defaultView ?? window;
    const ring = this.ring.style;
    const shown =
      this.host.isConnected &&
      view.getComputedStyle(this.cursor).display !== 'none' &&
      view.getComputedStyle(this.ring).display !== 'none';
    return {
      shown,
      ring: { x: px(ring.left), y: px(ring.top), width: px(ring.width), height: px(ring.height) },
      tip: { x: px(this.cursor.style.left) + TIP.x, y: px(this.cursor.style.top) + TIP.y },
    };
  }

  /** No control to point at: show the keys to press at the top of the page. */
  showKeys(keys: string, text: string): void {
    this.stopFollowing();
    this.ring.style.display = 'none';
    this.cursor.style.display = 'none';
    // Drop the position left by an earlier pointed step, so the class puts it at the top.
    this.bubble.style.left = '';
    this.bubble.style.top = '';
    this.bubble.classList.add('top');
    this.setText(text, keys);
  }

  /** Text only, at the top of the page. */
  showText(text: string): void {
    this.showKeys('', text);
  }

  clear(): void {
    this.stopFollowing();
    this.host.remove();
  }

  get attached(): boolean {
    return this.host.isConnected;
  }

  private setText(text: string, keys: string | null): void {
    this.bubble.replaceChildren(this.doc.createTextNode(text));
    if (keys) {
      const badge = this.doc.createElement('span');
      badge.className = 'keys';
      badge.textContent = keys;
      this.bubble.append(badge);
    }
    this.bubble.style.display = text || keys ? 'block' : 'none';
  }

  private follow(): void {
    const view = this.doc.defaultView ?? window;
    const tick = () => {
      const target = this.target;
      if (!target || !target.isConnected) {
        this.ring.style.display = 'none';
        this.cursor.style.display = 'none';
        return;
      }
      const box = target.getBoundingClientRect();
      const o = originOf(target); // of the frame it is in
      const r = new DOMRect(box.x + o.x, box.y + o.y, box.width, box.height);
      const pad = 3;
      Object.assign(this.ring.style, {
        left: `${r.left - pad}px`,
        top: `${r.top - pad}px`,
        width: `${r.width + 2 * pad}px`,
        height: `${r.height + 2 * pad}px`,
      });
      // The arrow's tip sits at the middle of the control.
      Object.assign(this.cursor.style, {
        left: `${r.left + r.width / 2 - TIP.x}px`,
        top: `${r.top + r.height / 2 - TIP.y}px`,
      });
      const below = r.bottom + 10 + 60 < view.innerHeight;
      Object.assign(this.bubble.style, {
        left: `${Math.max(8, Math.min(r.left, view.innerWidth - 330))}px`,
        top: below ? `${r.bottom + 10}px` : `${Math.max(8, r.top - 70)}px`,
      });
      this.frame = view.requestAnimationFrame(tick);
    };
    tick();
  }

  private stopFollowing(): void {
    if (this.frame) (this.doc.defaultView ?? window).cancelAnimationFrame(this.frame);
    this.frame = 0;
    this.target = null;
  }
}

/** Instruction text for the bubble: no markdown stars, no [n] citation markers. */
export function plain(text: string): string {
  return text
    .replace(/\*\*(.+?)\*\*/g, '$1')
    .replace(/\s*\[\d+\]/g, '')
    .replace(/<\/?kbd>/g, '')
    .trim();
}
