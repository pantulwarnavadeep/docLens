// Shows one step on the page and keeps it right while the user works: the cursor
// moves from "open this first" to the control once it appears, and finds the control
// again when the app redraws it.

import { isRendered } from './locate';
import type { PointResult, StartReply, Step } from './messages';
import { Pointer, plain } from './pointer';
import { destination, type Destination } from './route';
import type { Targeter } from './target';

const CHECK_MS = 250;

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

export class StepGuide {
  private pointer: Pointer | null = null;
  private timer: ReturnType<typeof setInterval> | undefined;
  private at: Element | null = null;
  /** Finds what the server matched. Null: only the registry is used. */
  targeter: Targeter | null = null;

  /** Show a step. `lead` is what to do before it, when the cursor skipped ahead. */
  show(step: Step, lead: string[] = []): PointResult {
    return this.present(step, lead, destination(step, this.targeter));
  }

  /** Start at the first step with something to point at, or else at the first step. */
  start(steps: Step[]): StartReply {
    for (const [index, step] of steps.entries()) {
      const to = destination(step, this.targeter);
      if (to.status === 'found' || to.status === 'opener') {
        const lead = steps.slice(0, index).map((s) => plain(s.instruction));
        return { index, result: this.present(step, lead, to) };
      }
    }
    const first = steps[0];
    if (!first) return { index: 0, result: { status: 'text_only', reason: 'no steps' } };
    return { index: 0, result: this.show(first) };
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
    if (step.ui_id || step.match) this.timer = setInterval(() => this.check(step, lead), CHECK_MS);
    return result;
  }

  private check(step: Step, lead: string[]): void {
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

  private draw(step: Step, lead: string[], to: Destination): PointResult {
    if (!this.pointer?.attached) this.pointer = new Pointer();
    const pointer = this.pointer;
    const own = plain(step.instruction);
    const text = [...lead, own].join('\n');
    this.at = to.status === 'found' || to.status === 'opener' ? to.element : null;
    this.onOpener = to.status === 'opener';
    switch (to.status) {
      case 'found': {
        const note = to.disabled ? '\n(It is greyed out now: something else has to be done first.)' : '';
        const drawn = pointer.pointAt(to.element, text + note, step.destructive, extraKeys(step, own));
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
        const first = `First, ${to.action} ${to.label}.`;
        const drawn = pointer.pointAt(to.element, `${first}\nThen: ${text}`, false);
        return { status: 'opener', label: to.label, action: to.action, selector: to.selector, drawn };
      }
      case 'keys':
        pointer.showKeys(to.keys, text);
        return to;
      case 'text_only':
        pointer.showText(text);
        return to;
      case 'not_found': {
        const how = step.menu_path ? `\n${step.menu_path.join(' > ')}` : '';
        pointer.showText(to.needed ? `${to.reason}.\nThen: ${text}` : text + how);
        return { status: 'not_found', reason: to.reason };
      }
    }
  }
}
