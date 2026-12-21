// The local DocLens API (`doclens serve`). Sends the app name, the question text and which
// of the app's controls are on the page. The server passes that list on to a cloud model
// only with `share`, which is off until the user turns it on.

import type { GuideReply, PageState } from './messages';

export interface Settings {
  apiUrl: string;
  token: string;
  /** Cloud models may see which controls are on the page, and the user's tags. */
  share: boolean;
}

export const DEFAULT_SETTINGS: Settings = { apiUrl: 'http://127.0.0.1:8765', token: '', share: false };

const TIMEOUT_MS = 180_000; // the model router may wait out per-minute limits

export class ApiError extends Error {}

export async function loadSettings(): Promise<Settings> {
  const stored = await browser.storage.local.get(['apiUrl', 'token', 'share']);
  return {
    apiUrl: typeof stored.apiUrl === 'string' && stored.apiUrl ? stored.apiUrl : DEFAULT_SETTINGS.apiUrl,
    token: typeof stored.token === 'string' ? stored.token : '',
    share: stored.share === true,
  };
}

export async function saveSettings(settings: Settings): Promise<void> {
  const { apiUrl, token, share } = settings;
  await browser.storage.local.set({ apiUrl: apiUrl.trim(), token: token.trim(), share });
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

export function guide(settings: Settings, app: string, question: string, page: Omit<PageState, 'share'> | null) {
  const body = { app, question, ...(page && { page: { ...page, share: settings.share } }) };
  return call<GuideReply>(settings, '/v1/guide', body);
}
