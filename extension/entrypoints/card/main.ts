// The step card under the cursor. An extension page in a frame, so the app's scripts get
// none of its clicks or keys. It shows what the content script of its own tab says it is
// drawing, and moves between steps through the shared conversation (lib/session).

import { ICONS } from '@/lib/icons';
import type { CardEvent, CardView } from '@/lib/messages';
import { ownTab, showStep, stopGuide, toPage } from '@/lib/session';

const $ = <T extends Element>(selector: string) => document.querySelector(selector) as T;
const card = $<HTMLDivElement>('.card');
const back = $<HTMLButtonElement>('.back');
const next = $<HTMLButtonElement>('.next');
let shown: CardView | null = null;

/** Sets `text` into `element`, with each mention of `mark` highlighted. Text only, never
 * markup: model text cannot add elements. Returns whether the mark was there. */
function fill(element: Element, text: string, mark: string | null): boolean {
  element.replaceChildren();
  if (!mark) {
    element.textContent = text;
    return false;
  }
  const lower = text.toLowerCase();
  const wanted = mark.toLowerCase();
  let from = 0;
  let found = false;
  for (let at = lower.indexOf(wanted); at >= 0; at = lower.indexOf(wanted, from)) {
    const marked = document.createElement('mark');
    marked.textContent = text.slice(at, at + mark.length);
    element.append(text.slice(from, at), marked);
    from = at + mark.length;
    found = true;
  }
  element.append(text.slice(from));
  return found;
}

function render(view: CardView | null): void {
  shown = view;
  card.hidden = view === null;
  if (!view) return;
  card.classList.toggle('warn', view.icon === 'warn');
  $('.icon').innerHTML = ICONS[view.icon]; // a constant
  const mark = view.mark?.trim() || null;
  // The sentence alone when it names the control itself; a "First, … / Then: …" card
  // keeps its title, which is the part to do now.
  const lead = mark !== null && !view.body.startsWith('Then:') && fill($('.body'), view.body, mark);
  if (!lead) fill($('.body'), view.body, mark);
  card.classList.toggle('lead', lead);
  const title = $('.title');
  fill(title, mark ? view.title.replace(`"${mark}"`, mark) : view.title, mark);
  if (view.keys) {
    const keys = document.createElement('span');
    keys.className = 'keys';
    keys.textContent = view.keys;
    title.append(keys);
  }
  $('.note').textContent = view.note ?? '';

  const steps = view.total !== null && view.index !== null && view.total > 0;
  const last = steps && view.index! >= view.total! - 1;
  $('.count').textContent = steps && view.total! > 1 ? `Step ${view.index! + 1} of ${view.total}` : '';
  const progress = $('.progress');
  progress.replaceChildren();
  if (steps && view.total! > 1 && view.total! <= 12) {
    for (let i = 0; i < view.total!; i++) {
      const bit = document.createElement('i');
      if (i !== view.index) bit.className = i < view.index! ? 'done' : '';
      else bit.className = 'now';
      progress.append(bit);
    }
  }
  back.hidden = !steps || view.total! < 2;
  back.disabled = !steps || view.index === 0;
  next.hidden = !steps;
  next.textContent = last ? 'Done' : 'Next';
  next.title = last ? 'End the guide' : '';
}

async function main(): Promise<void> {
  $('.close').innerHTML = ICONS.close; // constants
  $('.details .glyph').innerHTML = ICONS.panel;
  const tab = await ownTab();
  if (tab === null) return;
  browser.runtime.onMessage.addListener((message: unknown, sender) => {
    const event = message as CardEvent;
    if (event?.kind === 'doclens:card' && sender.tab?.id === tab && sender.frameId === 0) render(event.view);
  });
  new ResizeObserver(() => {
    const height = card.hidden ? 0 : card.getBoundingClientRect().height;
    void toPage(tab, { kind: 'doclens:frame-size', which: 'card', height });
  }).observe(card);
  back.onclick = () => shown?.index != null && void showStep(tab, shown.index - 1);
  next.onclick = () => {
    if (shown?.index == null || shown.total == null) return;
    if (shown.index >= shown.total - 1) void stopGuide(tab);
    else void showStep(tab, shown.index + 1);
  };
  // Opening the side panel needs the click itself, so nothing is awaited before it.
  $<HTMLButtonElement>('.details').onclick = () => void browser.sidePanel.open({ tabId: tab });
  $<HTMLButtonElement>('.close').onclick = () => void stopGuide(tab);
  render((await toPage<{ view: CardView | null }>(tab, { kind: 'doclens:card-get' }))?.view ?? null);
}

void main();
