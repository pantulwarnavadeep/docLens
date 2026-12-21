import { defineConfig } from 'wxt';

// Chrome and Edge only (decision 76). The extension reads pages on localhost and
// talks to `doclens serve` on 127.0.0.1; it asks for nothing else.
export default defineConfig({
  modules: ['@wxt-dev/module-react'],
  manifest: {
    name: 'DocLens Guide',
    permissions: ['storage'],
    host_permissions: ['http://127.0.0.1/*', 'http://localhost/*'],
    action: { default_title: 'DocLens Guide' },
    // Chrome allows Ctrl or Alt (not both) and no Windows key; FableCut does not use this one.
    commands: {
      ask: { suggested_key: { default: 'Alt+Shift+H' }, description: 'Ask DocLens on this page' },
    },
    // The ask bar and the step card are shown in frames over local apps.
    web_accessible_resources: [
      { resources: ['askbar.html', 'card.html'], matches: ['http://127.0.0.1/*', 'http://localhost/*'] },
    ],
  },
});
