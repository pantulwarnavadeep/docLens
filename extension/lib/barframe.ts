// Holds the ask bar's frame over the page. Hiding keeps the frame, so a question still
// being answered is not cut off; the page gets the keyboard back where it had it.
// The user can move the bar; it stays where they leave it, on every page, and inside the
// window.

/** Where the user left the bar: its top left corner, in pixels. None: top, in the middle. */
const PLACE = 'barPlace';
/** How close the bar may come to the window's edges. */
const EDGE = 8;
/** Two clicks on the bar's handle this close together (ms): put it back. */
const DOUBLE = 400;

type Point = { x: number; y: number };

const STYLE = `
:host { all: initial; }
iframe { position: fixed; top: 18px; left: 50%; transform: translateX(-50%);
  width: min(680px, calc(100vw - 32px)); height: 60px; border: 0; z-index: 2147483647;
  border-radius: 30px; color-scheme: normal; display: none;
  background: rgba(23, 34, 47, .66); backdrop-filter: blur(14px) saturate(1.6);
  -webkit-backdrop-filter: blur(14px) saturate(1.6);
  box-shadow: 0 16px 40px rgba(0, 0, 0, .5), inset 0 0 0 1px rgba(197, 208, 219, .14); }
iframe.tall { border-radius: 22px; }
iframe.open { display: block; }
/* While the bar is moved: over the whole window, so the pointer stays ours when it leaves
   the bar's frame, and the app does not see the drag. */
.catch { position: fixed; inset: 0; z-index: 2147483647; cursor: grabbing; display: none; }
.catch.on { display: block; }
`;

export class BarFrame {
  private host: HTMLElement | null = null;
  private frame: HTMLIFrameElement | null = null;
  private before: Element | null = null;
  private catcher: HTMLElement | null = null;
  private place: Point | null = null;
  /** Where in the bar the pointer holds it, while it is moved. */
  private held: Point | null = null;
  private moved = false;
  private grabbedAt = 0;
  private clickedAt = -Infinity;
  /** Where the logo is inside the frame, as the bar measured it. */
  private mark: Point | null = null;

  get open(): boolean {
    return this.frame?.classList.contains('open') ?? false;
  }

  show(): void {
    if (!this.frame) this.build();
    if (!this.open) this.before = document.activeElement;
    this.frame!.classList.add('open');
    this.frame!.focus();
  }

  hide(): void {
    if (!this.open) return;
    this.letGo();
    this.frame!.classList.remove('open');
    const before = this.before as HTMLElement | null;
    this.before = null;
    if (before?.isConnected && typeof before.focus === 'function') before.focus();
    else window.focus();
  }

  /** The middle of the bar's logo on the page, while the bar is open and has said where. */
  logo(): Point | null {
    if (!this.open || !this.mark) return null;
    const box = this.frame!.getBoundingClientRect();
    return { x: box.left + this.mark.x, y: box.top + this.mark.y };
  }

  fit(height: number, logo?: Point): void {
    if (!this.frame) return;
    if (logo) this.mark = logo;
    const h = Math.max(60, Math.min(240, Math.ceil(height)));
    this.frame.style.height = `${h}px`;
    this.frame.classList.toggle('tall', h > 64);
    this.apply(); // taller, it may now cross the bottom edge
  }

  /** From the bar itself: taken hold of, let go, the arrow keys, or put back. */
  move(phase: 'grab' | 'drop' | 'by' | 'reset', dx: number, dy: number): void {
    if (!this.frame) return;
    if (phase === 'reset') return this.reset();
    if (phase === 'drop') return this.letGo();
    if (phase === 'by') {
      const box = this.frame.getBoundingClientRect();
      this.place = { x: box.left + dx, y: box.top + dy };
      this.apply();
      void browser.storage.local.set({ [PLACE]: this.place });
      return;
    }
    const now = performance.now();
    if (now - this.clickedAt < DOUBLE) {
      this.clickedAt = -Infinity;
      return this.reset();
    }
    this.held = { x: dx, y: dy };
    this.moved = false;
    this.grabbedAt = now;
    this.catcher!.classList.add('on');
  }

  private reset(): void {
    this.letGo();
    this.place = null;
    this.apply();
    void browser.storage.local.remove(PLACE);
  }

  /** The pointer over the window while the bar is held. Nothing of it reaches the app. */
  private follow = (e: Event): void => {
    e.stopPropagation();
    if (!this.held) return;
    const pointer = e as PointerEvent;
    if (e.type === 'pointermove' && pointer.buttons !== 0) {
      if (!this.moved) {
        try {
          this.catcher!.setPointerCapture(pointer.pointerId); // past the window's edge too
        } catch {
          // the pointer is not down here: it is still followed while over the window
        }
      }
      this.place = { x: pointer.clientX - this.held.x, y: pointer.clientY - this.held.y };
      this.moved = true;
      this.apply();
    } else if (e.type === 'pointerdown' && !this.moved && performance.now() - this.grabbedAt < DOUBLE) {
      this.reset(); // the second click of a double-click, before the first was let go here
    } else if (e.type !== 'click') {
      this.letGo(); // let go, or a move with no button held: it was let go elsewhere
    }
  };

  private letGo(): void {
    if (!this.held) return;
    this.held = null;
    this.catcher!.classList.remove('on');
    if (this.moved) void browser.storage.local.set({ [PLACE]: this.place });
    else this.clickedAt = this.grabbedAt;
  }

  /** Puts the frame where the user left it, moved back inside the window if needed. */
  private apply(): void {
    const style = this.frame?.style;
    if (!style) return;
    if (!this.place) {
      style.left = style.top = style.transform = '';
      return;
    }
    const { width, height } = this.frame!.getBoundingClientRect();
    const x = Math.max(EDGE, Math.min(this.place.x, innerWidth - width - EDGE));
    const y = Math.max(EDGE, Math.min(this.place.y, innerHeight - height - EDGE));
    style.left = `${Math.round(x)}px`;
    style.top = `${Math.round(y)}px`;
    style.transform = 'none';
  }

  private build(): void {
    this.host = document.createElement('doclens-ask');
    const root = this.host.attachShadow({ mode: 'closed' });
    const style = document.createElement('style');
    style.textContent = STYLE;
    this.frame = document.createElement('iframe');
    this.frame.title = 'Ask DocLens';
    this.frame.setAttribute('allowtransparency', 'true');
    this.frame.src = browser.runtime.getURL('/askbar.html');
    this.catcher = document.createElement('div');
    this.catcher.className = 'catch';
    for (const type of ['pointermove', 'pointerup', 'pointercancel', 'pointerdown', 'click']) {
      this.catcher.addEventListener(type, this.follow);
    }
    root.append(style, this.frame, this.catcher);
    document.documentElement.append(this.host);
    addEventListener('resize', () => this.apply());
    void browser.storage.local.get(PLACE).then((stored) => {
      const place = stored[PLACE] as Point | undefined;
      if (this.held || this.place || typeof place?.x !== 'number' || typeof place?.y !== 'number') return;
      this.place = place;
      this.apply();
    });
  }
}
