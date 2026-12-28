/**
 * walkStore.ts — the running walk, remembered in this browser. The Home
 * Assistant app reloads the page when the phone changes networks or comes back
 * from another app; the walk then goes on where it was.
 */

export const WALK_KEY = 'openwrt-placement-walk';
export const MAX_WALK_MS = 15 * 60_000;

export interface Walk {
  mac: string | null;
  /** The walk ends by itself then (ms); each measured room moves it. */
  until: number;
  /** The room being measured. */
  room: string | null;
  /** Rooms without steady Wi-Fi that Home Assistant does not know yet. */
  pending: string[];
  kept: string[];
}

type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

function store(): Store | null {
  try { return typeof localStorage !== 'undefined' ? localStorage : null; } catch { return null; }
}

const names = (v: unknown): string[] => (Array.isArray(v) ? v.filter((n): n is string => typeof n === 'string') : []);
const text = (v: unknown): string | null => (typeof v === 'string' && v !== '' ? v : null);

export function loadWalk(now = Date.now(), s: Store | null = store()): Walk | null {
  try {
    const raw = JSON.parse(s?.getItem(WALK_KEY) ?? 'null') as Partial<Walk> | null;
    if (!raw || typeof raw.until !== 'number' || raw.until <= now || raw.until > now + MAX_WALK_MS) return null;
    return { mac: text(raw.mac), until: raw.until, room: text(raw.room), pending: names(raw.pending), kept: names(raw.kept) };
  } catch { return null; }
}

export function saveWalk(walk: Walk | null, s: Store | null = store()): void {
  try {
    if (walk === null) s?.removeItem(WALK_KEY);
    else s?.setItem(WALK_KEY, JSON.stringify(walk));
  } catch { /* the walk goes on, it is only not remembered */ }
}
