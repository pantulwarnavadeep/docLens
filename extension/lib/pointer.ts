// The fake cursor: an overlay drawn over the page, never part of it.
//
// It lives in a closed shadow root. The ring and the arrow ignore the mouse
// (pointer-events: none). What the step says is shown in a card under the control: an
// extension page in a frame (entrypoints/card), so the page's own scripts get none of its
// clicks or keys, and model text is only ever set as text. While pointing, the overlay
// follows the target every frame, so scrolling, resizing and layout changes keep it on the
// control.

import { LOGO } from './icons';
import type { CardEvent, CardView, Drawn } from './messages';
import { originOf } from './uimap/tree';

/** From the bar's logo: how long the cursor rests there, then how long it glides (ms). */
const REST = 300;
const FLIGHT = 1100;

// Highlighter yellow means "DocLens is pointing here". It is the complement of FableCut's
// violet, so the ring is never taken for the app's own selected or focused state.
const STYLE = `
:host { all: initial; }
.layer { position: fixed; inset: 0; pointer-events: none; z-index: 2147483647; }
.ring { position: fixed; border: 2px solid #ffd84d; border-radius: 8px; display: none;
  box-shadow: 0 0 0 4px rgba(255, 216, 77, .2), 0 0 22px rgba(255, 216, 77, .3);
  transition: left .25s ease, top .25s ease, width .25s ease, height .25s ease; }
.ring.danger { border-color: #ff7a7a;
  box-shadow: 0 0 0 4px rgba(255, 122, 122, .22), 0 0 22px rgba(255, 122, 122, .3); }
/* One pulse when the ring lands on a new control, to catch the eye; never again after. */
.ring.arrive::after { content: ''; position: absolute; inset: -2px; border-radius: inherit;
  border: 2px solid currentColor; color: #ffd84d; animation: arrive .7s ease-out 1 forwards; }
.ring.danger.arrive::after { color: #ff7a7a; }
@keyframes arrive { from { opacity: .9; transform: scale(1); } to { opacity: 0; transform: scale(1.35); } }
.cursor { position: fixed; width: 22px; height: 22px; transition: left .45s ease, top .45s ease;
  display: none; filter: drop-shadow(0 2px 3px rgba(0, 0, 0, .55)); }
.cursor svg { position: absolute; inset: 0; }
.cursor .mark { opacity: 0; color: #eef2f6; }
.cursor .arrow { transform-origin: 3px 2px; }
/* Asked from the bar: the cursor is first the bar's own logo, over it. It rests there a
   moment, then glides to the control, turning into the arrow as it leaves. The ring and the
   card wait until it lands. */
.cursor.placed { transition: none; }
.cursor.flight { transition: left ${FLIGHT}ms cubic-bezier(.45, 0, .2, 1) ${REST}ms,
  top ${FLIGHT}ms cubic-bezier(.45, 0, .2, 1) ${REST}ms; }
.cursor.flight .mark { animation: leave ${REST + FLIGHT}ms ease forwards; }
.cursor.flight .arrow { animation: become ${REST + FLIGHT}ms ease forwards; }
@keyframes leave { 0%, 22% { opacity: 1; transform: none; }
  48%, 100% { opacity: 0; transform: scale(.5) rotate(-25deg); } }
@keyframes become { 0%, 26% { opacity: 0; transform: scale(.4); }
  52%, 100% { opacity: 1; transform: none; } }
.layer.flight .ring, .layer.flight .card, .layer.flight .notch { opacity: 0; pointer-events: none; }
/* The card jumps, never slides: on its way it would sit over what the user clicks next. */
.card { position: fixed; width: 340px; height: 120px; border: 0; display: none;
  pointer-events: auto; border-radius: 14px; color-scheme: normal;
  background: rgba(34, 49, 66, .7); backdrop-filter: blur(14px) saturate(1.6);
  -webkit-backdrop-filter: blur(14px) saturate(1.6);
  box-shadow: 0 14px 36px rgba(0, 0, 0, .5), inset 0 0 0 1px rgba(197, 208, 219, .14); }
.card.top { left: 50% !important; top: 16px !important; transform: translateX(-50%); }
/* The card's point, towards the control. */
.notch { position: fixed; width: 18px; height: 9px; display: none;
  background: rgba(34, 49, 66, .7); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  clip-path: polygon(50% 0, 100% 100%, 0 100%); }
.notch.up { clip-path: polygon(0 0, 100% 0, 50% 100%); }
@media (prefers-reduced-motion: reduce) {
  .ring, .cursor { transition: none; }
  .ring.arrive::after { animation: none; }
}
`;

