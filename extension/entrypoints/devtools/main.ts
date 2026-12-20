// DevTools loads this page unseen, once for each inspected tab. It only adds the panel.
// With a callback: before Chrome 152 `create` returns no promise.
browser.devtools.panels.create('DocLens', '', 'tags-panel.html', () => undefined);
