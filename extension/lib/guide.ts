// Shows one step on the page and keeps it right while the user works: the cursor
// moves from "open this first" to the control once it appears, and finds the control
// again when the app redraws it. A step with a check (a recipe's) is watched: once it has
// worked, the guide moves on by itself.

import { isRendered } from './locate';
import type { CardView, Expect, Place, PointResult, Seen, StartReply, Step, StepDone } from './messages';
import { Pointer, plain } from './pointer';
import { destination, type Destination } from './route';
import type { Targeter } from './target';

const CHECK_MS = 250;
/** How long after the user used a step's control its check may take to come true. */
const WORKED_MS = 3000;

/** Keys to show beside the text, unless the text already has them. */
function extraKeys(step: Step, text: string): string | null {
  if (!step.shortcut) return null;
  const flat = (s: string) => s.toLowerCase().replace(/⇧/g, 'shift').replace(/[\s+]/g, '');
  const alone = step.shortcut.length === 1;
  const there = alone
    ? new RegExp(`(^|[\\s(])${step.shortcut.replace(/[^\w]/g, '\\$&')}($|[\\s).,])`, 'i').test(text)
    : flat(text).includes(flat(step.shortcut));
  return there ? null : step.shortcut;
}

const VERBS: Record<string, [CardView['icon'], string]> = {
  slider: ['drag', 'Drag'],
  text_field: ['type', 'Type in'],
  dropdown: ['click', 'Choose in'],
  checkbox: ['click', 'Tick'],
};

/** "Click "Speed"", or "Right-click a clip": a label that is a phrase gets no quotes. */
function named(verb: string, label: string): string {
  return /^(a|an|the|your)\s/i.test(label) ? `${verb} ${label}` : `${verb} "${label}"`;
}

/** The first sentence of an instruction, short enough for a title. */
function headline(text: string): string {
  const first = text.split(/(?<=[.!?])\s/)[0] ?? text;
  return first.length <= 70 ? first.replace(/[.]$/, '') : `${first.slice(0, 67).trimEnd()}…`;
}

