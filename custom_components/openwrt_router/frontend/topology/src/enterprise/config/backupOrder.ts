/**
 * backupOrder — one backup by hand, the same way in "Einfach" and "Experte":
 * is this router still waiting after a 429, send the order once, and say how
 * it ended. Nothing here sends an order a second time.
 */

import { backupLockedUntil, lockBackup } from './backupLock.ts';
import { ConfigApiError, errorInfo } from './configLogic.ts';
import type { ConfigApi } from './configTypes';

export type BackupOutcome =
  /** Confirmed by the server: whole, only a part, or nothing usable. */
  | { kind: 'ok' | 'partial' | 'failed' }
  /** Too soon; possible again at `until` (ms). */
  | { kind: 'wait'; until: number }
  /** No confirmation: the version may be there or not. */
  | { kind: 'unclear'; error: unknown }
  /** The server said no, for the reason in `error`. */
  | { kind: 'refused'; error: unknown };

export async function orderBackup(
  api: Pick<ConfigApi, 'backup'>, routerId: string, note?: string, clock: () => number = Date.now,
): Promise<BackupOutcome> {
  const locked = backupLockedUntil(api, routerId, clock());
  if (locked !== null) return { kind: 'wait', until: locked };
  try {
    return { kind: (await api.backup(routerId, note)).status };
  } catch (error) {
    if (error instanceof ConfigApiError && error.code === 'unconfirmed') return { kind: 'unclear', error };
    const info = errorInfo(error);
    // Without a usable Retry-After nobody knows how long: no lock and no time.
    return info.kind === 'rate_limited' && info.retryAfter !== null
      ? { kind: 'wait', until: lockBackup(api, routerId, info.retryAfter, clock()) }
      : { kind: 'refused', error };
  }
}
