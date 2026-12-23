// Runs in localhost pages. It acts only when the side panel or the DevTools panel asks,
// and only on a page it recognises as a known app. Guide mode points; it never clicks or
// types.

import { APPS, detectApp, type AppPage } from '@/lib/apps';
import { BarFrame } from '@/lib/barframe';
import { StepGuide } from '@/lib/guide';
import {
  isToPage,
  type PickEvent,
  type PingReply,
  type PageState,
  type PointResult,
  type RecordEvent,
  type RecordStatus,
  type StartReply,
  type Step,
  type ToRecorder,
  type ToTagger,
} from '@/lib/messages';
import { clearRecording, loadRecording, Recorder, statusOf, waysOfAsking } from '@/lib/recorder';
import { Tagger } from '@/lib/tagger';
import { Targeter } from '@/lib/target';
import { compact } from '@/lib/uimap/compact';
import { logHeals } from '@/lib/uimap/heal-log';
import { LiveMap } from '@/lib/uimap/live';
import { pageOf } from '@/lib/uimap/page';
import { Finder, type Found, type Saved } from '@/lib/uimap/resolve';
import { openAt, screenOf } from '@/lib/uimap/screen';
import { versionOf } from '@/lib/version';

const NO_APP = 'this page is not a known app';

/** Tell the DevTools panel. It may have been closed meanwhile. */
const report = (event: PickEvent | RecordEvent) => void browser.runtime.sendMessage(event).catch(() => undefined);

let recorder: Recorder | null = null;

async function record(app: AppPage, live: LiveMap, tagger: Tagger, message: ToRecorder): Promise<unknown> {
  const kept = await loadRecording(app.app, await versionOf(app));
  const idle: RecordStatus = { ...statusOf(kept), on: false, task: false };
  switch (message.kind) {
    case 'doclens:record':
      await recorder?.stop();
      recorder = null;
      if (!message.on) return record(app, live, tagger, { kind: 'doclens:record-status' });
      recorder = new Recorder(
        live,
        await loadRecording(app.app, kept.version),
        () => tagger.picking,
        (status) => report({ kind: 'doclens:recorded', ...status }),
        waysOfAsking((message.task ?? []).join('\n')),
      );
      return recorder.status;
    case 'doclens:record-status':
      return recorder?.status ?? idle;
    case 'doclens:record-export':
      return { file: kept };
    case 'doclens:record-clear':
      await recorder?.stop();
      recorder = null;
      await clearRecording();
      return { on: false, task: false, steps: 0, screens: 0, tasks: [] } satisfies RecordStatus;
  }
}

async function pageState(app: AppPage, live: LiveMap, tagger: Tagger): Promise<Omit<PageState, 'share'>> {
  const tags = await tagger.onPage();
  return pageOf(live.take().map, await versionOf(app), tags);
}

/** Finds the controls of these steps on the page. */
async function targeterFor(app: AppPage, live: LiveMap, tagger: Tagger, steps: Step[]): Promise<Targeter | null> {
  if (!steps.some((s) => s.match)) return null;
  const tags = steps.some((s) => s.match?.tag) ? await tagger.saved() : new Map<string, Saved>();
  const healed = (saved: Saved, { score, changes = [] }: Found) =>
    void logHeals([{ at: new Date().toISOString(), app: app.app, element: saved.name, score, changes }]);
  return new Targeter(live, healed, tags);
}

async function answer(tagger: Tagger, message: ToTagger): Promise<unknown> {
  switch (message.kind) {
    case 'doclens:tag-pick':
      if (message.on) tagger.startPicking(report);
      else tagger.stopPicking();
      return { ok: true };
    case 'doclens:tag-list':
      return tagger.list();
    case 'doclens:tag-save':
      return tagger.save(message.tag);
    case 'doclens:tag-edit':
      return tagger.edit(message.id, message.words);
    case 'doclens:tag-remove':
      return tagger.remove(message.id);
    case 'doclens:tag-show':
      if (message.id !== undefined) return tagger.show(message.id);
      tagger.hide();
      return { ok: true };
    case 'doclens:tag-export':
      return tagger.export();
    case 'doclens:tag-import':
      return tagger.import(message.json);
    case 'doclens:tag-copy':
      return tagger.copyFrom(message.from);
  }
}