const ARROW =
  '<svg class="arrow" viewBox="0 0 22 22" width="22" height="22"><path d="M3 2 L3 18 L7.5 13.5 L10.5 20 ' +
  'L13 19 L10 12.5 L16.5 12.5 Z" fill="#ffd84d" stroke="#1d1700" stroke-width="1.4" stroke-linejoin="round"/></svg>';

/** The arrow's tip inside its 22x22 box (the path starts at 3,2). */
const TIP = { x: 3, y: 2 };
/** Where on the control the tip goes, as a share of its width and height. */
const TIP_AT = { x: 0.7, y: 0.72 };
const CARD_WIDTH = 340;
const GAP = 12;

export class Pointer {
  private host: HTMLElement;
  private ring: HTMLDivElement;
  private cursor: HTMLDivElement;
  private card: HTMLIFrameElement;
  private notch: HTMLDivElement;
  private target: Element | null = null;
  private layer: HTMLDivElement;
  private frame = 0;
  private height = 120;
  /** Where the next pointAt sets off from, as the bar's logo; null: from where it is. */
  private launch: { x: number; y: number } | null = null;
  private landing: ReturnType<typeof setTimeout> | undefined;
  /** What the card shows now; the card frame asks for it when it has loaded. */
  view: CardView | null = null;

  constructor(private doc: Document = document) {
    this.host = doc.createElement('doclens-guide');
    const root = this.host.attachShadow({ mode: 'closed' });
    const style = doc.createElement('style');
    style.textContent = STYLE;
    const layer = (this.layer = doc.createElement('div'));
    layer.className = 'layer';
    this.ring = doc.createElement('div');
    this.ring.className = 'ring';
    this.cursor = doc.createElement('div');
    this.cursor.className = 'cursor';
    // Constants, never model text. The logo is a copy of the bar's, the size it is there.
    this.cursor.innerHTML = LOGO.replace('<svg ', '<svg class="mark" ') + ARROW;
    this.card = doc.createElement('iframe');
    this.card.className = 'card';
    this.card.title = 'DocLens step';
    this.card.setAttribute('allowtransparency', 'true');
    this.card.src = browser.runtime.getURL('/card.html');
    this.notch = doc.createElement('div');
    this.notch.className = 'notch';
    layer.append(this.ring, this.cursor, this.notch, this.card);
    root.append(style, layer);
    doc.documentElement.append(this.host);
    // Start in the middle, so the first move is seen as a move.
    const view = doc.defaultView ?? window;
    this.cursor.style.left = `${view.innerWidth / 2}px`;
    this.cursor.style.top = `${view.innerHeight / 2}px`;
  }

  /** The next move sets off from here (the middle of the bar's logo), as the logo. */
  launchFrom(at: { x: number; y: number }): void {
    this.launch = at;
  }

