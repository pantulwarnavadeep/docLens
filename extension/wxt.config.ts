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
  },
});