export default defineContentScript({
  matches: ['http://localhost/*', 'http://127.0.0.1/*'],
  runAt: 'document_idle',
  main() {
    const guide = new StepGuide();
    const bar = new BarFrame();
    let live: LiveMap | null = null;
    let tagger: Tagger | null = null;
    let shown = 0;

    const page = () => {
      const app = APPS.find((a) => a.app === detectApp());
      if (!app) return null;
      live ??= new LiveMap(app.app, app.ui);
      tagger ??= new Tagger(app, live, () => guide.clear());
      return { app, live, tagger };
    };

    // The DevTools panel hands over the element selected in Elements by calling this.
    // The page cannot: it does not share this script's world.
    Object.assign(globalThis, {
      doclensTake: (e: Element | null) => page()?.tagger.take(e) ?? { error: NO_APP },
    });

    browser.runtime.onMessage.addListener((message: unknown, _sender, sendResponse) => {
      if (!isToPage(message)) return;
      if (message.kind === 'doclens:ping') {
        sendResponse({ app: detectApp(), url: location.href } satisfies PingReply);
        return;
      }
      // The ask bar and the step card: on any localhost page, so the bar can say when the
      // page is not an app it knows.
      if (message.kind === 'doclens:bar') {
        const open = message.open === 'toggle' ? !bar.open : message.open;
        if (open) bar.show();
        else bar.hide();
        sendResponse({ ok: true });
        return;
      }
      if (message.kind === 'doclens:bar-move') {
        bar.move(message.phase, message.dx, message.dy);
        sendResponse({ ok: true });
        return;
      }
      if (message.kind === 'doclens:card-get') {
        sendResponse({ view: guide.view });
        return;
      }
      if (message.kind === 'doclens:frame-size') {
        if (message.which === 'bar') bar.fit(message.height, message.logo);
        else guide.fit(message.height);
        sendResponse({ ok: true });
        return;
      }
      if (message.kind === 'doclens:clear') {
        shown++; // a step still being looked up is not wanted any more
        guide.clear();
        sendResponse({ ok: true });
        return;
      }
      if (message.kind === 'doclens:map' || message.kind === 'doclens:save' || message.kind === 'doclens:find') {
        const at = page();
        if (!at) {
          sendResponse({ error: NO_APP });
          return;
        }
        if (message.kind === 'doclens:save') {
          const map = at.live.map ?? at.live.take().map; // ids belong to the last map
          const finder = new Finder(map);
          const wanted = message.ids && new Set(message.ids);
          sendResponse({ saved: map.elements.filter((e) => !wanted || wanted.has(e.id)).map((e) => finder.save(e)) });
          return;
        }
        const { map } = at.live.take();
        if (message.kind === 'doclens:find') {
          const finder = new Finder(map);
          const found = message.saved.map((s) => finder.find(s));
          const when = new Date().toISOString();
          const heals = found.flatMap((f, i) =>
            f.changes
              ? [{ at: when, app: at.app.app, element: message.saved[i]!.name, score: f.score, changes: f.changes }]
              : [],
          );
          if (message.log) void logHeals(heals).then(() => sendResponse({ found }));
          else sendResponse({ found });
          return message.log; // keeps the reply open until the log is written
        }
        sendResponse(message.maxChars ? { map, compact: compact(map, message.maxChars) } : { map });
        return;
      }
      const at = page();
      if (message.kind === 'doclens:start' || message.kind === 'doclens:point') {
        const steps = message.kind === 'doclens:start' ? message.steps : [message.step];
        if (!at) {
          const result: PointResult = { status: 'not_found', reason: NO_APP };
          sendResponse(message.kind === 'doclens:start' ? ({ index: 0, result } satisfies StartReply) : result);
          return;
        }
        at.tagger.hide(); // one cursor at a time
        const asked = ++shown;
        // Asked from the bar: the cursor sets off from its logo. Read now, before the bar
        // closes.
        const from = message.kind === 'doclens:start' ? bar.logo() : null;
        targeterFor(at.app, at.live, at.tagger, steps)
          .then((targeter) => {
            if (asked !== shown) return { status: 'text_only', reason: 'something else was asked' };
            guide.targeter = targeter;
            return message.kind === 'doclens:start'
              ? guide.start(steps, from)
              : guide.show(message.step, [], message.place ?? null);
          })
          .then(sendResponse, (error: unknown) => {
            const reason = error instanceof Error ? error.message : String(error);
            const result: PointResult = { status: 'not_found', reason };
            sendResponse(message.kind === 'doclens:start' ? ({ index: 0, result } satisfies StartReply) : result);
          });
        return true;
      }
      if (!at) {
        sendResponse({ error: NO_APP });
        return;
      }
      if (message.kind === 'doclens:screen') {
        sendResponse({ screen: screenOf(at.live.take().map, new Set(message.known)) });
        return;
      }
      if (message.kind === 'doclens:at') {
        const e = openAt(at.live.take().map, message.key);
        sendResponse({ at: e && [e.scope, e.locators.find((l) => l.by === 'css')?.value] });
        return;
      }
      const reply =
        message.kind === 'doclens:ui'
          ? pageState(at.app, at.live, at.tagger).then((page) => ({ page }))
          : message.kind === 'doclens:record' ||
        message.kind === 'doclens:record-status' ||
        message.kind === 'doclens:record-export' ||
        message.kind === 'doclens:record-clear'
          ? record(at.app, at.live, at.tagger, message)
          : answer(at.tagger, message);
      reply.then(sendResponse, (error: unknown) =>
        sendResponse({ error: error instanceof Error ? error.message : String(error) }),
      );
      return true; // the answer comes later
    });
  },
});
