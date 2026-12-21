import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { ApiError, checkApiUrl, guide, health, loadSettings, saveSettings, type Settings } from '@/lib/api';
import { APPS } from '@/lib/apps';
import type { GuideReply, PageState, PingReply, PointResult, StartReply, Step, ToPage } from '@/lib/messages';

async function activeTab(): Promise<number | null> {
  const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
  return tab?.id ?? null;
}

async function toPage<T>(message: ToPage): Promise<T | null> {
  const tab = await activeTab();
  if (tab === null) return null;
  try {
    return (await browser.tabs.sendMessage(tab, message)) as T;
  } catch {
    return null; // no content script: not a localhost page, or opened before install
  }
}

/** **bold** and [n] markers as React nodes; never raw HTML. */
function rich(text: string): ReactNode[] {
  return text.split(/(\*\*.+?\*\*|\[\d+\])/g).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (/^\[\d+\]$/.test(part)) return <sup key={i}>{part}</sup>;
    return part;
  });
}

function describe(result: PointResult | undefined, step: Step): string {
  if (!result) return '';
  switch (result.status) {
    case 'pointed':
      if (result.disabled) return 'Pointing at it. It is greyed out: something else has to be done first.';
      if (result.method === 'tag') return 'Pointing at the element you tagged.';
      return result.labelMatch ? 'Pointing at it.' : 'Pointing at it (its label differs from the docs).';
    case 'opener':
      return `Pointing at what to ${result.action} first: ${result.label}. Then the cursor moves here.`;
    case 'keys':
      return `Press ${result.keys}.`;
    case 'text_only':
      return 'No control to point at for this step.';
    case 'not_found':
      return step.menu_path ? `${result.reason}. Reach it via: ${step.menu_path.join(' > ')}` : `${result.reason}.`;
  }
}

/** "Not on screen: first Export, then Audio." */
function wayTo({ match }: Step): string {
  if (!match || match.on_screen || match.route.length === 0) return '';
  const way = match.route.map((h) => `${h.action} ${h.label}`).join(', then ');
  if (match.needs) return `There is no ${match.needs.toLowerCase()} here yet. Add one, then: ${way}.`;
  return `Not on screen when you asked. First: ${way}.`;
}

function SettingsForm({ settings, onSaved }: { settings: Settings; onSaved: (s: Settings) => void }) {
  const [apiUrl, setApiUrl] = useState(settings.apiUrl);
  const [token, setToken] = useState(settings.token);
  const [share, setShare] = useState(settings.share);
  const [note, setNote] = useState('');

  async function submit(event: FormEvent) {
    event.preventDefault();
    const bad = checkApiUrl(apiUrl);
    if (bad) return setNote(bad);
    const next = { apiUrl, token, share };
    try {
      const info = await health(next);
      await saveSettings(next);
      setNote(`Connected. Models: ${info.models.join(', ')}`);
      onSaved(next);
    } catch (error) {
      setNote(error instanceof ApiError ? error.message : 'Could not connect.');
    }
  }

  return (
    <form className="settings" onSubmit={submit}>
      <label>
        API address
        <input value={apiUrl} onChange={(e) => setApiUrl(e.target.value)} />
      </label>
      <label>
        API token
        <input
          type="password"
          autoComplete="off"
          value={token}
          placeholder="doclens serve --show-token"
          onChange={(e) => setToken(e.target.value)}
        />
      </label>
      <label className="check">
        <input type="checkbox" checked={share} onChange={(e) => setShare(e.target.checked)} />
        Let cloud AI models see which controls are on the page, and my tags
      </label>
      <p className="hint">
        Off: they get your question, the app's docs and its list of controls, but nothing about your page. On or
        off, names of your files, clips and projects are left out, unless you write them yourself.
      </p>
      <button type="submit">Save and test</button>
      {note && <p className="note">{note}</p>}
    </form>
  );
}

