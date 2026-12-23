// Messages between the side panel and the content script, and the API's shapes.

import type { Recording } from './recorder';
import type { Tag, TagFile } from './tags';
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

/** One control that can be used now. */
export interface PageControl {
  key: string;
  role: string;
  name: string;
  title: string;
  near: string;
  panels: string[];
  kind: 'control' | 'canvas' | 'heading' | 'dialog' | 'frame';
  disabled: boolean;
}

/** One of the user's tags. `key` null: the element is not in the page, or is no control. */
export interface PageTag {
  id: string;
  label: string;
  task: string;
  key: string | null;
  open: boolean;
}

/** The page as the local server gets it (core/guide/match.py). */
export interface PageState {
  version: string;
  controls: PageControl[];
  tags: PageTag[];
  /** The user allows cloud models to see this. */
  share: boolean;
}

/** Where the server found a step's control: on the page, or the way to it. */
export interface PageMatch {
  by: 'tag' | 'page' | 'graph';
  on_screen: boolean;
  keys: string[];
  tag: string | null;
  saved: Saved | null;
  route: { key: string; action: string; label: string; saved: Saved }[];
  /** Something of the user's own that this page lacks, such as "Video clip", which the way
   * to the control starts from. Then `route` starts at the app's first screen. */
  needs?: string | null;
}

/** A control a step's check looks for, and where it would be (core/guide/plan.py). */
export interface Seen {
  label: string;
  match: PageMatch;
}

/** What is true once a step is done: a recipe's `then`. */
export interface Expect {
  shows: Seen[];
  hides: Seen[];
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
  match?: PageMatch | null;
  /** page: the docs tie no control to this step; the one the answer names was found by code. */
  origin?: 'docs' | 'page';
  /** How to tell that the step worked. Only recipes say so. */
  expect?: Expect | null;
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
  /** The recipe the steps come from; null: a model wrote them. */
  recipe?: string | null;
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
      /** `key`, `tag` and `healed`: by what the server matched (lib/target). */
      method: 'selector' | 'name' | 'key' | 'tag' | 'healed';
      /** The element's own box. */
      rect: Rect;
      drawn: Drawn;
      ambiguous: boolean;
      labelMatch: boolean;
      scrolled: boolean;
      /** It is greyed out: something has to be done before it works. */
      disabled?: boolean;
    }
  /** The control is hidden, so the cursor shows what to click first. It moves on by itself. */
  | { status: 'opener'; label: string; action: string; selector: string; drawn: Drawn }
  | { status: 'keys'; keys: string }
  | { status: 'not_found'; reason: string }
  | { status: 'text_only'; reason: string };

/** What the step card under the cursor shows (entrypoints/card). Built by the content
 * script from what it draws, so it always says what is on screen. */
export interface CardView {
  icon: 'click' | 'right-click' | 'drag' | 'type' | 'keys' | 'info' | 'warn';
  title: string;
  body: string;
  keys: string | null;
  /** The name of the control the cursor is on, to be highlighted where the card says it. */
  mark: string | null;
  /** Which step of how many, when the guide has several. */
  index: number | null;
  total: number | null;
  danger: boolean;
  note: string | null;
}

/** Content script to its tab's extension frames. */
export interface CardEvent {
  kind: 'doclens:card';
  view: CardView | null;
}

/** Content script to the background: step `index` worked, so the guide moves on. */
export interface StepDone {
  kind: 'doclens:step-done';
  index: number;
}

/** Which step of how many a point or start message is about. */
export interface Place {
  index: number;
  total: number;
}

/** Reply to doclens:start: the step the cursor started at. */
export interface StartReply {
  index: number;
  result: PointResult;
}

