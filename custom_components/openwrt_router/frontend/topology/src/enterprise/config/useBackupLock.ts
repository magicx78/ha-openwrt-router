/** useBackupLock — the waits of backupLock.ts on the screen: draws again when one begins and when one ends. */

import { useCallback, useEffect, useState, useSyncExternalStore } from 'react';
import { backupLockedUntil, backupLockVersion, nextBackupUnlock, onBackupLock } from './backupLock.ts';

/** Returns until when (ms) a router is locked, null when it is not. */
export function useBackupLock(api: object): (routerId: string) => number | null {
  const current = () => backupLockVersion(api);
  const version = useSyncExternalStore(useCallback(tell => onBackupLock(api, tell), [api]), current, current);
  const [woken, wake] = useState(0);
  useEffect(() => {
    const next = nextBackupUnlock(api, Date.now());
    if (next === null) return undefined;
    // a timer that comes a moment early finds the wait still there and is set again
    const t = setTimeout(() => wake(n => n + 1), Math.max(1, next - Date.now()));
    return () => clearTimeout(t);
  }, [api, version, woken]);
  return routerId => backupLockedUntil(api, routerId, Date.now());
}
