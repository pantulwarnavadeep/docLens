// Holds the ask bar's frame over the page. Hiding keeps the frame, so a question still
// being answered is not cut off; the page gets the keyboard back where it had it.

const STYLE = `
:host { all: initial; }
iframe { position: fixed; top: 18px; left: 50%; transform: translateX(-50%);
  width: min(680px, calc(100vw - 32px)); height: 60px; border: 0; z-index: 2147483647;
  border-radius: 30px; color-scheme: normal; display: none;
  background: rgba(24, 24, 31, .62); backdrop-filter: blur(14px) saturate(1.6);
  -webkit-backdrop-filter: blur(14px) saturate(1.6);
  box-shadow: 0 16px 40px rgba(0, 0, 0, .5), inset 0 0 0 1px rgba(255, 255, 255, .1); }
iframe.tall { border-radius: 22px; }
iframe.open { display: block; }
`;

export class BarFrame {
  private host: HTMLElement | null = null;
  private frame: HTMLIFrameElement | null = null;
  private before: Element | null = null;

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
    this.frame!.classList.remove('open');
    const before = this.before as HTMLElement | null;
    this.before = null;
    if (before?.isConnected && typeof before.focus === 'function') before.focus();
    else window.focus();
  }

  fit(height: number): void {
    if (!this.frame) return;
    const h = Math.max(60, Math.min(240, Math.ceil(height)));
    this.frame.style.height = `${h}px`;
    this.frame.classList.toggle('tall', h > 64);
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
    root.append(style, this.frame);
    document.documentElement.append(this.host);
  }
}
