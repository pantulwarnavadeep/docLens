// Messages between the side panel and the content script, and the API's shapes.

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

/** What the content script did for one step. */
export type PointResult =
  | {
      status: 'pointed';
      method: 'selector' | 'name';
      /** The element's own box. */
      rect: Rect;
      /** What the overlay drew: is it visible, the ring's box, the arrow's tip. */
      drawn: { shown: boolean; ring: Rect; tip: { x: number; y: number } };
      ambiguous: boolean;
      labelMatch: boolean;
      scrolled: boolean;
    }
  | { status: 'keys'; keys: string }
  | { status: 'not_found'; reason: string }
  | { status: 'text_only'; reason: string };

export type ToPage =
  | { kind: 'doclens:ping' }
  | { kind: 'doclens:point'; step: Step }
  | { kind: 'doclens:clear' };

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
