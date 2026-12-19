// Apps the guide knows, and how to tell that a page is one of them.
// The ready selector matches the backend's registry source (apps/fablecut).

export interface AppPage {
  app: string;
  title: string;
  ready: string;
}

export const APPS: AppPage[] = [{ app: 'fablecut', title: 'FableCut', ready: '#timelinePanel' }];

export function detectApp(doc: Document = document): string | null {
  return APPS.find((a) => doc.querySelector(a.ready) !== null)?.app ?? null;
}
