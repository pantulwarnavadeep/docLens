// Messages between the side panel and the content script, and the API's shapes.

import type { Saved } from './uimap/resolve';

/** One thing to do before a control is on screen, such as opening its dialog. */
export interface Reach {
  label: string;
  /** null: nothing to point at; `missing` says what is needed. */
  selector: string | null;
  action: string;
  /** CSS that matches once this has been done. */
  done: string | null;
  missing: string | null;
}

export interface Step {
  instruction: string;
  citations: number[];
  ui_id: string | null;
  label: string | null;
  element_type: string | null;
  area: string | null;
  selector: string | null;
  shortcut: string | null;
  menu_path: string[] | null;
  destructive: boolean;
  /** What to do first when the control is not on screen, in order. */
  reach?: Reach[];
}

export interface Source {
  n: number;
  title: string;
  url: string;
  audience: string;
  cited: boolean;
}

export interface GuideReply {
  question: string;
  status: 'answered' | 'not_in_docs' | 'failed';
  text: string;
  grounded: boolean;
  unsupported: string[];
  miscited: string[];
  reason: string;
  model: string | null;
  tries: number;
  citations: number[];
  sources: Source[];
  steps: Step[];
  candidates: number;
}

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** What the overlay drew: is it visible, the ring's box, the arrow's tip. */
export interface Drawn {
  shown: boolean;
  ring: Rect;
  tip: { x: number; y: number };
}

/** What the content script did for one step. */
export type PointResult =
  | {
      status: 'pointed';
      method: 'selector' | 'name';
      /** The element's own box. */
      rect: Rect;
      drawn: Drawn;
      ambiguous: boolean;
      labelMatch: boolean;
      scrolled: boolean;
    }
  /** The control is hidden, so the cursor shows what to click first. It moves on by itself. */
  | { status: 'opener'; label: string; action: string; selector: string; drawn: Drawn }
  | { status: 'keys'; keys: string }
  | { status: 'not_found'; reason: string }
  | { status: 'text_only'; reason: string };

/** Reply to doclens:start: the step the cursor started at. */
export interface StartReply {
  index: number;
  result: PointResult;
}

export type ToPage =
  | { kind: 'doclens:ping' }
  | { kind: 'doclens:point'; step: Step }
  /** Show the first step that has something to point at. */
  | { kind: 'doclens:start'; steps: Step[] }
  | { kind: 'doclens:clear' }
  /** What is on the page now (lib/uimap). `maxChars` adds the short form for a prompt. */
  | { kind: 'doclens:map'; maxChars?: number }
  /** What to keep of these elements of the last map (all, without `ids`). */
  | { kind: 'doclens:save'; ids?: string[] }
  /** Find saved elements again. With `log`, repairs are written to the healing log. */
  | { kind: 'doclens:find'; saved: Saved[]; log?: boolean };

export interface PingReply {
  app: string | null;
  url: string;
}

export function isToPage(message: unknown): message is ToPage {
  return (
    typeof message === 'object' &&
    message !== null &&
    typeof (message as { kind?: unknown }).kind === 'string' &&
    (message as { kind: string }).kind.startsWith('doclens:')
  );
}
