/**
 * viewMode.ts — "Einfach" or "Experte": which face of the panel is shown.
 *
 * Only a display choice, never a permission: the backend checks every route
 * itself, and "Experte" shows a non-admin nothing the panel did not show
 * before. The choice lives in this browser; without one, administrators
 * are asked once (FirstChoice), everybody else starts with "Einfach".
 */

export type ViewMode = 'simple' | 'expert';

export const VIEW_KEY = 'openwrt-topology-view';
export const VIEW_LABEL: Record<ViewMode, string> = { simple: 'Einfach', expert: 'Experte' };

type Store = Pick<Storage, 'getItem' | 'setItem'>;

function store(): Store | null {
  try { return typeof localStorage !== 'undefined' ? localStorage : null; } catch { return null; }
}

/** The remembered choice; null when none, unreadable or unknown. */
export function loadViewMode(s: Store | null = store()): ViewMode | null {
  try {
    const v = s?.getItem(VIEW_KEY);
    return v === 'simple' || v === 'expert' ? v : null;
  } catch { return null; }
}

export function saveViewMode(mode: ViewMode, s: Store | null = store()): void {
  try { s?.setItem(VIEW_KEY, mode); } catch { /* nothing remembered */ }
}

export function initialViewMode(isAdmin: boolean, saved: ViewMode | null = loadViewMode()): ViewMode {
  return saved ?? (isAdmin ? 'expert' : 'simple');
}

/**
 * Ask once which view it should be: an administrator in a browser without a
 * choice, opening the panel itself (a dashboard card says where to start).
 * Everybody else starts with "Einfach" unasked.
 */
export function needsFirstChoice(isAdmin: boolean, startGiven: boolean, saved: ViewMode | null = loadViewMode()): boolean {
  return isAdmin && !startGiven && saved === null;
}
