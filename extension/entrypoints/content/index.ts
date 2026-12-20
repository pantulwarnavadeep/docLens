// Runs in localhost pages. It acts only when the side panel asks, and only on a
// page it recognises as a known app. Guide mode points; it never clicks or types.

import { detectApp } from '@/lib/apps';
import { StepGuide } from '@/lib/guide';
import { isToPage, type PingReply, type PointResult, type StartReply } from '@/lib/messages';

export default defineContentScript({
  matches: ['http://localhost/*', 'http://127.0.0.1/*'],
  runAt: 'document_idle',
  main() {
    const guide = new StepGuide();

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
