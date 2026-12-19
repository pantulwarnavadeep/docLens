// Runs in localhost pages. It acts only when the side panel asks, and only on a
// page it recognises as a known app. Guide mode points; it never clicks or types.

import { detectApp } from '@/lib/apps';
import { locate } from '@/lib/locate';
import { isToPage, type PingReply, type PointResult } from '@/lib/messages';
import { Pointer, plain } from '@/lib/pointer';

export default defineContentScript({
  matches: ['http://localhost/*', 'http://127.0.0.1/*'],
  runAt: 'document_idle',
  main() {
    let pointer: Pointer | null = null;
    const overlay = () => {
      if (!pointer || !pointer.attached) pointer = new Pointer();
      return pointer;
    };

    browser.runtime.onMessage.addListener((message: unknown, _sender, sendResponse) => {
      if (!isToPage(message)) return;
      if (message.kind === 'doclens:ping') {
        const reply: PingReply = { app: detectApp(), url: location.href };
        sendResponse(reply);
        return;
      }
      if (message.kind === 'doclens:clear') {
        pointer?.clear();
        pointer = null;
        sendResponse({ ok: true });
        return;
      }
      if (detectApp() === null) {
        sendResponse({ status: 'not_found', reason: 'this page is not a known app' } satisfies PointResult);
        return;
      }
      const step = message.step;
      const text = plain(step.instruction);
      const found = locate(step);
      let result: PointResult;
      if (found.status === 'found') {
        const drawn = overlay().pointAt(found.element, text, step.destructive);
        const box = found.element.getBoundingClientRect();
        result = {
          status: 'pointed',
          method: found.method,
          rect: { x: box.x, y: box.y, width: box.width, height: box.height },
          drawn,
          ambiguous: found.ambiguous,
          labelMatch: found.labelMatch,
          scrolled: found.scrolled,
        };
      } else if (found.status === 'keys') {
        overlay().showKeys(found.keys, text);
        result = found;
      } else {
        const how = step.menu_path ? `\n${step.menu_path.join(' > ')}` : '';
        overlay().showText(text + how);
        result = found;
      }
      sendResponse(result);
    });
  },
});
