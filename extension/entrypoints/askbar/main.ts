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
  $('.details .glyph').innerHTML = ICONS.panel;
  const tab = await ownTab();
  if (tab === null) return;
  const close = () => void toPage(tab, { kind: 'doclens:bar', open: false });
  const app = (await toPage<PingReply>(tab, { kind: 'doclens:ping' }))?.app;
  const title = APPS.find((a) => a.app === app)?.title;
  if (title) input.placeholder = `Ask how to do something in ${title}…`;
  input.addEventListener('input', () => {
    enter.hidden = !input.value.trim();
  });

  new ResizeObserver(() => {
    void toPage(tab, { kind: 'doclens:frame-size', which: 'bar', height: document.body.scrollHeight });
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

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question || input.disabled) return;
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
  });
}

void main();
