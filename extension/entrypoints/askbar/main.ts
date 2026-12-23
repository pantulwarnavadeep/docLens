// The ask bar the hotkey opens over the app. An extension page in a frame, so the keys
// typed here never reach the app's own shortcuts. It asks through the shared conversation
// (lib/session), so the side panel shows the same answer; when the cursor has somewhere to
// go, the bar gets out of the way and the step card takes over.

import { APPS } from '@/lib/apps';
import { ICONS, LOGO } from '@/lib/icons';
import type { PingReply } from '@/lib/messages';
import { askOnTab, ownTab, toPage, type Session } from '@/lib/session';

const $ = <T extends Element>(selector: string) => document.querySelector(selector) as T;
const form = $<HTMLFormElement>('.bar');
const input = $<HTMLInputElement>('input');
const status = $<HTMLDivElement>('.status');
const said = $<HTMLSpanElement>('.said');
const sweep = $<HTMLSpanElement>('.sweep');
const enter = $<HTMLElement>('.enter');
const details = $<HTMLButtonElement>('.details');

/** The answer's text with the names it puts in bold highlighted, its citations left out.
 * Built from text nodes: model text cannot add elements. */
function fillAnswer(element: Element, text: string): void {
  element.replaceChildren();
  const parts = text.replace(/\s*\[\d+\]/g, '').replace(/<\/?kbd>/g, '').trim().split(/\*\*(.+?)\*\*/g);
  parts.forEach((part, i) => {
    if (i % 2 === 0) return element.append(part);
    const marked = document.createElement('mark');
    marked.textContent = part;
    element.append(marked);
  });
}

function say(text: string, { busy = false, error = false, more = false, answer = false } = {}): void {
  status.hidden = !text;
  status.classList.toggle('error', error);
  status.classList.toggle('busy', busy);
  if (answer) fillAnswer(said, text);
  else said.textContent = text;
  sweep.hidden = !busy;
  details.hidden = !more;
}

/** What the bar says once the answer is in; null when the cursor took over. */
function outcome(session: Session): { text: string; answer: boolean } | null {
  const { reply, error, current, results } = session;
  if (error) return { text: error, answer: false };
  if (!reply) return { text: 'No answer came back. Try asking again.', answer: false };
  if (reply.status === 'not_in_docs') return { text: "The docs don't cover this.", answer: false };
  if (reply.status === 'failed') return { text: `No answer: ${reply.reason}`, answer: false };
  const shown = current === null ? undefined : results[current]?.status;
  if (reply.steps.length > 0 && (shown === 'pointed' || shown === 'opener')) return null;
  return { text: reply.text, answer: true };
}

async function main(): Promise<void> {
  $('.logo').innerHTML = LOGO; // constants
  $('.panel').innerHTML = ICONS.panel;
  $('.close').innerHTML = ICONS.close;
  $('.grip').innerHTML = ICONS.grip;
  $('.details .glyph').innerHTML = ICONS.panel;
  const own = ownTab();
  movable(own); // at once: the bar can be taken hold of as soon as it shows
  // At once too: Enter pressed before the tab is known must not send the form as a page
  // load, which would lose the question. It is asked once the tab is known.
  let ask: ((question: string) => Promise<void>) | null = null;
  let early: string | null = null;
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question || input.disabled) return;
    if (ask) void ask(question);
    else early = question;
  });
  const tab = await own;
  if (tab === null) return;
  const close = () => void toPage(tab, { kind: 'doclens:bar', open: false });
  const app = (await toPage<PingReply>(tab, { kind: 'doclens:ping' }))?.app;
  const title = APPS.find((a) => a.app === app)?.title;
  if (title) input.placeholder = `Ask how to do something in ${title}…`;
  input.addEventListener('input', () => {
    enter.hidden = !input.value.trim();
  });

  const logo = $<HTMLElement>('.logo');
  new ResizeObserver(() => {
    const box = logo.getBoundingClientRect();
    const middle = { x: box.left + box.width / 2, y: box.top + box.height / 2 };
    void toPage(tab, { kind: 'doclens:frame-size', which: 'bar', height: document.body.scrollHeight, logo: middle });
  }).observe(document.body);
  window.addEventListener('focus', () => input.focus());
  input.focus();
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') close();
  });
  // Opening the side panel needs the click itself, so nothing is awaited before it.
  const openPanel = () => void browser.sidePanel.open({ tabId: tab });
  $<HTMLButtonElement>('.panel').onclick = openPanel;
  details.onclick = openPanel;
  $<HTMLButtonElement>('.close').onclick = close;

  ask = async (question: string) => {
    input.disabled = true;
    enter.hidden = true;
    say(title ? `Reading the ${title} docs…` : 'Reading the docs…', { busy: true });
    try {
      const session = await askOnTab(tab, question);
      const said = outcome(session);
      if (said === null) {
        say('');
        input.value = '';
        close();
      } else {
        const more = !session.error || !session.reply;
        say(said.text, { error: Boolean(session.error), more, answer: said.answer });
      }
    } finally {
      input.disabled = false;
      input.focus();
    }
  };
  if (early !== null) void ask(early);
}

/** Lets the user move the bar. The pointer soon leaves this frame, so the page follows it
 * from the moment the bar is taken hold of; this page only says where in the bar that was. */
function movable(own: Promise<number | null>): void {
  // In the order they were made: each waits for the tab, which is found once.
  const move = (phase: 'grab' | 'drop' | 'by' | 'reset', dx = 0, dy = 0) =>
    void own.then((tab) => tab !== null && toPage(tab, { kind: 'doclens:bar-move', phase, dx, dy }));

  document.addEventListener('pointerdown', (e) => {
    const on = e.target as Element;
    const handle = on.closest('.grip, .logo') !== null || on === form || on === status;
    if (!handle || e.button !== 0) return;
    e.preventDefault(); // no text selected, and the question keeps the keyboard
    move('grab', e.clientX, e.clientY);
  });
  // Let go before the page took over: a click.
  document.addEventListener('pointerup', () => move('drop'));

  $<HTMLButtonElement>('.grip').addEventListener('keydown', (e) => {
    const step = e.shiftKey ? 96 : 24;
    const by: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0],
      ArrowRight: [step, 0],
      ArrowUp: [0, -step],
      ArrowDown: [0, step],
    };
    const [dx, dy] = by[e.key] ?? [0, 0];
    if (e.key === 'Home') move('reset');
    else if (dx || dy) move('by', dx, dy);
    else return;
    e.preventDefault();
  });
}

void main();
