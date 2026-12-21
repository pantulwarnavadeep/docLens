import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { ApiError, checkApiUrl, health, loadSettings, saveSettings, type Settings } from '@/lib/api';
import { APPS, type AppPage } from '@/lib/apps';
import { ICONS, LOGO } from '@/lib/icons';
import type { PingReply, PointResult, Step } from '@/lib/messages';
import { askOnTab, EMPTY, readSession, showStep, stopGuide, toPage, watchSession, type Session } from '@/lib/session';

async function activeTab(): Promise<number | null> {
  const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
  return tab?.id ?? null;
}

/** The active tab of this window, kept up to date. */
function useActiveTab(): number | null {
  const [tab, setTab] = useState<number | null>(null);
  useEffect(() => {
    void activeTab().then(setTab);
    const moved = () => void activeTab().then(setTab);
    browser.tabs.onActivated.addListener(moved);
    return () => browser.tabs.onActivated.removeListener(moved);
  }, []);
  return tab;
}

/** The conversation of a tab, shared with the ask bar and the step card. */
function useSession(tab: number | null): Session {
  const [session, setSession] = useState<Session>(EMPTY);
  useEffect(() => {
    if (tab === null) return;
    void readSession(tab).then(setSession);
    return watchSession(tab, setSession);
  }, [tab]);
  return session;
}

/** The app open in the tab, if DocLens knows it. */
function useApp(tab: number | null): AppPage | null {
  const [app, setApp] = useState<AppPage | null>(null);
  useEffect(() => {
    setApp(null);
    if (tab === null) return;
    void toPage<PingReply>(tab, { kind: 'doclens:ping' }).then((page) => {
      setApp(APPS.find((a) => a.app === page?.app) ?? null);
    });
  }, [tab]);
  return app;
}

/** One of our own icons. Constants only, never model text. */
function Icon({ svg }: { svg: string }) {
  return <span className="glyph" aria-hidden="true" dangerouslySetInnerHTML={{ __html: svg }} />;
}

/** **bold** (the controls an answer names, highlighted) and [n] markers as React nodes;
 * never raw HTML. */
function rich(text: string): ReactNode[] {
  return text.split(/(\*\*.+?\*\*|\[\d+\])/g).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <mark key={i}>{part.slice(2, -2)}</mark>;
    }
    if (/^\[\d+\]$/.test(part)) return <sup key={i} className="cite">{part.slice(1, -1)}</sup>;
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

function SettingsForm({
  settings,
  onSaved,
  onCancel,
}: {
  settings: Settings;
  onSaved: (s: Settings) => void;
  onCancel: (() => void) | null;
}) {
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
        <span>Let cloud AI models see which controls are on the page, and my tags</span>
      </label>
      <p className="hint">
        Off: they get your question, the app's docs and its list of controls, but nothing about your page. On or
        off, names of your files, clips and projects are left out, unless you write them yourself.
      </p>
      <div className="row">
        <button type="submit" className="primary">
          Save and test
        </button>
        {onCancel && (
          <button type="button" className="quiet" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
      {note && <p className="note">{note}</p>}
    </form>
  );
}

export default function App() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [question, setQuestion] = useState('');
  const tab = useActiveTab();
  const app = useApp(tab);
  const { asking: busy, error, reply, current, results, question: asked } = useSession(tab);

  useEffect(() => {
    loadSettings().then((s) => {
      setSettings(s);
      setShowSettings(!s.token);
    });
  }, []);

  async function ask(event: FormEvent) {
    event.preventDefault();
    if (!settings || !question.trim() || tab === null || busy) return;
    await askOnTab(tab, question.trim());
  }

  async function askExample(example: string) {
    if (tab === null || busy) return;
    setQuestion(example);
    await askOnTab(tab, example);
  }

  async function show(index: number) {
    if (tab !== null) await showStep(tab, index);
  }

  async function stop() {
    if (tab !== null) await stopGuide(tab);
  }

  if (!settings) return null;
  const header = (
    <header>
      <span className="logo" dangerouslySetInnerHTML={{ __html: LOGO }} />
      <h1>
        DocLens{app && <span className="for"> for {app.title}</span>}
      </h1>
      {!showSettings && (
        <button className="icon" title="Settings" aria-label="Settings" onClick={() => setShowSettings(true)}>
          <Icon svg={ICONS.gear} />
        </button>
      )}
    </header>
  );
  if (showSettings) {
    return (
      <main>
        {header}
        <h2 className="heading">Settings</h2>
        <SettingsForm
          settings={settings}
          onSaved={(s) => {
            setSettings(s);
            setShowSettings(false);
          }}
          onCancel={settings.token ? () => setShowSettings(false) : null}
        />
      </main>
    );
  }

  const steps = reply?.steps ?? [];
  const quiet = !reply && !busy && !error;
  return (
    <main>
      {header}
      <form className="ask" onSubmit={ask}>
        <textarea
          value={question}
          placeholder={app ? `How do I … in ${app.title}?` : 'How do I …?'}
          rows={2}
          aria-label="Your question"
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              e.currentTarget.form?.requestSubmit();
            }
          }}
        />
        <div className="send">
          <span className="hint">Alt+Shift+H asks from the page itself</span>
          <button type="submit" className="primary" disabled={busy || !question.trim()}>
            Ask
          </button>
        </div>
        {busy && <span className="sweep" />}
      </form>
      {quiet && (
        <section className="empty">
          <p>
            Ask how to do something{app ? ` in ${app.title}` : ' in the app open in this tab'}. DocLens finds it in the
            docs and points at each control to use.
          </p>
          {app && (
            <div className="examples">
              {app.examples.map((example) => (
                <button key={example} type="button" onClick={() => askExample(example)}>
                  {example}
                </button>
              ))}
            </div>
          )}
        </section>
      )}
      {(reply || busy || error) && asked && <h2 className="question">{asked}</h2>}
      {busy && <p className="muted">Reading the docs…</p>}
      {error && <p className="error">{error}</p>}
      {reply && (
        <section>
          {reply.status === 'not_in_docs' && <p className="muted">The docs don't cover this. {reply.text}</p>}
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
                  <span className="num">{i + 1}</span>
                  <div className="what">
                    <button className="step" onClick={() => show(i)} title="Point at it on the page">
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
                  </div>
                </li>
              ))}
            </ol>
          )}
          {steps.length > 0 && (
            <div className="nav">
              <button
                className="quiet"
                disabled={current === null || current === 0}
                onClick={() => show((current ?? 1) - 1)}
              >
                Back
              </button>
              <button
                className="primary"
                disabled={current === null || current >= steps.length - 1}
                onClick={() => show((current ?? -1) + 1)}
              >
                Next
              </button>
              <button className="quiet end" onClick={stop} disabled={current === null}>
                Hide cursor
              </button>
            </div>
          )}
          {reply.citations.length > 0 && (
            <>
              <h3>Sources</h3>
              <ul className="sources">
                {reply.sources
                  .filter((s) => s.cited)
                  .map((s) => (
                    <li key={s.n}>
                      <span className="cite">{s.n}</span>
                      <a href={s.url} target="_blank" rel="noreferrer">
                        {s.title}
                      </a>
                    </li>
                  ))}
              </ul>
            </>
          )}
          <p className="meta">
            Answered by {reply.model ?? 'no model'}
            {reply.tries > 1 ? `, on try ${reply.tries}` : ''}
          </p>
        </section>
      )}
    </main>
  );
}
