import type { Relay } from '@/lib/messages';

const isRelay = (m: unknown): m is Relay =>
  typeof m === 'object' && m !== null && (m as Relay).kind === 'doclens:relay' && typeof (m as Relay).tab === 'number';

export default defineBackground(() => {
  // Opens the side panel when the toolbar icon is clicked.
  browser.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch((error: unknown) => {
    console.error('DocLens: could not set the side panel behaviour', error);
  });
  // Passes the DevTools panel's messages on to the page it inspects. Only for the
  // extension's own pages: a content script has no business in other tabs.
  browser.runtime.onMessage.addListener((message: unknown, sender, sendResponse) => {
    if (!isRelay(message) || !sender.url?.startsWith(browser.runtime.getURL('/'))) return;
    browser.tabs.sendMessage(message.tab, message.message).then(sendResponse, () =>
      sendResponse({ error: 'This page does not answer. Reload it if it was open before the extension was.' }),
    );
    return true;
  });
});
