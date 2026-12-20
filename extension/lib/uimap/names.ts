// What an element is called. Field values are never read, and text the user wrote
// (clip names, file names) is left out.

import { parentOf, styleOf } from './tree';
import type { AppUi, UiElement } from './types';

const ROLES = (
  'button link tab menuitem menuitemcheckbox menuitemradio checkbox radio switch option slider ' +
  'spinbutton textbox searchbox combobox listbox treeitem scrollbar'
).split(' ');

/** Elements that are controls by their tag or role. */
export const NATIVE = [
  'button',
  'a[href]',
  'input:not([type="hidden"])',
  'select',
  'textarea',
  'summary',
  '[contenteditable=""]',
  '[contenteditable="true"]',
  ...ROLES.map((r) => `[role="${r}"]`),
].join(',');

/** Elements whose content is a value, not a name. */
export const FIELD = 'input,select,textarea,[contenteditable=""],[contenteditable="true"]';
const SKIP = 'script,style,noscript,template,svg,canvas,video,audio,kbd,[aria-hidden="true"]';
const HEADS = [1, 2, 3, 4, 5, 6].map((n) => `:scope > h${n}`).join(',') + ',:scope > legend,:scope > summary';
const MAX = 80;
/** Text further off than this is about something else. */
const NEAR_SIBLINGS = 3;
const NEAR_LEVELS = 4;
/** A box with more controls than this is a panel or a bar, not the row of one control. */
const ROW_CONTROLS = 6;

const INPUT_ROLE: Record<string, string> = {
  button: 'button',
  submit: 'button',
  reset: 'button',
  image: 'button',
  file: 'button',
  color: 'button',
  checkbox: 'checkbox',
  radio: 'radio',
  range: 'slider',
  number: 'spinbutton',
  search: 'searchbox',
};
const TAG_ROLE: Record<string, string> = {
  button: 'button',
  a: 'link',
  select: 'combobox',
  textarea: 'textbox',
  summary: 'button',
  canvas: 'canvas',
  dialog: 'dialog',
  legend: 'heading',
};

export function roleOf(e: Element): string {
  const own = e.getAttribute('role')?.trim().split(/\s+/)[0];
  if (own) return own;
  if (e.localName === 'input') return INPUT_ROLE[(e as HTMLInputElement).type] ?? 'textbox';
  if (/^h[1-6]$/.test(e.localName)) return 'heading';
  return TAG_ROLE[e.localName] ?? (e.matches(FIELD) ? 'textbox' : 'clickable');
}

export const squash = (s: string | null | undefined) => (s ?? '').replace(/\s+/g, ' ').trim();
const short = (s: string) => (s.length > MAX ? `${s.slice(0, MAX - 1)}…` : s);
/** A clock or a counter: it names nothing, and it changes. */
const onlyNumbers = (s: string) => /^[\d\s:;.,/%+–-]+$/.test(s);
/** Hidden, though what it stands beside is shown: it is not what the user reads there. */
const unseen = (e: Element, beside: Element) => !e.checkVisibility() && beside.checkVisibility();
const hasWord = (s: string) => /[\p{L}\p{N}]{2}/u.test(s);

/** A name worth hunting for elsewhere. One plain word ("Title") may be the app's own too. */
const telling = (s: string) => s.length >= 4 && /[\d._-]|\s/.test(s);

/** "Track {data-track}" with the element's own attribute filled in. */
const fill = (label: string, e: Element) => label.replace(/\{([\w-]+)\}/g, (_, a: string) => e.getAttribute(a) ?? '');

interface Section {
  said: string;
  title: Element | null;
  text: string;
  /** The title is only a first line of text, not marked up as one. */
  weak: boolean;
}

export class Namer {
  private readonly own: string;
  private readonly secrets: RegExp | null;
  private readonly sections = new Map<Element, Section>();
  private readonly rowBoxes = new Map<Element, boolean>();
  private readonly rows: string;

  constructor(
    private readonly ui: AppUi,
    doc: Document,
  ) {
    this.own = ui.userContent.map((u) => u.selector).join(',');
    this.rows = ui.rows.map((r) => r.selector).join(',');
    this.secrets = this.findNames(doc);
  }

