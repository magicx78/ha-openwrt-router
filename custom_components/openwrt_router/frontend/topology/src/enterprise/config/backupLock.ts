/**
 * backupLock — after a 429 no further backup of this router is asked for until
 * Retry-After has passed. Kept with the client, not in the view: the router
 * may be closed and opened again in the meantime, and "Einfach" and "Experte"
 * share one client (register.ts), so they share the wait. Only a lock:
 * nothing here starts a backup when the time is over.
 */

interface Locks { until: Map<string, number>; version: number; listeners: Set<() => void> }

const all = new WeakMap<object, Locks>();

function locksOf(api: object): Locks {
  let mine = all.get(api);
  if (!mine) {
    mine = { until: new Map(), version: 0, listeners: new Set() };
    all.set(api, mine);
  }
  return mine;
}

/** Locks the router for `seconds` from `now` (ms) and returns when that ends. */
export function lockBackup(api: object, routerId: string, seconds: number, now: number): number {
  const until = now + seconds * 1000;
  const mine = locksOf(api);
  mine.until.set(routerId, until);
  mine.version += 1;
  for (const tell of [...mine.listeners]) tell();
  return until;
}

/** Until when (ms) the router is locked; null when it is not. */
export function backupLockedUntil(api: object, routerId: string, now: number): number | null {
  const until = all.get(api)?.until.get(routerId);
  return until !== undefined && until > now ? until : null;
}

/** When the next wait of this client ends (ms); null when nobody waits. */
export function nextBackupUnlock(api: object, now: number): number | null {
  const open = [...(all.get(api)?.until.values() ?? [])].filter(until => until > now);
  return open.length > 0 ? Math.min(...open) : null;
}

/** Calls `tell` whenever a router is locked; returns how to stop that. */
export function onBackupLock(api: object, tell: () => void): () => void {
  const { listeners } = locksOf(api);
  listeners.add(tell);
  return () => { listeners.delete(tell); };
}

/** Changes with every lock. */
export const backupLockVersion = (api: object): number => all.get(api)?.version ?? 0;
