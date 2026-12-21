// Small line icons for the ask bar, the step card and the side panel. Constants only: never
// model text.

import type { CardView } from './messages';

const svg = (body: string) =>
  `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" ` +
  `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;

/** The highlighter colour: DocLens pointing at something. Kept in step with the styles. */
export const MARKER = '#ffd84a';

/** DocLens's mark: a lens with a highlighter stroke in it. */
export const LOGO =
  '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">' +
  `<rect x="5.6" y="8.4" width="9.8" height="4.4" rx="1.2" fill="${MARKER}" transform="rotate(-10 10.5 10.6)"/>` +
  '<circle cx="10.5" cy="10.5" r="7" fill="none" stroke="currentColor" stroke-width="1.8"/>' +
  '<path d="M15.7 15.7L20.5 20.5" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>';

export const ICONS: Record<CardView['icon'] | 'guide' | 'panel' | 'close' | 'gear' | 'grip', string> = {
  click: svg('<path d="M5 3l12 6-5 2-2 5z"/><path d="M12 11l6 6"/>'),
  'right-click': svg('<rect x="6" y="3" width="12" height="18" rx="6"/><path d="M12 3v7"/><path d="M12 10h6"/>'),
  drag: svg('<path d="M4 12h16"/><path d="M8 8l-4 4 4 4"/><path d="M16 8l4 4-4 4"/>'),
  type: svg('<path d="M4 7V5h16v2"/><path d="M12 5v14"/><path d="M9 19h6"/>'),
  keys: svg('<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h.01M11 10h.01M15 10h.01M7 14h10"/>'),
  info: svg('<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h.01"/>'),
  warn: svg('<path d="M12 3l9 16H3z"/><path d="M12 10v4"/><path d="M12 17h.01"/>'),
  guide: svg('<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.5-4.5"/><path d="M11 8v3l2 2"/>'),
  panel: svg('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/>'),
  close: svg('<path d="M6 6l12 12M18 6L6 18"/>'),
  // Six dots: something to take hold of and move.
  grip:
    '<svg viewBox="0 0 10 16" width="10" height="16" fill="currentColor" aria-hidden="true">' +
    '<circle cx="2.5" cy="3" r="1.4"/><circle cx="7.5" cy="3" r="1.4"/><circle cx="2.5" cy="8" r="1.4"/>' +
    '<circle cx="7.5" cy="8" r="1.4"/><circle cx="2.5" cy="13" r="1.4"/><circle cx="7.5" cy="13" r="1.4"/></svg>',
  gear: svg(
    '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 ' +
      '1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 ' +
      '1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 ' +
      '2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 ' +
      '2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  ),
};