function capital(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export class StepGuide {
  private pointer: Pointer | null = null;
  private timer: ReturnType<typeof setInterval> | undefined;
  private at: Element | null = null;
  /** Finds what the server matched. Null: only the registry is used. */
  targeter: Targeter | null = null;

  /** Which step of how many is shown, for the card. */
  private place: Place | null = null;

  /** The step's check was already true when it was shown, so only using its control counts. */
  private metBefore = false;
  /** When the user last used the step's own control (ms), or 0. */
  private usedAt = 0;
  private warned = false;
  private finished = false;
  private listening = false;

  /** Show a step. `lead` is what to do before it, when the cursor skipped ahead. */
  show(step: Step, lead: string[] = [], place: Place | null = null): PointResult {
    this.place = place;
    return this.present(step, lead, destination(step, this.targeter));
  }

  /** Start at the first step with something to point at, or else at the first step.
   * `from`: where on the page the cursor sets off, as the bar's logo (null: where it is). */
  start(steps: Step[], from: { x: number; y: number } | null = null): StartReply {
    if (from) {
      if (!this.pointer?.attached) this.pointer = new Pointer();
      this.pointer.launchFrom(from);
    }
    const total = steps.length;
    for (const [index, step] of steps.entries()) {
      const to = destination(step, this.targeter);
      if (to.status === 'found' || to.status === 'opener') {
        const lead = steps.slice(0, index).map((s) => plain(s.instruction));
        this.place = { index, total };
        return { index, result: this.present(step, lead, to) };
      }
    }
    const first = steps[0];
    if (!first) return { index: 0, result: { status: 'text_only', reason: 'no steps' } };
    return { index: 0, result: this.show(first, [], { index: 0, total }) };
  }

  /** What the card shows now, for a card frame that has just loaded. */
  get view(): CardView | null {
    return this.pointer?.attached ? this.pointer.view : null;
  }

  /** The card frame measured its content. */
  fit(height: number): void {
    this.pointer?.fit(height);
  }

  clear(): void {
    clearInterval(this.timer);
    this.pointer?.clear();
    this.pointer = null;
    this.at = null;
  }

  private present(step: Step, lead: string[], to: Destination): PointResult {
    clearInterval(this.timer);
    const result = this.draw(step, lead, to);
    this.usedAt = 0;
    this.warned = this.finished = false;
    if (step.expect) {
      this.listen();
      this.metBefore = this.passes(step.expect);
    }
    if (step.ui_id || step.match || step.expect) {
      this.timer = setInterval(() => this.check(step, lead), CHECK_MS);
    }
    return result;
  }

  /** Notes when the user uses the control the step points at. Only reads: the click goes
   * on to the app as it would have. */
  private listen(): void {
    if (this.listening) return;
    this.listening = true;
    const used = (e: Event) => {
      if (this.at && !this.onOpener && e.target instanceof Node && this.at.contains(e.target)) {
        this.usedAt = performance.now();
      }
    };
    for (const type of ['click', 'contextmenu', 'change']) document.addEventListener(type, used, true);
  }

  /** All the controls it shows are on screen, and none it hides. */
  private passes(expect: Expect): boolean {
    const there = (seen: Seen) => this.targeter?.find(seen.match, false)?.at === 'control';
    return expect.shows.every(there) && !expect.hides.some(there);
  }

  /** True once the step has worked: it came true after the step was shown, or right after
   * the user used its control. Says so on the card when using it did not work. */
  private worked(step: Step, expect: Expect): boolean {
    if (this.finished || !this.targeter) return this.finished;
    const ok = this.passes(expect);
    if (ok && (!this.metBefore || this.usedAt > 0)) {
      this.finished = true;
      clearInterval(this.timer);
      const done: StepDone = { kind: 'doclens:step-done', index: this.place?.index ?? 0 };
      void browser.runtime.sendMessage(done).catch(() => undefined);
      return true;
    }
    if (!ok) this.metBefore = false; // from now on it can come true by what the user does
    if (this.usedAt > 0 && !this.warned && performance.now() - this.usedAt > WORKED_MS) {
      this.warned = true;
      const missing = expect.shows[0]?.label;
      const stays = expect.hides[0]?.label;
      const what = missing ? `"${missing}" did not appear` : `"${stays}" is still there`;
      this.pointer?.remark(`That did not seem to work: ${what}. Try ${step.label ? `"${step.label}"` : 'it'} again.`);
    }
    return false;
  }

  private check(step: Step, lead: string[]): void {
    if (step.expect && this.worked(step, step.expect)) return;
    const gone = this.at !== null && !isRendered(this.at);
    let to = destination(step, this.targeter, false);
    // The way is clear but the control is out of view: scroll to it once.
    if (this.at !== null && gone && to.status !== 'found' && to.status !== 'opener') {
      to = destination(step, this.targeter);
    }
    if (to.status === 'found' || to.status === 'opener') {
      if (to.element !== this.at && (gone || this.at === null || this.onOpener)) this.draw(step, lead, to);
    } else if (gone) {
      this.draw(step, lead, to);
    }
  }

  private onOpener = false;

  /** The card for a step, with the parts every kind of step shares. */
  private card(
    step: Step,
    icon: CardView['icon'],
    title: string,
    body: string,
    keys: string | null = null,
    mark: string | null = null,
  ): CardView {
    const notes = [
      step.origin === 'page' ? 'Found on the page, not in the docs: check it is the right one.' : null,
      step.destructive ? 'Changes or removes work. DocLens only points; it never clicks.' : null,
    ].filter(Boolean);
    return {
      icon: step.destructive ? 'warn' : icon,
      title,
      body,
      keys,
      mark,
      index: this.place?.index ?? null,
      total: this.place?.total ?? null,
      danger: step.destructive,
      note: notes.join(' ') || null,
    };
  }

  private draw(step: Step, lead: string[], to: Destination): PointResult {
    if (!this.pointer?.attached) this.pointer = new Pointer();
    const pointer = this.pointer;
    const own = plain(step.instruction);
    const text = [...lead, own].join('\n');
    this.at = to.status === 'found' || to.status === 'opener' ? to.element : null;
    this.onOpener = to.status === 'opener';
    switch (to.status) {
      case 'found': {
        const note = to.disabled ? '\nIt is greyed out now: something else has to be done first.' : '';
        const [icon, verb] = VERBS[step.element_type ?? ''] ?? ['click', 'Click'];
        const title = step.label ? named(verb, step.label) : headline(own);
        const view = this.card(step, icon, title, text + note, extraKeys(step, own), step.label);
        const drawn = pointer.pointAt(to.element, view);
        const box = to.element.getBoundingClientRect();
        return {
          status: 'pointed',
          method: to.method,
          rect: { x: box.x, y: box.y, width: box.width, height: box.height },
          drawn,
          ambiguous: to.ambiguous,
          labelMatch: to.labelMatch,
          scrolled: to.scrolled,
          ...(to.disabled ? { disabled: true } : {}),
        };
      }
      case 'opener': {
        const title = `First, ${named(to.action, to.label).replace(/^./, (c) => c.toLowerCase())}`;
        const icon = to.action === 'right-click' ? 'right-click' : 'click';
        const view = { ...this.card(step, icon, title, `Then: ${text}`, null, to.label), danger: false };
        const drawn = pointer.pointAt(to.element, view);
        return { status: 'opener', label: to.label, action: to.action, selector: to.selector, drawn };
      }
      case 'keys':
        pointer.showCard(this.card(step, 'keys', `Press ${to.keys}`, text, to.keys));
        return to;
      case 'text_only':
        pointer.showCard(this.card(step, 'info', headline(own), text));
        return to;
      case 'not_found': {
        if (to.needed) {
          pointer.showCard(this.card(step, 'info', capital(to.reason), `Then: ${text}`));
        } else {
          const how = step.menu_path ? `\nWhere: ${step.menu_path.join(' > ')}` : '';
          pointer.showCard(this.card(step, 'info', headline(own), `Not on screen right now.\n${text}${how}`));
        }
        return { status: 'not_found', reason: to.reason };
      }
    }
  }
}
