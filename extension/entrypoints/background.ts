import type { Relay, StepDone } from '@/lib/messages';
import { readSession, showStep, stopGuide } from '@/lib/session';

const isStepDone = (m: unknown): m is StepDone =>
  typeof m === 'object' && m !== null && (m as StepDone).kind === 'doclens:step-done' && Number.isInteger((m as StepDone).index);

/** A step on a tab worked: show the next one, or end the guide after the last. Only if that
 * step is still the one shown, so a late message cannot skip a step. */
async function moveOn(tab: number, index: number): Promise<void> {
  const session = await readSession(tab);
  if (session.current !== index) return;
  const steps = session.reply?.steps ?? [];
  if (index + 1 < steps.length) await showStep(tab, index + 1);
  else await stopGuide(tab);
}

const isRelay = (m: unknown): m is Relay =>
  typeof m === 'object' && m !== null && (m as Relay).kind === 'doclens:relay' && typeof (m as Relay).tab === 'number';

/** Pages the content script runs on (see entrypoints/content). */
const LOCAL = /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?\//;

export default defineBackground(() => {
  // Opens the side panel when the toolbar icon is clicked.
  browser.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch((error: unknown) => {
    console.error('DocLens: could not set the side panel behaviour', error);
  });
  // The hotkey (Alt+Shift+H unless the user changed it): opens or closes the ask bar on a
  // local app's page, else opens the side panel. Opening the panel must happen in the hotkey's own turn.
  browser.commands.onCommand.addListener((command, tab) => {
    if (command !== 'ask' || tab?.id === undefined) return;
    if (tab.url && LOCAL.test(tab.url)) {
      browser.tabs.sendMessage(tab.id, { kind: 'doclens:bar', open: 'toggle' }, { frameId: 0 }).catch(() => undefined);
    } else {
      browser.sidePanel.open({ tabId: tab.id }).catch(() => undefined);
    }
  });
  // Passes the DevTools panel's messages on to the page it inspects. Only for the
  // extension's own pages: a content script has no business in other tabs.
  browser.runtime.onMessage.addListener((message: unknown, sender, sendResponse) => {
    const own = sender.url?.startsWith(browser.runtime.getURL('/')) ?? false;
    // The page's guide: the step shown worked. From the tab's own content script only.
    if (isStepDone(message) && sender.id === browser.runtime.id && sender.frameId === 0 && sender.tab?.id !== undefined) {
      void moveOn(sender.tab.id, message.index);
      return;
    }
    // The ask bar and step card frames: which tab they are in.
    if ((message as { kind?: string })?.kind === 'doclens:whoami' && own) {
      sendResponse({ tab: sender.tab?.id });
      return;
    }
    if (!isRelay(message) || !own) return;
    browser.tabs.sendMessage(message.tab, message.message).then(sendResponse, () =>
      sendResponse({ error: 'This page does not answer. Reload it if it was open before the extension was.' }),
    );
    return true;
  });
});
