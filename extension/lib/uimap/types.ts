// The live UI map: what is on the page right now, as data. Built in the content
// script from the page's own DOM (decision 112); nothing in it is guessed.

export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** One way to find an element again. `matches`: how many elements in the map fit it. */
export interface Locator {
  by: 'role' | 'testid' | 'aria' | 'text' | 'css' | 'xpath' | 'near';
  value: string;
  /** For `role` and `near`: the element's role. */
  role?: string;
  matches: number;
}

export interface ElementState {
  disabled?: boolean;
  expanded?: boolean;
  checked?: boolean;
  /** aria-selected, or the app's own class for the chosen tab or tool. */
  selected?: boolean;
  pressed?: boolean;
}

/** `area`: another part of the page that has an id or a label. Only there when asked for. */
export type Kind = 'control' | 'heading' | 'dialog' | 'canvas' | 'frame' | 'area';

export interface UiElement {
  /** Valid for this snapshot only. */
  id: string;
  kind: Kind;
  role: string;
  name: string;
  /** Where the name came from. `near`: the element has none, so it is the text beside it. */
  nameFrom: 'labelledby' | 'aria' | 'label' | 'text' | 'title' | 'placeholder' | 'alt' | 'near' | 'app' | 'none';
  /** Its own visible text, when that is not its name. */
  text?: string;
  ariaLabel?: string;
  title?: string;
  testId?: string;
  tag: string;
  state: ElementState;
  /** Rendered: laid out and not hidden by style. It may still be scrolled away. */
  visible: boolean;
  /** Some of it is inside the window, not cut off by a scrolling panel nor wholly under a
   * column or header pinned in one. */
  inViewport: boolean;
  /** Something else is drawn over it, such as an open dialog. */
  covered: boolean;
  /** In window pixels, also inside frames. A hidden control has a zero box. */
  box: Box;
  /** Panels and sections around it, outermost first. */
  parentPath: string[];
  nearbyText: string;
  /** CSS of the shadow hosts and frames around it, outermost first. Empty: the page itself. */
  scope: string[];
  /** Others read exactly the same: this is the nth of so many, in page order. */
  twin?: { n: number; of: number };
  /** Holds the user's own text (a clip or file name), which was left out. */
  userContent?: boolean;
  locators: Locator[];
}

export interface UiMap {
  app: string | null;
  url: string;
  /** Goes up each time the page has changed since the last snapshot. */
  revision: number;
  viewport: { w: number; h: number };
  elements: UiElement[];
  /** Nothing is left out silently. */
  omitted: {
    /** Password, payment and one-time-code fields. */
    sensitive: number;
    /** Over the size cap; the least reachable go first. */
    overCap: number;
    /** Frames from another site, which cannot be read. Each is in the map as a `frame`. */
    foreignFrames: number;
  };
  /** How long it took to build, in milliseconds. */
  ms: number;
}

/** What an app's page needs said about it. */
export interface AppUi {
  /** Elements showing the user's own text: they get this label, and the text stays in the page. */
  userContent: { selector: string; label: string }[];
  /** Where the names the user gave are shown. They are cut out of every text in the map,
   * since an app repeats them (a file name in the Inspector, in a message). */
  userNames: string[];
  /** The app puts user text in “curly quotes” (Delete “Main”): cut out what is inside. */
  userTextInQuotes?: boolean;
  /** Things that say too little about themselves, such as a canvas. In a label here and in
   * `rows`, {data-x} stands for that attribute of the element. */
  labels: { selector: string; label: string }[];
  /** Repeated rows with the same controls: "Track {data-track}" tells one from the next. */
  rows: { selector: string; label: string }[];
  /** Classes that mark the chosen tab, tool or item, where the app sets no ARIA state. */
  selectedClass: string[];
}
