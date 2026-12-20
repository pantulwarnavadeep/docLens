// Tags: elements the user marked by hand, kept per app and version. They stay in the
// extension's storage on this machine, and leave it only when the user exports them.

import type { Saved } from './uimap/resolve';
import type { Locator } from './uimap/types';

export interface Tag {
  id: string;
  /** What the user calls it. */
  label: string;
  /** The docs concept or task it belongs to. */
  task: string;
  notes: string;
  at: string;
  saved: Saved;
}

/** What an export holds. */
export interface TagFile {
  doclens: 'tags';
  format: 1;
  app: string;
  version: string;
  tags: Tag[];
}

type Store = Record<string, Record<string, Tag[]>>;

const KEY = 'tags';
export const MAX_TAGS = 500;
export const LIMITS = { label: 80, task: 200, notes: 1000 };

async function read(): Promise<Store> {
  const stored = (await browser.storage.local.get(KEY))[KEY];
  return typeof stored === 'object' && stored !== null ? (stored as Store) : {};
}

/** Every version of an app that has tags. */
export async function loadTags(app: string): Promise<Record<string, Tag[]>> {
  return (await read())[app] ?? {};
}

let writing: Promise<unknown> = Promise.resolve();

/** Change the tags of one version, one change at a time. */
export function changeTags(app: string, version: string, change: (tags: Tag[]) => Tag[]): Promise<void> {
  const next = writing.then(async () => {
    const store = await read();
    const tags = change(store[app]?.[version] ?? []);
    if (tags.length > MAX_TAGS) throw new Error(`There can be at most ${MAX_TAGS} tags.`);
    await browser.storage.local.set({ [KEY]: { ...store, [app]: { ...store[app], [version]: tags } } });
  });
  writing = next.catch(() => undefined);
  return next;
}

/** Add these, each in place of the one with its id. */
export function merge(tags: Tag[], more: Tag[]): Tag[] {
  const byId = new Map(tags.map((t) => [t.id, t]));
  for (const t of more) byId.set(t.id, t);
  return [...byId.values()];
}

// Reading a file that someone may have edited, or made. Only known fields are kept.

type Bag = Record<string, unknown>;
const KINDS = ['control', 'heading', 'dialog', 'canvas', 'frame', 'area'] as const;
const WAYS = ['role', 'testid', 'aria', 'text', 'css', 'xpath', 'near'] as const;

function bag(v: unknown, what: string): Bag {
  if (typeof v !== 'object' || v === null || Array.isArray(v)) throw new Error(`${what} is not an object`);
  return v as Bag;
}

function text(v: unknown, what: string, max = 2000): string {
  if (typeof v !== 'string' || v.length > max) throw new Error(`${what} is not a text of at most ${max} characters`);
  return v;
}

const maybe = (v: unknown, what: string) => (v === undefined ? undefined : text(v, what));

function list<T>(v: unknown, what: string, max: number, each: (item: unknown, what: string) => T): T[] {
  if (!Array.isArray(v) || v.length > max) throw new Error(`${what} is not a list of at most ${max}`);
  return v.map((item, i) => each(item, `${what} ${i + 1}`));
}

function oneOf<T extends string>(v: unknown, what: string, allowed: readonly T[]): T {
  if (!allowed.includes(v as T)) throw new Error(`${what} is not one of ${allowed.join(', ')}`);
  return v as T;
}

function number(v: unknown, what: string): number {
  if (typeof v !== 'number' || !Number.isFinite(v)) throw new Error(`${what} is not a number`);
  return v;
}

function locator(v: unknown, what: string): Locator {
  const l = bag(v, what);
  const role = maybe(l.role, `${what}: role`);
  return {
    by: oneOf(l.by, `${what}: by`, WAYS),
    value: text(l.value, `${what}: value`),
    ...(role === undefined ? {} : { role }),
    matches: number(l.matches, `${what}: matches`),
  };
}

function savedFrom(v: unknown, what: string): Saved {
  const s = bag(v, what);
  const texts = (key: string) => list(s[key], `${what}: ${key}`, 20, (t, w) => text(t, w));
  const twin = s.twin === undefined ? undefined : bag(s.twin, `${what}: twin`);
  return {
    kind: oneOf(s.kind, `${what}: kind`, KINDS),
    role: text(s.role, `${what}: role`),
    name: text(s.name, `${what}: name`),
    title: maybe(s.title, `${what}: title`),
    testId: maybe(s.testId, `${what}: testId`),
    tag: text(s.tag, `${what}: tag`),
    parentPath: texts('parentPath'),
    nearbyText: text(s.nearbyText, `${what}: nearbyText`),
    scope: texts('scope'),
    twin: twin && { n: number(twin.n, `${what}: twin`), of: number(twin.of, `${what}: twin`) },
    userContent: s.userContent === true || undefined,
    locators: list(s.locators, `${what}: locators`, 10, locator),
    rivals: list(s.rivals, `${what}: rivals`, 20, (r, w) => list(r, w, 20, number)),
  };
}

export function tagFrom(v: unknown, what = 'The tag'): Tag {
  const t = bag(v, what);
  const label = text(t.label, `${what}: label`, LIMITS.label).trim();
  if (!label) throw new Error(`${what} has no label`);
  return {
    id: text(t.id, `${what}: id`, 64),
    label,
    task: text(t.task, `${what}: task`, LIMITS.task).trim(),
    notes: text(t.notes, `${what}: notes`, LIMITS.notes).trim(),
    at: text(t.at, `${what}: at`, 40),
    saved: savedFrom(t.saved, `${what}: saved`),
  };
}

/** The tags in an exported file, or an error that says what is wrong with it. */
export function tagsFromFile(json: string, app: string): TagFile {
  let data: unknown;
  try {
    data = JSON.parse(json);
  } catch {
    throw new Error('This file is not JSON.');
  }
  const file = bag(data, 'The file');
  if (file.doclens !== 'tags' || file.format !== 1) throw new Error('This is not a DocLens tags file.');
  if (file.app !== app) throw new Error(`These tags are for another app (${text(file.app, 'app', 40)}).`);
  const tags = list(file.tags, 'tag', MAX_TAGS, (t, what) => tagFrom(t, what));
  return { doclens: 'tags', format: 1, app, version: text(file.version, 'version', 40), tags };
}