  /** Every name the user gave that is in the page, as one pattern. */
  private findNames(doc: Document): RegExp | null {
    if (this.ui.userNames.length === 0) return null;
    const names = new Set<string>();
    for (const e of Array.from(doc.querySelectorAll(this.ui.userNames.join(',')))) {
      for (const part of squash(e.textContent).split(' · ')) {
        names.add(part);
        names.add(part.replace(/\.\w{2,5}$/, '')); // a clip is named after its file
      }
    }
    const found = [...names].filter(telling).sort((a, b) => b.length - a.length);
    if (found.length === 0) return null;
    return new RegExp(found.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'gi');
  }

  private isUsers(e: Element): boolean {
    return this.own !== '' && e.matches(this.own);
  }

  /** The text without anything the user wrote. */
  clean(text: string): string {
    const out = this.ui.userTextInQuotes ? text.replace(/“[^”]*”/g, '“…”') : text;
    return this.secrets ? out.replace(this.secrets, '…') : out;
  }

  /** The app's word for the user's own thing that holds `e` ("Clip"), or null. */
  private holder(e: Element): string | null {
    const around = this.own ? e.closest(this.own) : null;
    return around ? (this.ui.userContent.find((u) => around.matches(u.selector))?.label ?? null) : null;
  }

  /** Text the app drew inside `e`, with the user's text, fields and key hints left out. */
  text(e: Element, options: { controls?: boolean; hidden?: boolean } = {}): string {
    const { controls = true, hidden = false } = options;
    let out = '';
    const visit = (node: Node) => {
      if (out.length > 200) return;
      if (node.nodeType === 3) {
        out += node.nodeValue ?? '';
        return;
      }
      if (node.nodeType !== 1) return;
      const child = node as Element;
      if (child !== e) {
        if (child.matches(SKIP) || child.matches(FIELD) || this.isUsers(child)) return;
        if (!controls && child.matches(NATIVE)) return;
        if (!hidden && !child.checkVisibility()) return;
      }
      out += ' ';
      child.childNodes.forEach(visit);
      out += ' ';
    };
    visit(e);
    return this.clean(squash(out));
  }

  /** A label or tooltip the app set. */
  attribute(e: Element, name: string): string {
    return this.clean(squash(e.getAttribute(name)));
  }

  private labelText(e: Element): string {
    const labels = (e as HTMLInputElement).labels;
    return labels?.length ? squash(Array.from(labels, (l) => this.text(l, { hidden: true })).join(' ')) : '';
  }

  private labelledBy(e: Element): string {
    const ids = e.getAttribute('aria-labelledby')?.split(/\s+/).filter(Boolean) ?? [];
    const root = e.getRootNode() as Document | ShadowRoot;
    const parts = ids.map((id) => root.getElementById?.(id)).map((l) => (l ? this.text(l, { hidden: true }) : ''));
    return squash(parts.join(' '));
  }

  /** The text beside an element: the nearest before it, a few levels out at most. */
  near(e: Element): string {
    const holder = this.holder(e);
    if (holder) return holder; // what is beside it there is the user's text
    let at: Element | null = e;
    // Text after it is often a unit ("dB"), so it only counts when there is none before.
    const after = this.bareText(e, 'nextSibling');
    for (let level = 0; at && level < NEAR_LEVELS; level++) {
      let s = at.previousElementSibling;
      for (let n = 0; s && n < NEAR_SIBLINGS; n++, s = s.previousElementSibling) {
        const t = unseen(s, at) ? '' : this.beside(s);
        if (t) return t;
      }
      const bare = this.bareText(at, 'previousSibling');
      if (bare) return bare;
      const up = parentOf(at);
      if (!up || up.localName === 'body' || this.isUsers(up) || !this.isRow(up)) break;
      at = up;
    }
    return after;
  }

  /** Text that stands beside `e` without an element of its own. */
  private bareText(e: Element, side: 'previousSibling' | 'nextSibling'): string {
    const parts: string[] = [];
    for (let n = e[side]; n; n = n[side]) if (n.nodeType === 3) parts.push(n.nodeValue ?? '');
    const text = squash((side === 'nextSibling' ? parts : parts.reverse()).join(' '));
    return hasWord(text) ? short(this.clean(text)) : '';
  }

  private isRow(box: Element): boolean {
    let row = this.rowBoxes.get(box);
    if (row === undefined) this.rowBoxes.set(box, (row = box.querySelectorAll(NATIVE).length <= ROW_CONTROLS));
    return row;
  }

  private beside(s: Element): string {
    if (s.localName === 'label' && (s as HTMLLabelElement).control) return ''; // names another control
    if (s.matches(SKIP) || s.matches(NATIVE) || this.isUsers(s)) return '';
    const t = this.text(s, { controls: false });
    return hasWord(t) ? short(t) : '';
  }

