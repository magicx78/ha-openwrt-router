/**
 * "Vorher / Nachher" comparison: the gateway's WLAN clients at two moments.
 *
 * Stored snapshots (coordinator, every 10 polls, memory only) hold the WLAN
 * clients the gateway itself reports, keyed by MAC. Before this module the
 * live side was built from the access points, so a comparison with "Jetzt"
 * listed every stored client as removed. Both sides now hold the same set:
 * the gateway's WLAN clients. Older snapshots kept them under `routers`
 * (same content, only the key name changed), so they are read unchanged.
 */
import type { Client, NodeStatus, TopologySnapshot, SnapshotClient } from '../types';

export interface DiffEntry {
  id: string;
  label: string;
  change: 'added' | 'removed' | 'changed';
  detail?: string;
}

/** Minimal shape of the panel data this module needs. */
export interface CompareInput {
  gateway: { id: string; status: NodeStatus | string; wanConnected?: boolean };
  clients: Array<Pick<Client, 'mac' | 'hostname' | 'name' | 'ip' | 'apId' | 'isWifiClient'>>;
}

const UNKNOWN_LABEL = 'Unbekanntes Gerät';

const key = (id: string | undefined | null): string => (id ?? '').trim().toLowerCase();

/** Clients of a snapshot (new key `clients`, old key `routers`), without entries lacking an id. */
export function snapshotClients(s: TopologySnapshot): SnapshotClient[] {
  const list = s.clients ?? s.routers ?? [];
  return list.filter(c => key(c?.id) !== '');
}

/** The live state in snapshot form: WLAN clients of the gateway only. */
export function liveSnapshot(data: CompareInput, ts: number): TopologySnapshot {
  const clients: SnapshotClient[] = data.clients
    .filter(c => c.apId === data.gateway.id && c.isWifiClient === true && key(c.mac) !== '')
    .map(c => ({ id: c.mac, hostname: c.hostname || '', ip: c.ip || '' }));
  return {
    ts,
    clients,
    client_count: clients.length,
    // the stored snapshots hold the WAN state; fall back to reachability only
    // when the gateway does not report it
    wan_connected: data.gateway.wanConnected ?? data.gateway.status !== 'offline',
  };
}

function labelOf(c: SnapshotClient): string {
  return c.hostname || c.ip || UNKNOWN_LABEL;
}

/** MAC -> id of the router a WLAN client is on now, without those at the gateway. */
export function clientsElsewhere(data: CompareInput): Map<string, string> {
  return new Map(data.clients
    .filter(c => c.isWifiClient === true && c.apId && c.apId !== data.gateway.id && key(c.mac) !== '')
    .map(c => [key(c.mac), c.apId]));
}

/**
 * Changes from snapshot `a` (before) to `b` (after). `elsewhere` (MAC -> router
 * name) belongs to `b`: a client found there has roamed and is not gone.
 * Stored snapshots know the gateway only, so it is given for "Jetzt" alone.
 */
export function diffSnapshots(
  a: TopologySnapshot, b: TopologySnapshot, elsewhere: ReadonlyMap<string, string> = new Map(),
): DiffEntry[] {
  const diffs: DiffEntry[] = [];
  const before = new Map(snapshotClients(a).map(c => [key(c.id), c]));
  const after = new Map(snapshotClients(b).map(c => [key(c.id), c]));

  for (const [id, c] of before) {
    if (after.has(id)) continue;
    const router = elsewhere.get(id);
    if (router) diffs.push({ id: `~${id}`, label: labelOf(c), change: 'changed', detail: `jetzt an ${router}` });
    else diffs.push({ id: `-${id}`, label: labelOf(c), change: 'removed', detail: c.ip || undefined });
  }
  for (const [id, c] of after) {
    if (!before.has(id)) diffs.push({ id: `+${id}`, label: labelOf(c), change: 'added', detail: c.ip || undefined });
  }

  const delta = before.size - after.size;
  if (delta !== 0) {
    diffs.push({
      id: '__clients__',
      label: 'WLAN-Clients am Gateway',
      change: 'changed',
      detail: `${before.size} → ${after.size} (${-delta > 0 ? '+' : ''}${-delta})`,
    });
  }

  if (a.wan_connected !== b.wan_connected) {
    diffs.push({
      id: '__wan__',
      label: 'WAN-Verbindung',
      change: b.wan_connected ? 'added' : 'removed',
      detail: b.wan_connected ? 'Online' : 'Offline',
    });
  }
  return diffs;
}
