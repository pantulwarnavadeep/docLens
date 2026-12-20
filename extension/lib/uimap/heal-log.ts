// What self-healing changed, with before and after, so that a wrong repair can be seen
// and undone. Kept in the extension's own storage on this machine.

import type { Change } from './resolve';

export interface Heal {
  at: string;
  app: string;
  element: string;
  score: number;
  changes: Change[];
}

const KEY = 'healLog';
const KEEP = 200;

let writing: Promise<void> = Promise.resolve();

/** Add entries, one write at a time, dropping the oldest. */
export function logHeals(heals: Heal[]): Promise<void> {
  if (heals.length === 0) return writing;
  writing = writing
    .then(async () => {
      const stored = (await browser.storage.local.get(KEY))[KEY];
      const before = Array.isArray(stored) ? (stored as Heal[]) : [];
      await browser.storage.local.set({ [KEY]: [...before, ...heals].slice(-KEEP) });
    })
    .catch((error: unknown) => console.warn('DocLens: could not write the healing log', error));
  return writing;
}
