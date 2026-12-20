// Find a saved element again after a reload or an app update. All its evidence is
// weighed together, because any single locator may now fit a different element.
// A wrong element is worse than none: when two fit about as well, neither is taken.

import { squash } from './names';
import type { Locator, UiElement, UiMap } from './types';

/** What is kept of an element to find it again. It holds no more than the map does. */
export interface Saved {
  kind: UiElement['kind'];
  role: string;
  name: string;
  title?: string;
  testId?: string;
  tag: string;
  parentPath: string[];
  nearbyText: string;
  scope: string[];
  twin?: UiElement['twin'];
  userContent?: boolean;
  locators: Locator[];
  /** How the elements most like it fitted when this was saved, as shares of PROOF. */
  rivals: number[][];
}

export interface Change {
  by: Locator['by'];
  before: string;
  /** Empty: the element no longer has one of this sort. */
  after: string;
}

export interface Found {
  /** `unsure`: several fit. `lost`: nothing fits well enough. */
  status: 'found' | 'unsure' | 'lost';
  score: number;
  element?: UiElement;
  /** Locators that stopped fitting the element, with what replaces them. */
  changes?: Change[];
  /** What to save from now on, when something changed. */
  healed?: Saved;
}

const WEIGHT = {
  testId: 4,
  /** Its own id or data attribute. */
  own: 4,
  name: 3,
  /** The nearest element around it with an id of its own. */
  anchor: 2,
  panels: 2.5,
  role: 1,
  title: 1,
  near: 1,
  twin: 1.5,
  /** Counting children from the anchor. */
  path: 0.5,
  tag: 0.5,
};
type Evidence = keyof typeof WEIGHT;
/** What can tell an element from its look-alikes. Not its place: when an element goes,
 * the next one moves up into it. */
const PROOF: Evidence[] = ['testId', 'own', 'name', 'anchor', 'panels', 'title', 'near', 'twin', 'role', 'tag'];
const ENOUGH = 0.5;
/** A match must beat the next best by this much. */
const OVER_NEXT = 0.03;
const MAX_RIVALS = 12;

interface Said {
  text: string;
  words: string[];
}

/** The parts of an element that are compared, worked out once. */
interface Marks {
  kind: string;
  role: string;
  tag: string;
  testId: string;
  name: Said;
  title: Said;
  near: Said;
  panels: Said[];
  own: string;
  anchor: string;
  path: string;
  twins: number;
  twin: number;
}

function saidIn(s: string | undefined): Said {
  const text = squash(s);
  const words = text.normalize('NFKC').toLowerCase().split(/[^\p{L}\p{N}…]+/u).filter(Boolean);
  // Names made only of signs ("＋", "◆") are compared as they are.
  return { text, words: words.length > 0 || !text ? words : [text] };
}

