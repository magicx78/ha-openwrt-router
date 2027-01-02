/**
 * backupOrder — one backup by hand, the same way in "Einfach" and "Experte":
 * send the order once and say how it ended. Nothing here sends an order a
 * second time.
 */

import { ConfigApiError } from './configLogic.ts';
import type { ConfigApi } from './configTypes';

export type BackupOutcome =
  /** Confirmed by the server: whole, only a part, or nothing usable. */
  | { kind: 'ok' | 'partial' | 'failed' }
  /** No confirmation: the version may be there or not. */
  | { kind: 'unclear'; error: unknown }
  /** The server said no, for the reason in `error`. */
  | { kind: 'refused'; error: unknown };

export async function orderBackup(api: Pick<ConfigApi, 'backup'>, routerId: string, note?: string): Promise<BackupOutcome> {
  try {
    return { kind: (await api.backup(routerId, note)).status };
  } catch (error) {
    return { kind: error instanceof ConfigApiError && error.code === 'unconfirmed' ? 'unclear' : 'refused', error };
  }
}
