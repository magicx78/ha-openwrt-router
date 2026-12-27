/**
 * topologyFilter.ts — which access point cards the status bar filter hides.
 *
 * "Warnungen" keeps every AP that has something to warn about: a status
 * other than online, an open incident (the ⚠ badge on the card) or a client
 * that is not online. Before 1.59.2 it only looked at the clients and hid
 * exactly the APs that carried the ⚠ badge.
 */

import type { AccessPoint, FilterType, NodeStatus } from '../types';
import { countsTotal } from './intel';

/** The AP itself warns: not online, or open incidents (the badge counts every severity). */
export function apHasWarning(ap: Pick<AccessPoint, 'status' | 'incidents'>): boolean {
  return ap.status !== 'online' || countsTotal(ap.incidents) > 0;
}

/** Is the AP card hidden under this filter? `visibleClients` = its clients left after the filter. */
export function apHiddenByFilter(
  filter: FilterType,
  ap: Pick<AccessPoint, 'status' | 'incidents'>,
  visibleClients: number,
): boolean {
  if (filter === 'clients') return true;
  if (filter === 'warnings') return visibleClients === 0 && !apHasWarning(ap);
  return false;
}

export type ClientStatusFilter = 'online' | 'warning' | 'offline';

/** "warning" is a connected client with a weak signal: it is online, never offline. */
export function matchesClientStatus(status: NodeStatus, filter: ClientStatusFilter): boolean {
  return filter === 'online' ? status !== 'offline' : status === filter;
}

/** True when a running search matches this card itself or one of the clients left on it. */
export function cardMatchesSearch(query: string, texts: readonly (string | undefined)[], clientHits: number): boolean {
  const q = query.trim().toLowerCase();
  return q === '' || clientHits > 0 || texts.some(t => (t ?? '').toLowerCase().includes(q));
}

export interface EvidenceLike { ts: number; kind: string; event: unknown }
export interface EvidenceGroup { kind: string; stored: boolean; count: number; first: number; last: number }

/** Equal evidence of an incident as one row: number, first and last time; newest first. */
export function groupEvidence(items: readonly EvidenceLike[]): EvidenceGroup[] {
  const groups = new Map<string, EvidenceGroup>();
  for (const e of items) {
    const stored = Boolean(e.event);
    const key = `${stored}:${e.kind}`;
    const g = groups.get(key);
    if (!g) groups.set(key, { kind: e.kind, stored, count: 1, first: e.ts, last: e.ts });
    else { g.count += 1; g.first = Math.min(g.first, e.ts); g.last = Math.max(g.last, e.ts); }
  }
  return [...groups.values()].sort((a, b) => b.last - a.last);
}