function marksOf(e: UiElement | Saved): Marks {
  const css = e.locators.find((l) => l.by === 'css')?.value ?? '';
  const [first = '', ...rest] = css.split(' > ');
  const marked = /^#|\[/.test(first);
  const around = `${e.scope.join(' ')}|`;
  return {
    kind: e.kind,
    role: e.role,
    tag: e.tag,
    testId: e.testId ?? '',
    name: saidIn(e.name),
    title: saidIn(e.title),
    near: saidIn(e.nearbyText),
    panels: e.parentPath.map(saidIn),
    // A test id counts once, as `testId`.
    own: marked && rest.length === 0 && !/^\w+\[data-test/.test(first) ? around + first : '',
    anchor: marked && rest.length > 0 ? around + first : '',
    path: marked && rest.length === 0 ? '' : around + css,
    twins: e.twin?.of ?? 1,
    twin: e.twin?.n ?? 1,
  };
}

/** Share of two lists that is the same, 0 to 1. */
function overlap(a: string[], b: string[]): number {
  if (a.length === 0 || b.length === 0) return a.length === b.length ? 1 : 0;
  const left = [...b];
  let same = 0;
  for (const x of a) {
    const i = left.indexOf(x);
    if (i >= 0) {
      same++;
      left.splice(i, 1);
    }
  }
  return (2 * same) / (a.length + b.length);
}

/** Mostly the words, and a little for the exact text: "⬇ Export" is not "Export". */
const alike = (a: Said, b: Said) => 0.8 * overlap(a.words, b.words) + 0.2 * Number(a.text === b.text);

/** Half for the innermost panel ("Track A1"), half for all the words of the path. */
function alikePanels(a: Said[], b: Said[]): number {
  const last = a.at(-1)?.text === b.at(-1)?.text;
  return (overlap(a.flatMap((p) => p.words), b.flatMap((p) => p.words)) + Number(last)) / 2;
}

interface Fit {
  /** How much of what is known about the saved element is true of this one, 0 to 1. */
  score: number;
  proof: number[];
}

const NONE: Fit = { score: 0, proof: [] };

function fit(saved: Marks, now: Marks): Fit {
  if (saved.kind !== now.kind) return NONE;
  const own = saved.own !== '' && saved.own === now.own;
  const testId = saved.testId !== '' && saved.testId === now.testId;
  const name = alike(saved.name, now.name);
  const sameRole = saved.role === now.role;
  if (!own && !testId) {
    // Standing where it stood, under another name, is not enough.
    if (!saved.name.text || name < 0.4) return NONE;
    // Another role is another control, unless it was or is only something clickable.
    if (!sameRole && saved.role !== 'clickable' && now.role !== 'clickable') return NONE;
  }
  // Counting places says nothing with a look-alike more or fewer, or among others:
  // the first clip of another track is also a first clip.
  const countable = saved.twins === now.twins;
  const sameGroup =
    countable &&
    saved.name.text === now.name.text &&
    saved.near.text === now.near.text &&
    saved.panels.at(-1)?.text === now.panels.at(-1)?.text;
  // An element that got an id of its own is no longer described by what is around it.
  const placed = saved.own !== '' || now.own === '';
  // Only what was known when it was saved is weighed.
  const shares: Partial<Record<Evidence, number>> = { role: Number(sameRole), tag: Number(saved.tag === now.tag) };
  if (saved.testId) shares.testId = Number(testId);
  if (saved.own) shares.own = Number(own);
  if (saved.name.text) shares.name = name;
  if (saved.anchor && placed) shares.anchor = Number(saved.anchor === now.anchor);
  if (saved.panels.length > 0) shares.panels = alikePanels(saved.panels, now.panels);
  if (saved.title.text) shares.title = alike(saved.title, now.title);
  if (saved.near.text) shares.near = alike(saved.near, now.near);
  if (saved.twins > 1) shares.twin = Number(sameGroup && saved.twin === now.twin);
  if (saved.path && placed) shares.path = Number(countable && saved.path === now.path);
  let got = 0;
  let all = 0;
  for (const [what, share] of Object.entries(shares) as [Evidence, number][]) {
    all += WEIGHT[what];
    got += WEIGHT[what] * share;
  }
  return { score: round(got / all), proof: PROOF.map((p) => round(shares[p] ?? 0)) };
}

/** It agrees with the saved element on something each old look-alike did not. Otherwise it
 * may well be one of those, and the element itself gone. */
const isProven = (proof: number[], rivals: number[][]) =>
  rivals.every((rival) => proof.some((share, i) => share > rival[i]! + 0.01));

const round = (n: number) => Math.round(n * 1000) / 1000;

/** Works on one map; the marks of its elements are shared by every search. */
export class Finder {
  private readonly marks: Marks[];

  constructor(private readonly map: UiMap) {
    this.marks = map.elements.map(marksOf);
  }

  save(e: UiElement): Saved {
    const { kind, role, name, title, testId, tag, parentPath, nearbyText, scope, twin, userContent, locators } = e;
    const saved = { kind, role, name, title, testId, tag, parentPath, nearbyText, scope, twin, userContent, locators };
    const own = marksOf(e);
    const rivals = new Map<string, Fit>();
    this.map.elements.forEach((other, i) => {
      if (other.id === e.id) return;
      const f = fit(own, this.marks[i]!);
      if (f.score > 0) rivals.set(f.proof.join(), f);
    });
    const nearest = [...rivals.values()].sort((a, b) => b.score - a.score).slice(0, MAX_RIVALS);
    return { ...saved, rivals: nearest.map((f) => f.proof) };
  }

  find(saved: Saved): Found {
    const want = marksOf(saved);
    let best = -1;
    let score = 0;
    let next = 0;
    this.marks.forEach((m, i) => {
      const f = fit(want, m);
      if (f.score <= next || !isProven(f.proof, saved.rivals)) return;
      if (f.score > score) [next, score, best] = [score, f.score, i];
      else next = f.score;
    });
    const element = this.map.elements[best];
    if (!element || score < ENOUGH) return { status: 'lost', score };
    if (score - next < OVER_NEXT) return { status: 'unsure', score };
    const changes = changed(saved, element);
    if (changes.length === 0) return { status: 'found', score, element };
    return { status: 'found', score, element, changes, healed: this.save(element) };
  }
}

function changed(saved: Saved, now: UiElement): Change[] {
  const value = (list: Locator[], by: Locator['by']) => {
    const l = list.find((x) => x.by === by);
    return l ? (l.role ? `${l.role} "${l.value}"` : l.value) : '';
  };
  const kinds = new Set(saved.locators.map((l) => l.by));
  const changes = [...kinds].map((by) => ({ by, before: value(saved.locators, by), after: value(now.locators, by) }));
  if (saved.scope.join(' ') !== now.scope.join(' ')) {
    const css = changes.find((c) => c.by === 'css');
    if (css) css.before = [...saved.scope, css.before].join(' >>> ');
    if (css) css.after = [...now.scope, css.after].join(' >>> ');
  }
  return changes.filter((c) => c.before !== c.after);
}