  name(e: Element, kind: UiElement['kind'], nearby: string): Pick<UiElement, 'name' | 'nameFrom' | 'userContent'> {
    const users = this.ui.userContent.find((u) => e.matches(u.selector));
    if (users) return { name: users.label, nameFrom: 'app', userContent: true };
    const known = this.ui.labels.find((l) => e.matches(l.selector));
    if (known) return { name: fill(known.label, e), nameFrom: 'app' };
    const ownText = kind === 'control' || kind === 'heading' ? !e.matches(FIELD) : false;
    const tries: [UiElement['nameFrom'], string][] = [
      ['labelledby', this.labelledBy(e)],
      ['aria', this.attribute(e, 'aria-label')],
      ['label', this.labelText(e)],
      ['alt', this.attribute(e, 'alt') || this.buttonValue(e)],
      ['text', ownText ? this.text(e, { hidden: !e.checkVisibility() }) : ''],
      ['placeholder', this.attribute(e, 'placeholder') || this.promptOption(e)],
      // Beside a field stands its label; its tooltip is often only advice. In a repeated
      // row ("A1") the text is the row's label, and the tooltip says which field it is.
      ['near', e.matches(FIELD) && !(this.rows && e.closest(this.rows)) ? nearby : ''],
      ['title', this.attribute(e, 'title')],
      ['near', nearby],
    ];
    const found = tries.find(([, t]) => t !== '');
    return found ? { name: short(found[1]), nameFrom: found[0] } : { name: '', nameFrom: 'none' };
  }

  /** "In…" or "Choose a preset…": a list's first entry that says what the list is for. */
  private promptOption(e: Element): string {
    const first = e.localName === 'select' ? (e as HTMLSelectElement).options[0] : undefined;
    const text = squash(first?.textContent);
    return /(…|\.\.\.)$/.test(text) ? this.clean(text) : '';
  }

  /** `<input type="submit" value="Save">`: here the value is the label, not something typed. */
  private buttonValue(e: Element): string {
    if (e.localName !== 'input') return '';
    const type = (e as HTMLInputElement).type;
    return ['button', 'submit', 'reset'].includes(type) ? squash(e.getAttribute('value')) : '';
  }

  /** The label of a panel, dialog or section, if it has one. */
  private sectionLabel(p: Element, inner: Element, nearby: string): string {
    let s = this.sections.get(p);
    if (!s) this.sections.set(p, (s = this.section(p)));
    if (s.said) return s.said;
    if (!s.title || s.title.contains(inner)) return '';
    return s.weak && s.text === nearby ? '' : s.text; // a row's own label is not a section
  }

  private section(p: Element): Section {
    const said = this.labelledBy(p) || this.attribute(p, 'aria-label');
    const none: Section = { said, title: null, text: '', weak: false };
    if (said) return none;
    const head = p.querySelector(HEADS);
    if (head) return { said, title: head, text: this.text(head), weak: false };
    // A first child that is only a few words of text is a title too.
    const first = p.firstElementChild;
    if (!first || p.children.length < 3 || this.isUsers(first) || unseen(first, p)) return none;
    if (first.matches(NATIVE) || first.querySelector(NATIVE)) return none;
    const text = this.text(first);
    return hasWord(text) && !onlyNumbers(text) && text.length <= 40 ? { said, title: first, text, weak: true } : none;
  }

  parentPath(e: Element, nearby: string): string[] {
    const path: string[] = [];
    for (let p = parentOf(e); p && p.localName !== 'body'; p = parentOf(p)) {
      if (this.isUsers(p)) continue; // its label would be the user's text
      const row = this.ui.rows.find((r) => p.matches(r.selector));
      let label = row ? fill(row.label, p) : this.sectionLabel(p, e, nearby);
      if (!label && /(panel|overlay|dialog|bar|menu|inspector|bin)$/i.test(p.id)) {
        label = p.id.replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[-_]/g, ' ').toLowerCase();
      }
      label = short(label);
      if (label && path[0] !== label) path.unshift(label);
    }
    return path.slice(-4);
  }
}

/** A cursor that says "this can be used", set on the element and not only inherited. */
export function hasOwnCursor(e: Element): boolean {
  const cursor = styleOf(e).cursor;
  if (!/^(pointer|grab|move|crosshair|(col|row|[nsew]{1,4})-resize)$/.test(cursor)) return false;
  const parent = e.parentElement;
  return !parent || styleOf(parent).cursor !== cursor;
}
