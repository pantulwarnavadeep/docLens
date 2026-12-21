// Guided exploring: while the user clicks around, note which click led from which screen to
// which. Clicks and right-clicks only; nothing typed is kept. The app works as always.
//
// A task, recorded with the user's own words for it, keeps every click in order, also those
// that open nothing (dragging a slider): the words and the controls they lead to are a test
// of whether questions are understood however they are put.

import type { RecordStatus } from './messages';
import type { LiveMap } from './uimap/live';
import { Places } from './uimap/places';
import type { Saved } from './uimap/resolve';
import { keysOf, screenOf } from './uimap/screen';

export interface RecordedStep {
  from: string;
  to: string;
  action: 'click' | 'right-click';
  control: string;
}

export interface RecordedTask {
  /** The user's ways of asking for it, the first being the main one. */
  asked: string[];
  /** Every click, in order. */
  steps: RecordedStep[];
}

/** What an export holds. `doclens explore --add` reads the way around; `doclens
 * wording-eval --recording` reads the tasks. */
export interface Recording {
  doclens: 'recording';
  format: 1;
  app: string;
  version: string;
  controls: Record<string, Saved>;
  screens: Record<string, string[]>;
  steps: RecordedStep[];
  tasks?: RecordedTask[];
}

const KEY = 'recording';
/** Keeps well under the 10 MB an extension may store. */
const MAX_SCREENS = 150;
const SETTLE_MS = 250;
const MAX_LOOKS = 8;
const MAX_TASKS = 200;
const MAX_WAYS = 10;
const MAX_ASKED = 300;
const MAX_TASK_STEPS = 30;

/** The ways of asking the user typed, one a line; blank lines and repeats dropped. */
export function waysOfAsking(text: string): string[] {
  const ways = text.split('\n').map((line) => line.trim().slice(0, MAX_ASKED)).filter(Boolean);
  return [...new Set(ways)].slice(0, MAX_WAYS);
}

export async function loadRecording(app: string, version: string): Promise<Recording> {
  const stored = (await browser.storage.local.get(KEY))[KEY] as Recording | undefined;
  if (stored?.app === app && stored.version === version) return stored;
  return { doclens: 'recording', format: 1, app, version, controls: {}, screens: {}, steps: [] };
}

export const clearRecording = () => browser.storage.local.remove(KEY);

interface Pressed {
  from: string;
  control: string;
}

export class Recorder {
  private readonly ends = new AbortController();
  /** The press that has not become a click yet, or whose result is still awaited. */
  private pressed: Pressed | null = null;
  private waiting: ReturnType<typeof setTimeout> | undefined;
  private saving: Promise<unknown> = Promise.resolve();
  /** The task being recorded, if any. */
  private readonly task: RecordedTask | null;

  constructor(
    private readonly live: LiveMap,
    private readonly data: Recording,
    /** True while the clicks are not meant for the app. */
    private readonly paused: () => boolean,
    private readonly changed: (status: RecordStatus) => void,
    asked: string[] = [],
  ) {
    this.task = asked.length > 0 ? { asked, steps: [] } : null;
    const how = { capture: true, passive: true, signal: this.ends.signal };
    window.addEventListener('pointerdown', (e) => this.press(e), how);
    window.addEventListener('click', (e) => this.release(e, 'click'), how);
    window.addEventListener('contextmenu', (e) => this.release(e, 'right-click'), how);
  }

  get status(): RecordStatus {
    return { ...statusOf(this.data), on: !this.ends.signal.aborted, task: this.task !== null };
  }

  /** Stop, once the last click is noted. A task with clicks is kept. */
  async stop(): Promise<void> {
    this.ends.abort();
    clearTimeout(this.waiting);
    await this.saving;
    if (this.task && this.task.steps.length > 0) {
      const tasks = (this.data.tasks ??= []);
      if (tasks.length < MAX_TASKS) tasks.push(this.task);
      await this.save();
    }
  }

  /** Before the app reacts: where the user is, and on what they press. */
  private press(e: PointerEvent): void {
    if (!e.isTrusted || this.paused()) return;
    clearTimeout(this.waiting);
    const snap = this.live.take();
    const hit = e.composedPath()[0];
    const place = hit instanceof Element ? new Places(snap).around(hit) : null;
    const control = place && keysOf(snap.map).get(place.about);
    this.pressed = control ? { from: this.note(), control } : null;
  }

  private release(e: MouseEvent, action: RecordedStep['action']): void {
    const { pressed } = this;
    this.pressed = null;
    if (!pressed || !e.isTrusted || this.paused()) return;
    // Menus and dialogs may take a moment, so look until two looks agree.
    let before = '';
    let looks = 0;
    const look = () => {
      this.live.take();
      const now = screenOf(this.live.map!, new Set(Object.keys(this.data.controls))).id;
      if (now !== before && ++looks < MAX_LOOKS) {
        before = now;
        this.waiting = setTimeout(look, SETTLE_MS);
        return;
      }
      this.add({ ...pressed, to: this.note(), action });
    };
    this.waiting = setTimeout(look, SETTLE_MS);
  }

  /** Keep the screen of the last map, and return its id. */
  private note(): string {
    const screen = screenOf(this.live.map!, new Set(Object.keys(this.data.controls)));
    Object.assign(this.data.controls, screen.fresh);
    this.data.screens[screen.id] ??= screen.keys;
    return screen.id;
  }

  private add(step: RecordedStep): void {
    const same = (s: RecordedStep) => s.from === step.from && s.control === step.control && s.action === step.action;
    const known = this.data.controls[step.control] !== undefined;
    if (step.from !== step.to && known && !this.data.steps.some(same)) {
      this.data.steps.push(step);
    }
    const last = this.task?.steps.at(-1);
    const again = last && last.control === step.control && last.action === step.action;
    if (this.task && known && !again && this.task.steps.length < MAX_TASK_STEPS) this.task.steps.push(step);
    if (Object.keys(this.data.screens).length >= MAX_SCREENS) this.ends.abort();
    void this.save().then(() => this.changed(this.status));
  }

  private save(): Promise<unknown> {
    this.saving = this.saving
      .then(() => browser.storage.local.set({ [KEY]: this.data }))
      .catch((error: unknown) => console.warn('DocLens: could not keep the recording', error));
    return this.saving;
  }
}

export function statusOf(data: Recording): Omit<RecordStatus, 'on' | 'task'> {
  const tasks = (data.tasks ?? []).map((t) => `${t.asked[0]} (${t.steps.length} ${t.steps.length === 1 ? 'click' : 'clicks'})`);
  return { steps: data.steps.length, screens: Object.keys(data.screens).length, tasks };
}
