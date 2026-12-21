import { useCallback, useEffect, useState, type FormEvent } from 'react';
import type {
  Picked,
  PickEvent,
  RecordEvent,
  RecordExport,
  RecordStatus,
  Relay,
  TagExport,
  TagList,
  TagReply,
  TagState,
  ToRecorder,
  ToTagger,
} from '@/lib/messages';
import { LIMITS, type Tag } from '@/lib/tags';

type Words = Pick<Tag, 'label' | 'task' | 'notes'>;
type Failed = { error: string };

const { inspectedWindow, network } = browser.devtools;
const tab = inspectedWindow.tabId;

async function ask<T extends object>(message: ToTagger | ToRecorder): Promise<T | Failed> {
  const relay: Relay = { kind: 'doclens:relay', tab, message };
  return (await browser.runtime.sendMessage(relay)) as T | Failed;
}

/** The element selected in Elements. The call runs in our content script, not in the page's own code. */
function takeSelected(): Promise<{ picked: Picked } | Failed> {
  return new Promise((resolve) => {
    const done = (result: unknown, failed: unknown) =>
      resolve(
        failed || !result
          ? { error: 'Select an element in the Elements panel first, in a page of a known app.' }
          : (result as { picked: Picked } | Failed),
      );
    inspectedWindow.eval('doclensTake($0 ?? null)', { useContentScriptContext: true }, done);
  });
}

