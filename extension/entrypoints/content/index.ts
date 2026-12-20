// Runs in localhost pages. It acts only when the side panel asks, and only on a
// page it recognises as a known app. Guide mode points; it never clicks or types.

import { APPS, detectApp } from '@/lib/apps';
import { StepGuide } from '@/lib/guide';
import { isToPage, type PingReply, type PointResult, type StartReply } from '@/lib/messages';
import { compact } from '@/lib/uimap/compact';
import { logHeals } from '@/lib/uimap/heal-log';
import { LiveMap } from '@/lib/uimap/live';
import { Finder } from '@/lib/uimap/resolve';

export default defineContentScript({
  matches: ['http://localhost/*', 'http://127.0.0.1/*'],
  runAt: 'document_idle',
  main() {
    const guide = new StepGuide();
    let live: LiveMap | null = null;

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
        const app = APPS.find((a) => a.app === detectApp());
        if (!app) {
          sendResponse({ error: 'this page is not a known app' });
          return;
        }
        live ??= new LiveMap(app.app, app.ui);
        if (message.kind === 'doclens:save') {
          const map = live.map ?? live.take().map; // ids belong to the last map
          const finder = new Finder(map);
          const wanted = message.ids && new Set(message.ids);
          sendResponse({ saved: map.elements.filter((e) => !wanted || wanted.has(e.id)).map((e) => finder.save(e)) });
          return;
        }
        const { map } = live.take();
        if (message.kind === 'doclens:find') {
          const finder = new Finder(map);
          const found = message.saved.map((s) => finder.find(s));
          const at = new Date().toISOString();
          const heals = found.flatMap((f, i) =>
            f.changes ? [{ at, app: app.app, element: message.saved[i]!.name, score: f.score, changes: f.changes }] : [],
          );
          if (message.log) void logHeals(heals).then(() => sendResponse({ found }));
          else sendResponse({ found });
          return message.log; // keeps the reply open until the log is written
        }
        sendResponse(message.maxChars ? { map, compact: compact(map, message.maxChars) } : { map });
        return;
      }
      const unknown: PointResult = { status: 'not_found', reason: 'this page is not a known app' };
      const known = detectApp() !== null;
      if (message.kind === 'doclens:start') {
        sendResponse(known ? guide.start(message.steps) : ({ index: 0, result: unknown } satisfies StartReply));
        return;
      }
      sendResponse(known ? guide.show(message.step) : unknown);
    });
  },
});
