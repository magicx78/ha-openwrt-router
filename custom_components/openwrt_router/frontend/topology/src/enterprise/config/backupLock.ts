/**
 * backupLock — after a 429 no further backup of this router is asked for until
 * Retry-After has passed. Kept with the client, not in the view: the router
 * may be closed and opened again in the meantime. Only a lock: nothing here
 * starts a backup when the time is over.
 */

const locks = new WeakMap<object, Map<string, number>>();

/** Locks the router for `seconds` from `now` (ms) and returns when that ends. */
export function lockBackup(api: object, routerId: string, seconds: number, now: number): number {
  const until = now + seconds * 1000;
  const mine = locks.get(api) ?? new Map<string, number>();
  mine.set(routerId, until);
  locks.set(api, mine);
  return until;
}

/** Until when (ms) the router is locked; null when it is not. */
export function backupLockedUntil(api: object, routerId: string, now: number): number | null {
  const until = locks.get(api)?.get(routerId);
  return until !== undefined && until > now ? until : null;
}
