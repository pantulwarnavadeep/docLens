// Opens the side panel when the toolbar icon is clicked.
export default defineBackground(() => {
  browser.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch((error: unknown) => {
    console.error('DocLens: could not set the side panel behaviour', error);
  });
});