export default function App() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [reply, setReply] = useState<GuideReply | null>(null);
  const [current, setCurrent] = useState<number | null>(null);
  const [results, setResults] = useState<Record<number, PointResult>>({});

  useEffect(() => {
    loadSettings().then((s) => {
      setSettings(s);
      setShowSettings(!s.token);
    });
  }, []);

  async function ask(event: FormEvent) {
    event.preventDefault();
    if (!settings || !question.trim()) return;
    setError('');
    setReply(null);
    setCurrent(null);
    setResults({});
    await toPage({ kind: 'doclens:clear' });
    const page = await toPage<PingReply>({ kind: 'doclens:ping' });
    if (!page?.app) {
      const names = APPS.map((a) => a.title).join(', ');
      setError(`Open ${names} in this tab first (reload the tab if it was open before the extension).`);
      return;
    }
    setBusy(true);
    try {
      const ui = await toPage<{ page: Omit<PageState, 'share'> } | { error: string }>({ kind: 'doclens:ui' });
      const state = ui && 'page' in ui ? ui.page : null;
      const result = await guide(settings, page.app, question.trim(), state);
      setReply(result);
      if (result.steps.length > 0) await start(result.steps);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong.');
    } finally {
      setBusy(false);
    }
  }

  /** Start at the first step with something to point at; earlier ones are shown with it. */
  async function start(steps: Step[]) {
    const reply = await toPage<StartReply>({ kind: 'doclens:start', steps });
    const index = reply?.index ?? 0;
    const result: PointResult = reply?.result ?? { status: 'not_found', reason: 'the page did not answer' };
    setCurrent(index);
    setResults({ [index]: result });
  }

  async function show(index: number, steps = reply?.steps ?? []) {
    const step = steps[index];
    if (!step) return;
    setCurrent(index);
    const result = await toPage<PointResult>({ kind: 'doclens:point', step });
    const value: PointResult = result ?? { status: 'not_found', reason: 'the page did not answer' };
    setResults((prev) => ({ ...prev, [index]: value }));
  }

  async function stop() {
    await toPage({ kind: 'doclens:clear' });
    setCurrent(null);
  }

  if (!settings) return null;
  if (showSettings) {
    return (
      <main>
        <h1>DocLens Guide</h1>
        <SettingsForm
          settings={settings}
          onSaved={(s) => {
            setSettings(s);
            setShowSettings(false);
          }}
        />
      </main>
    );
  }

  const steps = reply?.steps ?? [];
  return (
    <main>
      <header>
        <h1>DocLens Guide</h1>
        <button className="link" onClick={() => setShowSettings(true)}>
          Settings
        </button>
      </header>
      <form className="ask" onSubmit={ask}>
        <textarea
          value={question}
          placeholder="How do I…?"
          rows={3}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              e.currentTarget.form?.requestSubmit();
            }
          }}
        />
        <button type="submit" disabled={busy}>
          {busy ? 'Thinking…' : 'Ask'}
        </button>
      </form>
      {error && <p className="error">{error}</p>}
      {reply && (
        <section>
          {reply.status === 'not_in_docs' && <p className="muted">Not in the docs. {reply.text}</p>}
          {reply.status === 'failed' && <p className="error">No answer: {reply.reason}</p>}
          {reply.status === 'answered' && (
            <>
              {!reply.grounded && (
                <p className="warn">
                  Some names were not found in the cited docs: {[...reply.unsupported, ...reply.miscited].join(', ')}
                </p>
              )}
              <div className="answer">
                {reply.text.split('\n').map((line, i) => (
                  <p key={i}>{rich(line)}</p>
                ))}
              </div>
            </>
          )}
          {steps.length > 0 && (
            <ol className="steps">
              {steps.map((step, i) => (
                <li key={i} className={i === current ? 'current' : ''}>
                  <button className="step" onClick={() => show(i)}>
                    {rich(step.instruction)}
                  </button>
                  {step.origin === 'page' && (
                    <span className="hint">Found on the page, not in the docs: check it is the right one.</span>
                  )}
                  {wayTo(step) && <span className="status">{wayTo(step)}</span>}
                  {step.destructive && (
                    <span className="danger">Changes or removes work. Guide mode only points; it never clicks.</span>
                  )}
                  {results[i] && <span className="status">{describe(results[i], step)}</span>}
                </li>
              ))}
            </ol>
          )}
          {steps.length > 0 && (
            <div className="nav">
              <button disabled={current === null || current === 0} onClick={() => show((current ?? 1) - 1)}>
                Back
              </button>
              <button
                disabled={current === null || current >= steps.length - 1}
                onClick={() => show((current ?? -1) + 1)}
              >
                Next
              </button>
              <button onClick={stop}>Hide cursor</button>
            </div>
          )}
          {reply.citations.length > 0 && (
            <ul className="sources">
              {reply.sources
                .filter((s) => s.cited)
                .map((s) => (
                  <li key={s.n}>
                    <sup>[{s.n}]</sup>{' '}
                    <a href={s.url} target="_blank" rel="noreferrer">
                      {s.title}
                    </a>
                  </li>
                ))}
            </ul>
          )}
          <p className="meta">
            {reply.model ?? 'no model'} · tries {reply.tries}
          </p>
        </section>
      )}
    </main>
  );
}