/** Save an object as a JSON file. */
function download(content: object, name: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(content, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

const STATUS: Record<TagState['status'], string> = {
  ready: 'On screen',
  hidden: 'In the page, out of sight',
  unsure: 'Several elements fit',
  lost: 'Not in the page now',
};

const many = (n: number) => `${n} ${n === 1 ? 'tag' : 'tags'}`;

interface FormProps {
  start: Words;
  words: string;
  submit: string;
  onSave: (words: Words) => void;
  onCancel: () => void;
}

function TagForm({ start, words: about, submit, onSave, onCancel }: FormProps) {
  const [words, setWords] = useState<Words>({ label: start.label, task: start.task, notes: start.notes });
  const set = (key: keyof Words) => (e: { target: { value: string } }) => setWords({ ...words, [key]: e.target.value });

  function save(event: FormEvent) {
    event.preventDefault();
    if (words.label.trim()) onSave(words);
  }

  return (
    <form className="tag-form" onSubmit={save}>
      <p className="words">{about}</p>
      <label>
        Label
        <input name="label" required autoFocus maxLength={LIMITS.label} value={words.label} onChange={set('label')} />
      </label>
      <label>
        Docs concept or task
        <input name="task" maxLength={LIMITS.task} value={words.task} onChange={set('task')} />
      </label>
      <label>
        Notes
        <textarea name="notes" rows={2} maxLength={LIMITS.notes} value={words.notes} onChange={set('notes')} />
      </label>
      <div className="bar">
        <button type="submit">{submit}</button>
        <button type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export default function Panel() {
  const [list, setList] = useState<TagList | null>(null);
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState<Picked | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [recording, setRecording] = useState<RecordStatus | null>(null);
  const [asked, setAsked] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  /** Why the page gives no tags. Apart from `error`, which the next look must not wipe. */
  const [away, setAway] = useState('');

  const refresh = useCallback(async (): Promise<boolean> => {
    const reply = await ask<TagList>({ kind: 'doclens:tag-list' });
    if ('error' in reply) {
      setList(null);
      setAway(reply.error);
      return false;
    }
    setAway('');
    setList(reply);
    const recorded = await ask<RecordStatus>({ kind: 'doclens:record-status' });
    setRecording('error' in recorded ? null : recorded);
    return true;
  }, []);

  const took = useCallback((event: PickEvent | { picked: Picked } | Failed) => {
    setNote('');
    setEditing(null);
    if ('picked' in event) {
      setError('');
      setPicked(event.picked);
    } else if ('error' in event) {
      setError(event.error);
    }
  }, []);

  useEffect(() => {
    let timers: ReturnType<typeof setTimeout>[] = [];
    const stopTimers = () => timers.forEach(clearTimeout);
    const navigated = () => {
      stopTimers();
      setPicking(false);
      setList(null); // what was found belongs to the page before
      // The app goes on building its panels and loading the project after the page is there.
      timers = [500, 1500, 4000].map((ms) => setTimeout(() => void refresh(), ms));
    };
    const heard = (message: unknown, sender: { tab?: { id?: number } }) => {
      if (sender.tab?.id !== tab) return;
      const event = message as PickEvent | RecordEvent;
      if (event.kind === 'doclens:recorded') setRecording(event);
      if (event.kind !== 'doclens:picked') return;
      setPicking(false);
      took(event);
    };
    const seen = () => {
      if (document.visibilityState === 'visible') void refresh();
    };
    void refresh();
    network.onNavigated.addListener(navigated);
    browser.runtime.onMessage.addListener(heard);
    document.addEventListener('visibilitychange', seen);
    // Back from the page, where a dialog may have been opened or closed.
    document.documentElement.addEventListener('mouseenter', seen);
    return () => {
      stopTimers();
      network.onNavigated.removeListener(navigated);
      browser.runtime.onMessage.removeListener(heard);
      document.removeEventListener('visibilitychange', seen);
      document.documentElement.removeEventListener('mouseenter', seen);
    };
  }, [refresh, took]);

  /** Send, then look at the tags again. */
  async function act(message: ToTagger, done: (count: number) => string) {
    const reply = await ask<Exclude<TagReply, Failed>>(message);
    setNote('');
    if ('error' in reply) return setError(reply.error);
    setError('');
    if (await refresh()) setNote(done(reply.count ?? 0));
  }

  async function pick(on: boolean) {
    setPicked(null);
    setNote('');
    const reply = await ask<Exclude<TagReply, Failed>>({ kind: 'doclens:tag-pick', on });
    if ('error' in reply) return setError(reply.error);
    setError('');
    setAway(''); // it answers now
    setPicking(on);
  }

  async function add(words: Words) {
    if (!picked) return;
    const tag: Tag = { ...words, id: crypto.randomUUID(), at: new Date().toISOString(), saved: picked.saved };
    setPicked(null);
    await act({ kind: 'doclens:tag-save', tag }, () => `Saved “${words.label.trim()}”.`);
  }

  async function show(id: string) {
    const reply = await ask<Exclude<TagReply, Failed>>({ kind: 'doclens:tag-show', id });
    setNote('');
    setError('error' in reply ? reply.error : '');
  }

  async function exportTags() {
    const reply = await ask<Exclude<TagExport, Failed>>({ kind: 'doclens:tag-export' });
    if ('error' in reply) return setError(reply.error);
    const { file } = reply;
    download(file, `doclens-tags-${file.app}-${file.version}.json`);
    setNote(`Exported ${many(file.tags.length)}.`);
  }

  async function record(message: ToRecorder) {
    const reply = await ask<RecordStatus>(message);
    if ('error' in reply) return setError(reply.error);
    setError('');
    setRecording(reply);
  }

  async function exportRecording() {
    const reply = await ask<Exclude<RecordExport, Failed>>({ kind: 'doclens:record-export' });
    if ('error' in reply) return setError(reply.error);
    download(reply.file, `doclens-recording-${reply.file.app}-${reply.file.version}.json`);
  }

  async function importTags(input: HTMLInputElement) {
    const file = input.files?.[0];
    if (!file) return;
    const json = await file.text();
    input.value = ''; // so the same file can be chosen again
    await act({ kind: 'doclens:tag-import', json }, (n) => `Imported ${many(n)}.`);
  }

  const found = list?.tags.filter((t) => t.status === 'ready' || t.status === 'hidden').length ?? 0;
  return (
    <main>
      <header>
        <h1>{list ? `${list.app} ${list.version === 'unknown' ? '(version unknown)' : list.version}` : 'DocLens tags'}</h1>
        {list && (
          <span className="muted count">
            {many(list.tags.length)}, {found} found in the page
          </span>
        )}
      </header>
      <div className="bar">
        {picking ? (
          <button onClick={() => pick(false)}>Stop picking</button>
        ) : (
          <button className="main" onClick={() => pick(true)}>
            Pick an element
          </button>
        )}
        <button onClick={async () => took(await takeSelected())}>Use the one selected in Elements</button>
        <button onClick={() => refresh()}>Check again</button>
        <button onClick={exportTags} disabled={!list?.tags.length}>
          Export
        </button>
        <label className="button">
          Import
          <input type="file" accept=".json,application/json" onChange={(e) => importTags(e.currentTarget)} />
        </label>
      </div>
      {picking && <p className="muted">Click an element in the page. The click does not reach the app. Esc stops.</p>}
      {(away || error) && (
        <p className="error" role="alert">
          {away || error}
        </p>
      )}
      {note && (
        <p className="muted" role="status">
          {note}
        </p>
      )}
      {picked && (
        <TagForm
          key={JSON.stringify(picked.saved)}
          start={{ label: picked.name.slice(0, LIMITS.label), task: '', notes: '' }}
          words={[...picked.saved.parentPath, picked.words].join(' › ')}
          submit="Save tag"
          onSave={add}
          onCancel={() => setPicked(null)}
        />
      )}
      {list?.tags.length === 0 && !picked && <p className="muted">No tags for this version yet.</p>}
      {Object.entries(list?.others ?? {}).map(([version, n]) => (
        <p key={version} className="muted">
          Version {version} has {many(n)}.{' '}
          <button onClick={() => act({ kind: 'doclens:tag-copy', from: version }, (c) => `Copied ${many(c)}.`)}>
            Copy to this version
          </button>
        </p>
      ))}
      <ul className="tags">
        {list?.tags.map((t) =>
          editing === t.id ? (
            <li key={t.id}>
              <TagForm
                start={t}
                words={t.words}
                submit="Save changes"
                onCancel={() => setEditing(null)}
                onSave={(words) => {
                  setEditing(null);
                  void act({ kind: 'doclens:tag-edit', id: t.id, words }, () => `Saved “${words.label.trim()}”.`);
                }}
              />
            </li>
          ) : (
            <li key={t.id} data-status={t.status}>
              <strong>{t.label}</strong>
              <span className={`status ${t.status}`}>
                {STATUS[t.status]}
                {t.healed && '. The page had changed, so the tag was updated.'}
              </span>
              <span className="muted">{[...t.where, t.words].join(' › ')}</span>
              {t.task && <span>For: {t.task}</span>}
              {t.notes && <span>{t.notes}</span>}
              <div className="bar">
                <button onClick={() => show(t.id)}>Show</button>
                <button onClick={() => setEditing(t.id)}>Edit</button>
                {removing === t.id ? (
                  <>
                    <button
                      className="danger"
                      onClick={() => {
                        setRemoving(null);
                        void act({ kind: 'doclens:tag-remove', id: t.id }, () => `Removed “${t.label}”.`);
                      }}
                    >
                      Remove this tag
                    </button>
                    <button onClick={() => setRemoving(null)}>Keep it</button>
                  </>
                ) : (
                  <button onClick={() => setRemoving(t.id)}>Remove</button>
                )}
              </div>
            </li>
          ),
        )}
      </ul>
      {recording && (
        <section className="recording">
          <h2>Teach it the way around</h2>
          <p className="muted">
            Record which click opens what while you use the app. Clicks only: nothing you type is kept.
          </p>
          <label className="asked">
            Or record one task: how you would ask for it, one way per line
            <textarea
              name="asked"
              rows={3}
              value={asked}
              disabled={recording.on}
              placeholder={'How do I slow down a clip?\nmake my video slow motion'}
              onChange={(e) => setAsked(e.currentTarget.value)}
            />
          </label>
          <div className="bar">
            {!recording.task && (
              <button onClick={() => record({ kind: 'doclens:record', on: !recording.on })}>
                {recording.on ? 'Stop recording' : 'Record my clicks'}
              </button>
            )}
            {(!recording.on || recording.task) && (
              <button
                disabled={!recording.on && !asked.trim()}
                onClick={() => {
                  if (recording.on) setAsked('');
                  void record({ kind: 'doclens:record', on: !recording.on, task: asked.split('\n') });
                }}
              >
                {recording.on ? 'Finish task' : 'Record a task'}
              </button>
            )}
            <button onClick={exportRecording} disabled={recording.steps === 0 && recording.tasks.length === 0}>
              Export recording
            </button>
            <button
              onClick={() => record({ kind: 'doclens:record-clear' })}
              disabled={recording.on || (recording.screens === 0 && recording.tasks.length === 0)}
            >
              Clear recording
            </button>
            <span className="muted recorded">
              {recording.steps} {recording.steps === 1 ? 'step' : 'steps'}, {recording.screens} screens,{' '}
              {recording.tasks.length} {recording.tasks.length === 1 ? 'task' : 'tasks'}
            </span>
          </div>
          {recording.task && <p className="muted">Do the task in the app now, then press Finish task.</p>}
          {recording.tasks.length > 0 && (
            <ol className="tasks">
              {recording.tasks.map((t, i) => (
                <li key={i}>{t}</li>
              ))}
            </ol>
          )}
        </section>
      )}
      {found > 0 && (
        <button className="link" onClick={() => void ask({ kind: 'doclens:tag-show' })}>
          Hide the cursor
        </button>
      )}
    </main>
  );
}
