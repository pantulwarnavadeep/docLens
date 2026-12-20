// The local DocLens API (`doclens serve`). Sends the app name and the question
// text, nothing from the page.

import type { GuideReply } from './messages';

export interface Settings {
  apiUrl: string;
  token: string;
}

export const DEFAULT_SETTINGS: Settings = { apiUrl: 'http://127.0.0.1:8765', token: '' };

const TIMEOUT_MS = 180_000; // the model router may wait out per-minute limits

export class ApiError extends Error {}

export async function loadSettings(): Promise<Settings> {
  const stored = await browser.storage.local.get(['apiUrl', 'token']);
  return {
    apiUrl: typeof stored.apiUrl === 'string' && stored.apiUrl ? stored.apiUrl : DEFAULT_SETTINGS.apiUrl,
    token: typeof stored.token === 'string' ? stored.token : '',
  };
}

export async function saveSettings(settings: Settings): Promise<void> {
  await browser.storage.local.set({ apiUrl: settings.apiUrl.trim(), token: settings.token.trim() });
}

export function checkApiUrl(url: string): string | null {
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== 'http:' || !['127.0.0.1', 'localhost'].includes(parsed.hostname)) {
      return 'The API must be on this computer (http://127.0.0.1:<port>).';
    }
    return null;
  } catch {
    return 'Not a valid URL.';
  }
}

async function call<T>(settings: Settings, path: string, body?: unknown): Promise<T> {
  const bad = checkApiUrl(settings.apiUrl);
  if (bad) throw new ApiError(bad);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  let response: Response;
  try {
    response = await fetch(new URL(path, settings.apiUrl), {
      method: body === undefined ? 'GET' : 'POST',
      headers: {
        Authorization: `Bearer ${settings.token}`,
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
  } catch {
    throw new ApiError(
      controller.signal.aborted
        ? 'The API took too long to answer.'
        : 'Cannot reach the DocLens API. Is `doclens serve` running?',
    );
  } finally {
    clearTimeout(timer);
  }
  if (response.status === 401) throw new ApiError('The API token is wrong. Copy it from `doclens serve --show-token`.');
  const data = (await response.json().catch(() => ({}))) as { error?: string };
  // 503: no AI model could answer. The message is written for the user.
  if (response.status === 503 && data.error) throw new ApiError(data.error);
  if (!response.ok) throw new ApiError(`API error ${response.status}: ${data.error ?? 'unknown'}`);
  return data as T;
}

export function health(settings: Settings) {
  return call<{ ok: boolean; apps: string[]; models: string[] }>(settings, '/v1/health');
}

export function guide(settings: Settings, app: string, question: string) {
  return call<GuideReply>(settings, '/v1/guide', { app, question });
}
