// The map as short lines, best first, to fit a prompt. No boxes and no locators:
// a model picks an id, and code turns it into a place.

import { distance } from './snapshot';
import type { UiElement, UiMap } from './types';

function line(e: UiElement): string {
  const { expanded, ...state } = e.state;
  const flags = Object.entries(state)
    .filter(([, on]) => on)
    .map(([name]) => name);
  if (expanded !== undefined) flags.push(expanded ? 'expanded' : 'collapsed');
  if (!e.visible) flags.push('hidden');
  else if (!e.inViewport) flags.push('scrolled away');
  if (e.covered) flags.push('covered');
  const near = e.nearbyText && e.nearbyText !== e.name ? ` near "${e.nearbyText}"` : '';
  const hint = e.title ? ` (${e.title.slice(0, 60)})` : '';
  const path = e.parentPath.length > 0 ? ` in ${e.parentPath.join(' > ')}` : '';
  return `${e.role} "${e.name}"${hint}${near}${path}${flags.length > 0 ? ` [${flags.join(', ')}]` : ''}`;
}

/** At most `maxChars`. Elements that read the same share a line: the first id, then how many.
 * `left`: lines that did not fit, `usableLeft` those that can be used right now. */
export function compact(map: UiMap, maxChars: number) {
  const groups = new Map<string, { id: string; count: number; usable: boolean }>();
  for (const e of map.elements) {
    const l = line(e);
    const group = groups.get(l);
    if (group) group.count++;
    else groups.set(l, { id: e.id, count: 1, usable: distance(e) === 0 });
  }
  const lines: string[] = [];
  let size = 0;
  for (const [l, { id, count }] of groups) {
    const full = `${id} ${l}${count > 1 ? ` x${count}` : ''}`;
    if (size + full.length + 1 > maxChars) break;
    lines.push(full);
    size += full.length + 1;
  }
  const rest = [...groups.values()].slice(lines.length);
  return { text: lines.join('\n'), shown: lines.length, left: rest.length, usableLeft: rest.filter((g) => g.usable).length };
}