export type ToPage =
  | { kind: 'doclens:ping' }
  | { kind: 'doclens:point'; step: Step; place?: Place }
  /** Show the first step that has something to point at. */
  | { kind: 'doclens:start'; steps: Step[] }
  | { kind: 'doclens:clear' }
  /** Show or hide the ask bar: the bar itself, or the hotkey, which toggles it. */
  | { kind: 'doclens:bar'; open: boolean | 'toggle' }
  /** From the card frame: what to show now. */
  | { kind: 'doclens:card-get' }
  /** From the bar or card frame: how tall its content is. */
  /** `logo`: from the bar, the middle of its logo inside the frame, where a guide's cursor
   * sets off from. */
  | { kind: 'doclens:frame-size'; which: 'bar' | 'card'; height: number; logo?: { x: number; y: number } }
  /** From the bar frame: moving it. `grab`: the user took hold of it at (dx, dy) in the
   * bar, and the page follows the pointer until it is let go; `drop`: let go in the bar;
   * `by`: moved by (dx, dy) (the arrow keys); `reset`: back at the top in the middle. */
  | { kind: 'doclens:bar-move'; phase: 'grab' | 'drop' | 'by' | 'reset'; dx: number; dy: number }
  /** What is on the page now (lib/uimap). `maxChars` adds the short form for a prompt. */
  | { kind: 'doclens:map'; maxChars?: number }
  /** What to keep of these elements of the last map (all, without `ids`). */
  | { kind: 'doclens:save'; ids?: string[] }
  /** Find saved elements again. With `log`, repairs are written to the healing log. */
  | { kind: 'doclens:find'; saved: Saved[]; log?: boolean }
  /** What to tell the local server about the page (a PageState without `share`). */
  | { kind: 'doclens:ui' }
  /** The screen as it is now (lib/uimap/screen). `known`: keys already kept. */
  | { kind: 'doclens:screen'; known?: string[] }
  /** Where the control with this key of a screen is now. */
  | { kind: 'doclens:at'; key: string }
  | ToTagger
  | ToRecorder;

/** From the DevTools panel. */
export type ToTagger =
  /** Let the user pick an element. A PickEvent follows. */
  | { kind: 'doclens:tag-pick'; on: boolean }
  | { kind: 'doclens:tag-list' }
  | { kind: 'doclens:tag-save'; tag: Tag }
  | { kind: 'doclens:tag-edit'; id: string; words: Pick<Tag, 'label' | 'task' | 'notes'> }
  | { kind: 'doclens:tag-remove'; id: string }
  /** Point at it; without an id, take the cursor away. */
  | { kind: 'doclens:tag-show'; id?: string }
  | { kind: 'doclens:tag-export' }
  | { kind: 'doclens:tag-import'; json: string }
  | { kind: 'doclens:tag-copy'; from: string };

/** From the DevTools panel: note which click leads from which screen to which. */
export type ToRecorder =
  /** `task`: the user's ways of asking for what they are about to do. */
  | { kind: 'doclens:record'; on: boolean; task?: string[] }
  | { kind: 'doclens:record-status' }
  | { kind: 'doclens:record-export' }
  | { kind: 'doclens:record-clear' };

export interface RecordStatus {
  on: boolean;
  /** A task is being recorded. */
  task: boolean;
  steps: number;
  screens: number;
  /** The recorded tasks, for the user: the main way of asking and the number of clicks. */
  tasks: string[];
}

/** From the content script to the panel, after each recorded click. */
export type RecordEvent = { kind: 'doclens:recorded' } & RecordStatus;
export type RecordExport = { file: Recording } | { error: string };

export interface Picked {
  saved: Saved;
  /** For the user: which element it is. */
  words: string;
  name: string;
}

/** From the content script to the panel, once the user clicked or pressed Escape. */
export type PickEvent = { kind: 'doclens:picked' } & ({ picked: Picked } | { error: string } | { cancelled: true });

export interface TagState {
  id: string;
  label: string;
  task: string;
  notes: string;
  words: string;
  where: string[];
  /** `ready`: can be used now. `hidden`: in the page, but out of sight or covered.
   * `unsure`: several fit. `lost`: not in the page now. */
  status: 'ready' | 'hidden' | 'unsure' | 'lost';
  /** The page had changed, and what is kept of the element was renewed since it was loaded. */
  healed: boolean;
}

export interface TagList {
  app: string;
  version: string;
  tags: TagState[];
  /** How many tags other versions of the app have. */
  others: Record<string, number>;
}

export type TagReply = { ok: true; count?: number; drawn?: Drawn } | { error: string };
export type TagExport = { file: TagFile } | { error: string };

/** DevTools pages cannot reach tabs, so the background script passes their messages on. */
export interface Relay {
  kind: 'doclens:relay';
  tab: number;
  message: ToTagger | ToRecorder;
}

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