  /** Move the cursor to the element and keep it there, with the card under it. */
  pointAt(element: Element, view: CardView): Drawn {
    const moved = element !== this.target;
    const from = this.launch;
    this.launch = null;
    this.land();
    this.stopFollowing();
    this.target = element;
    if (moved && !from) this.pulse();
    this.ring.classList.toggle('danger', view.danger);
    this.ring.style.display = 'block';
    this.cursor.style.display = 'block';
    const still = (this.doc.defaultView ?? window).matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (from && !still) {
      // Put down over the bar's logo at once, then let the glide below start from there.
      this.cursor.classList.add('placed');
      this.cursor.style.left = `${from.x - 11}px`;
      this.cursor.style.top = `${from.y - 11}px`;
      void this.cursor.getBoundingClientRect();
      this.cursor.classList.replace('placed', 'flight');
      this.layer.classList.add('flight');
      this.landing = setTimeout(() => {
        this.land();
        this.pulse();
      }, REST + FLIGHT);
    } else if (from) {
      this.pulse();
    }
    void this.cursor.getBoundingClientRect(); // lay out the start position, so the move animates
    this.card.classList.remove('top');
    this.show(view);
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

  /** No control to point at: the card alone, at the top of the page. */
  showCard(view: CardView): void {
    this.launch = null;
    this.land();
    this.stopFollowing();
    this.ring.style.display = 'none';
    this.cursor.style.display = 'none';
    this.notch.style.display = 'none';
    this.card.style.left = '';
    this.card.style.top = '';
    this.card.classList.add('top');
    this.show(view);
  }

  /** A line under the step on the card shown now. */
  remark(note: string): void {
    if (this.view) this.show({ ...this.view, note });
  }

  /** How tall the card's content is, as the card frame measured it. */
  fit(height: number): void {
    this.height = Math.max(48, Math.min(320, Math.ceil(height)));
    this.card.style.height = `${this.height}px`;
  }

  clear(): void {
    this.land();
    this.stopFollowing();
    this.host.remove();
    this.view = null;
    tell(null);
  }

  get attached(): boolean {
    return this.host.isConnected;
  }

  /** One pulse of the ring, as the cursor arrives. */
  private pulse(): void {
    this.ring.classList.remove('arrive');
    void this.ring.offsetWidth; // restart it
    this.ring.classList.add('arrive');
  }

  /** The glide from the bar is over, or cut short: the ring and the card show. */
  private land(): void {
    clearTimeout(this.landing);
    this.landing = undefined;
    this.cursor.classList.remove('placed', 'flight');
    this.layer.classList.remove('flight');
  }

  private show(view: CardView): void {
    this.view = view;
    this.card.style.display = 'block';
    tell(view);
  }

  private follow(): void {
    const view = this.doc.defaultView ?? window;
    const tick = () => {
      const target = this.target;
      if (!target || !target.isConnected) {
        this.ring.style.display = 'none';
        this.cursor.style.display = 'none';
        this.notch.style.display = 'none';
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
      // The arrow's tip is on the control's lower right, so the arrow hangs below its label
      // instead of covering it.
      Object.assign(this.cursor.style, {
        left: `${r.left + r.width * TIP_AT.x - TIP.x}px`,
        top: `${r.top + r.height * TIP_AT.y - TIP.y}px`,
      });
      // Under the control, or above it when there is no room; never off screen.
      const below = r.bottom + GAP + this.height < view.innerHeight;
      const top = below ? r.bottom + GAP : Math.max(8, r.top - GAP - this.height);
      const middle = r.left + r.width / 2;
      const left = Math.max(8, Math.min(middle - 32, view.innerWidth - CARD_WIDTH - 8));
      Object.assign(this.card.style, { left: `${left}px`, top: `${top}px` });
      // The point stays on the card's edge, under the control's middle where it can.
      const x = Math.max(left + 14, Math.min(middle, left + CARD_WIDTH - 14)) - 9;
      this.notch.classList.toggle('up', !below);
      Object.assign(this.notch.style, {
        display: 'block',
        left: `${x}px`,
        top: `${below ? top - 9 : top + this.height}px`,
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

/** To the card frame of this tab. Other tabs' frames ignore it: they check the sender. */
function tell(view: CardView | null): void {
  void browser.runtime.sendMessage({ kind: 'doclens:card', view } satisfies CardEvent).catch(() => undefined);
}

/** Instruction text for the card: no markdown stars, no [n] citation markers. */
export function plain(text: string): string {
  return text
    .replace(/\*\*(.+?)\*\*/g, '$1')
    .replace(/\s*\[\d+\]/g, '')
    .replace(/<\/?kbd>/g, '')
    .trim();
}
