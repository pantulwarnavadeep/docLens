// Runs in localhost pages. It acts only when the side panel or the DevTools panel asks,
// and only on a page it recognises as a known app. Guide mode points; it never clicks or
// types.

import { APPS, detectApp } from '@/lib/apps';
import { StepGuide } from '@/lib/guide';
import {
  isToPage,
  type PickEvent,
  type PingReply,
  type PointResult,
  type StartReply,
  type ToTagger,
} from '@/lib/messages';
import { Tagger } from '@/lib/tagger';
import { compact } from '@/lib/uimap/compact';
import { logHeals } from '@/lib/uimap/heal-log';
import { LiveMap } from '@/lib/uimap/live';
import { Finder } from '@/lib/uimap/resolve';

const NO_APP = 'this page is not a known app';

/** Tell the DevTools panel. It may have been closed meanwhile. */
const report = (event: PickEvent) => void browser.runtime.sendMessage(event).catch(() => undefined);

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
    let live: LiveMap | null = null;
    let tagger: Tagger | null = null;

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
      if (message.kind === 'doclens:clear') {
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
      if (message.kind === 'doclens:start' || message.kind === 'doclens:point') {
        const unknown: PointResult = { status: 'not_found', reason: NO_APP };
        const known = detectApp() !== null;
        tagger?.hide(); // one cursor at a time
        if (message.kind === 'doclens:start') {
          sendResponse(known ? guide.start(message.steps) : ({ index: 0, result: unknown } satisfies StartReply));
        } else {
          sendResponse(known ? guide.show(message.step) : unknown);
        }
        return;
      }
      const at = page();
      if (!at) {
        sendResponse({ error: NO_APP });
        return;
      }
      answer(at.tagger, message).then(sendResponse, (error: unknown) =>
        sendResponse({ error: error instanceof Error ? error.message : String(error) }),
      );
      return true; // the answer comes later
    });
  },
});
