// Apps the guide knows, and how to tell that a page is one of them.
// The ready selector matches the backend's registry source (apps/fablecut).

import type { AppUi } from './uimap/types';

export interface AppPage {
  app: string;
  title: string;
  ready: string;
  /** JSON with the app's `version`, on the page's own server. */
  versionUrl: string;
  ui: AppUi;
  /** Questions the side panel offers before anything is asked. Each is in the docs. */
  examples: string[];
}

export const APPS: AppPage[] = [
  {
    app: 'fablecut',
    title: 'FableCut',
    ready: '#timelinePanel',
    versionUrl: '/package.json',
    examples: ['How do I slow down a video clip?', 'How do I add a title?', 'How do I export my video?'],
    // Checked by hand against v1.24.0.
    ui: {
      userContent: [
        { selector: '.clip.c-video', label: 'Video clip' },
        { selector: '.clip.c-audio', label: 'Audio clip' },
        { selector: '.clip.c-image', label: 'Image clip' },
        { selector: '.clip.c-text', label: 'Title clip' },
        { selector: '.clip[data-id]', label: 'Clip' },
        { selector: '.bin-item[data-media-id]', label: 'Media item' },
        { selector: '.comp-item', label: 'Composition' },
        { selector: '.bin-folder', label: 'Media folder' },
        { selector: '.pj-card', label: 'Project card' },
        { selector: '.topbar-center', label: 'Project name' },
        { selector: '.tw', label: 'Transcript word' },
        { selector: '#btnSequences', label: 'Sequences' },
        { selector: '.ctx-item:has(.seq-row-name)', label: 'Sequence' },
        { selector: '.marker-go', label: 'Marker' },
      ],
      userNames: [
        '.clip-label',
        '.bin-name',
        '.bin-folder',
        '.pj-card-name',
        '.seq-name',
        '.seq-row-name',
        '.marker-label',
        '.mix-strip.bus .mix-name',
      ],
      userTextInQuotes: true,
      labels: [
        { selector: '#ruler', label: 'Time ruler' },
        { selector: '#preview', label: 'Preview' },
        { selector: 'canvas.vu-segs, canvas.mix-meter', label: 'Audio meter' },
        { selector: 'canvas.wave', label: 'Audio waveform' },
        { selector: 'canvas.cw-disc', label: 'Color wheel' },
        { selector: 'canvas.scope-cv', label: 'Scope' },
        { selector: '#tcCurrent', label: 'Current time' },
        { selector: '#tracksContent', label: 'Timeline tracks' },
        { selector: '.clip .handle.l', label: 'Clip start edge' },
        { selector: '.clip .handle.r', label: 'Clip end edge' },
        { selector: '.track-head', label: 'Track {data-track} header' },
        { selector: 'input[data-k="boxW"]', label: 'Box width' },
        { selector: 'input[data-k="boxH"]', label: 'Box height' },
        { selector: 'input[data-k="cropL"]', label: 'Crop left %' },
        { selector: 'input[data-k="cropR"]', label: 'Crop right %' },
        { selector: 'input[data-k="cropT"]', label: 'Crop top %' },
        { selector: 'input[data-k="cropB"]', label: 'Crop bottom %' },
        { selector: '.m-split', label: 'Preview size bar' },
      ],
      rows: [
        { selector: '.track-head, .track[data-track]', label: 'Track {data-track}' },
        { selector: '.mix-strip.master', label: 'Master' },
        { selector: '.mix-strip.bus', label: 'Bus {data-strip}' },
        { selector: '.mix-strip', label: 'Track {data-strip}' },
      ],
      selectedClass: ['on', 'active', 'selected', 'sel'],
    },
  },
];

export function detectApp(doc: Document = document): string | null {
  return APPS.find((a) => doc.querySelector(a.ready) !== null)?.app ?? null;
}
