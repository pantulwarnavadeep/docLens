// The app's version, as the page's own server gives it.

import type { AppPage } from './apps';

export const UNKNOWN = 'unknown';

let asked: Promise<string> | null = null;

async function ask(app: AppPage): Promise<string> {
  try {
    const response = await fetch(new URL(app.versionUrl, location.origin));
    const { version } = (await response.json()) as { version?: unknown };
    if (response.ok && typeof version === 'string' && /^\w[\w.+-]{0,39}$/.test(version)) return version;
  } catch {
    // the server does not say
  }
  return UNKNOWN;
}

/** Asked once for each page load, and again as long as there is no answer. */
export async function versionOf(app: AppPage): Promise<string> {
  asked ??= ask(app);
  const version = await asked;
  if (version === UNKNOWN) asked = null;
  return version;
}
