// One conversation per tab, shared by the side panel, the ask bar and the step card. It is
// kept in session storage, which only the extension's own pages can read and which is gone
// when the browser closes. Every page that asks, or moves between steps, goes through here,
// so all three show the same thing.

import { ApiError, guide, loadSettings } from './api';
import { APPS } from './apps';
import type { GuideReply, PageState, PingReply, PointResult, StartReply, ToPage } from './messages';

export interface Session {
  question: string;
  asking: boolean;
  error: string;
  reply: GuideReply | null;
  /** The step shown on the page; null when none is. */
  current: number | null;
  results: Record<number, PointResult>;
}

export const EMPTY: Session = { question: '', asking: false, error: '', reply: null, current: null, results: {} };

const keyOf = (tab: number) => `session:${tab}`;

export async function readSession(tab: number): Promise<Session> {
  const stored = (await browser.storage.session.get(keyOf(tab)))[keyOf(tab)] as Session | undefined;
  return stored ?? EMPTY;
}

async function update(tab: number, change: Partial<Session>): Promise<Session> {
  const next = { ...(await readSession(tab)), ...change };
  await browser.storage.session.set({ [keyOf(tab)]: next });
  return next;
}

/** Calls `seen` with the tab's conversation whenever it changes. Returns the unsubscribe. */
export function watchSession(tab: number, seen: (session: Session) => void): () => void {
  const changed = (changes: Record<string, { newValue?: unknown }>, area: string) => {
    if (area === 'session' && keyOf(tab) in changes) seen((changes[keyOf(tab)]!.newValue as Session) ?? EMPTY);
  };
  browser.storage.onChanged.addListener(changed);
  return () => browser.storage.onChanged.removeListener(changed);
}

export async function toPage<T>(tab: number, message: ToPage): Promise<T | null> {
  try {
    return (await browser.tabs.sendMessage(tab, message, { frameId: 0 })) as T;
  } catch {
    return null; // no content script: not a localhost page, or opened before install
  }
}

/** Ask about the app in `tab`, then show the first step there is something to point at. */
export async function askOnTab(tab: number, question: string): Promise<Session> {
  const settings = await loadSettings();
  await toPage(tab, { kind: 'doclens:clear' });
  await update(tab, { ...EMPTY, question, asking: true });
  if (!settings.token) {
    return update(tab, { asking: false, error: 'Set up DocLens first: open the side panel and enter the API token.' });
  }
  const page = await toPage<PingReply>(tab, { kind: 'doclens:ping' });
  if (!page?.app) {
    const names = APPS.map((a) => a.title).join(', ');
    const error = `Open ${names} in this tab first (reload the tab if it was open before the extension).`;
    return update(tab, { asking: false, error });
  }
  try {
    const ui = await toPage<{ page: Omit<PageState, 'share'> } | { error: string }>(tab, { kind: 'doclens:ui' });
    const reply = await guide(settings, page.app, question, ui && 'page' in ui ? ui.page : null);
    await update(tab, { reply });
    if (reply.steps.length === 0) return update(tab, { asking: false });
    const started = await toPage<StartReply>(tab, { kind: 'doclens:start', steps: reply.steps });
    const index = started?.index ?? 0;
    const result: PointResult = started?.result ?? { status: 'not_found', reason: 'the page did not answer' };
    return update(tab, { asking: false, current: index, results: { [index]: result } });
  } catch (error) {
    return update(tab, { asking: false, error: error instanceof ApiError ? error.message : 'Something went wrong.' });
  }
}

/** Show step `index` of the tab's answer on the page. */
export async function showStep(tab: number, index: number): Promise<Session> {
  const session = await readSession(tab);
  const steps = session.reply?.steps ?? [];
  const step = steps[index];
  if (!step) return session;
  await update(tab, { current: index });
  const place = { index, total: steps.length };
  const result = await toPage<PointResult>(tab, { kind: 'doclens:point', step, place });
  const latest = await readSession(tab);
  return update(tab, {
    results: { ...latest.results, [index]: result ?? { status: 'not_found', reason: 'the page did not answer' } },
  });
}

/** Take the cursor and the card off the page; the answer stays. Stored first: when the
 * card's own ✕ calls this, clearing the page ends the card's frame, and this with it. */
export async function stopGuide(tab: number): Promise<Session> {
  const session = await update(tab, { current: null });
  await toPage(tab, { kind: 'doclens:clear' });
  return session;
}

/** The tab an extension frame is shown in, from the background script. */
export async function ownTab(): Promise<number | null> {
  const reply = (await browser.runtime.sendMessage({ kind: 'doclens:whoami' })) as { tab?: number } | undefined;
  return typeof reply?.tab === 'number' ? reply.tab : null;
}
