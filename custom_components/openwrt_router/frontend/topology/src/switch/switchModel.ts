/**
 * switchModel.ts — pure logic of the switch graphic (switch package 6).
 *
 * Reads the switch nodes and edges of the mesh snapshot (contract 7.4 of
 * docs/plans/2026-11-30-managed-switch.md) and turns them into the panel's
 * SwitchNode model, port LED states, line styles and German texts. No React,
 * no DOM: the adapter (api.ts), the layout and the card use it, and the node
 * tests import it directly.
 *
 * Rule of the project: truth or unknown. A missing value is shown as
 * "unbekannt", never as 0 or "kein Link"; an edge without provenance counts
 * as the weakest kind ("vermutet").
 */

import type {
  SwitchConflict,
  SwitchNode,
  SwitchPort,
  SwitchProvenance,
  SwitchUplink,
} from '../types';
import { formatBitRate } from '../utils/format.ts';

// ── Raw snapshot shapes (only the fields read here) ─────────────────────────

export interface RawSwitchNode {
  id: string;
  type: string;
  label?: string;
  managed?: unknown;
  attributes?: Record<string, unknown> | null;
}

export interface RawSwitchEdge {
  id: string;
  from: string;
  to: string;
  relationship?: string;
  inferred?: unknown;
  attributes?: Record<string, unknown> | null;
}

const PROVENANCES: readonly SwitchProvenance[] = ['observed', 'configured', 'inferred'];

const str = (v: unknown): string | null => (typeof v === 'string' && v !== '' ? v : null);
const bool = (v: unknown): boolean | null => (typeof v === 'boolean' ? v : null);
const finite = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const posInt = (v: unknown): number | null =>
  typeof v === 'number' && Number.isInteger(v) && v > 0 ? v : null;

/** Provenance of a switch edge; missing or odd → "inferred" (the weakest claim). */
export function edgeProvenance(edge: RawSwitchEdge): SwitchProvenance {
  const p = edge.attributes?.provenance;
  if (typeof p === 'string' && (PROVENANCES as readonly string[]).includes(p)) return p as SwitchProvenance;
  return 'inferred';
}

/** `attributes.conflict` → a non-empty list of entries with a reason, else undefined. */
export function adaptConflicts(raw: unknown): SwitchConflict[] | undefined {
  if (!Array.isArray(raw)) return undefined;
  const list = raw.filter(
    (c): c is SwitchConflict => !!c && typeof c === 'object' && typeof (c as SwitchConflict).reason === 'string',
  );
  return list.length > 0 ? list : undefined;
}

function adaptPort(raw: unknown, reachable: boolean): SwitchPort | null {
  if (!raw || typeof raw !== 'object') return null;
  const p = raw as Record<string, unknown>;
  const ifIndex = posInt(p.if_index);
  if (ifIndex == null) return null;
  const speed = finite(p.speed_mbps);
  const routers = Array.isArray(p.routers)
    ? p.routers.filter((r): r is string => typeof r === 'string' && r !== '').sort()
    : [];
  // An unreachable switch: its last port values are not trusted (contract 7.4).
  return {
    ifIndex,
    name: str(p.name),
    alias: str(p.alias),
    operUp: reachable ? bool(p.oper_up) : null,
    adminUp: reachable ? bool(p.admin_up) : null,
    speedMbps: reachable && speed != null && speed > 0 ? speed : null,
    rxBps: reachable ? finite(p.rx_bps) : null,
    txBps: reachable ? finite(p.tx_bps) : null,
    routers,
  };
}

function uplinkFromEdge(edge: RawSwitchEdge, fallbackPort: string | null): SwitchUplink {
  const a = edge.attributes ?? {};
  return {
    gatewayPort: str(a.gateway_port) ?? fallbackPort,
    switchPort: posInt(a.switch_port),
    provenance: edgeProvenance(edge),
    detectionMethod: str(a.detection_method) ?? undefined,
    conflict: adaptConflicts(a.conflict) ?? null,
  };
}

function uplinkFromNode(raw: unknown): SwitchUplink | undefined {
  if (!raw || typeof raw !== 'object') return undefined;
  const u = raw as Record<string, unknown>;
  const p = u.provenance;
  if (p !== 'observed' && p !== 'configured') return undefined;
  return {
    gatewayPort: str(u.gateway_port),
    switchPort: posInt(u.switch_port),
    provenance: p,
    conflict: adaptConflicts(u.conflict) ?? null,
  };
}

/**
 * All switch nodes of a snapshot, managed and inferred, in snapshot order.
 *
 * The gateway → switch line comes from the edge into the switch whose source
 * is the gateway; a managed switch without such an edge falls back to its
 * `attributes.uplink` (same content), else it has no uplink ("Anschluss
 * unbekannt"). Ports exist only for managed switches; duplicate ifIndexes are
 * dropped (both rows, as the backend does).
 */
export function adaptSwitchNodes(
  nodes: readonly RawSwitchNode[],
  edges: readonly RawSwitchEdge[],
  gatewayId: string,
): SwitchNode[] {
  return nodes
    .filter((n) => n.type === 'switch')
    .map((n): SwitchNode => {
      const attr = n.attributes ?? {};
      const managed = n.managed === true;
      const gatewayPort = str(attr.gateway_port);
      const gwEdge = edges.find(
        (e) => e.to === n.id && e.from === gatewayId && (e.relationship ?? 'lan_uplink') === 'lan_uplink',
      );
      const uplink = gwEdge
        ? uplinkFromEdge(gwEdge, gatewayPort)
        : managed ? uplinkFromNode(attr.uplink) : undefined;
      const reachable = managed ? attr.reachable === true : undefined;
      let ports: SwitchPort[] | undefined;
      if (managed) {
        const raw = Array.isArray(attr.ports) ? attr.ports : [];
        const all = raw.map((p) => adaptPort(p, reachable === true)).filter((p): p is SwitchPort => p !== null);
        const count = new Map<number, number>();
        for (const p of all) count.set(p.ifIndex, (count.get(p.ifIndex) ?? 0) + 1);
        ports = all.filter((p) => count.get(p.ifIndex) === 1).sort((a, b) => a.ifIndex - b.ifIndex);
      }
      return {
        id: n.id,
        label: n.label || str(attr.host) || n.id,
        gatewayPort: gatewayPort ?? undefined,
        apCount: finite(attr.ap_count) ?? 0,
        managed,
        entryId: str(attr.entry_id) ?? undefined,
        host: str(attr.host) ?? undefined,
        model: str(attr.model) ?? undefined,
        reachable,
        uplink,
        ports,
      };
    });
}

/** Provenance, switch port and conflicts of an edge that starts at a switch. */
export function switchEdgeInfo(edge: RawSwitchEdge): {
  provenance: SwitchProvenance;
  switchPort: number | null;
  conflict: SwitchConflict[] | undefined;
} {
  return {
    provenance: edgeProvenance(edge),
    switchPort: posInt(edge.attributes?.switch_port),
    conflict: adaptConflicts(edge.attributes?.conflict),
  };
}

/**
 * Rank of an incoming router uplink edge when a router has several (contract
 * 7.8, `router_has_other_uplink`): the owner's entry on a managed switch wins,
 * so the result does not depend on edge order; equal ranks keep the old
 * "last edge wins" rule.
 */
export function uplinkRank(edge: RawSwitchEdge, managedSwitchIds: ReadonlySet<string>): number {
  return managedSwitchIds.has(edge.from) && edge.attributes?.provenance === 'configured' ? 1 : 0;
}

// ── Port LEDs ───────────────────────────────────────────────────────────────

/** LED state of a port: link, no link, switched off by the admin, or unknown. */
export type LedState = 'up' | 'down' | 'off' | 'unknown';

export function ledState(port: SwitchPort, reachable: boolean | undefined): LedState {
  if (reachable === false) return 'unknown';
  if (port.adminUp === false) return 'off';
  if (port.operUp === true) return 'up';
  if (port.operUp === false) return 'down';
  return 'unknown';
}

/** Word for each LED state: the state is never told by colour alone. */
export const LED_TEXT: Record<LedState, string> = {
  up: 'Link',
  down: 'kein Link',
  off: 'abgeschaltet',
  unknown: 'unbekannt',
};

/** Glyph inside the LED for the states that are not "lit" (shape, not colour). */
export const LED_GLYPH: Record<LedState, string> = {
  up: '',
  down: '',
  off: '×',
  unknown: '?',
};

/** Front-panel number of a port: "port 7: Gigabit Copper" → 7, else its ifIndex. */
export function portNumber(port: SwitchPort): number {
  const m = /^\s*port\s*(\d+)\b/i.exec(port.name ?? '');
  return m ? Number(m[1]) : port.ifIndex;
}

/** "1 Gbit/s", "100 Mbit/s" or null when unknown. */
export function speedText(mbps: number | null | undefined): string | null {
  if (mbps == null || !(mbps > 0)) return null;
  if (mbps >= 1000) return `${String(mbps / 1000).replace('.', ',')} Gbit/s`;
  return `${mbps} Mbit/s`;
}

/** Short speed under a lit LED: "1G", "100M"; '' when unknown. */
export function speedShort(mbps: number | null | undefined): string {
  if (mbps == null || !(mbps > 0)) return '';
  if (mbps >= 1000) return `${String(mbps / 1000).replace('.', ',')}G`;
  return `${mbps}M`;
}

/**
 * Text of one port for its tooltip and screen readers, e.g.
 * "Port 2 · Link · 1 Gbit/s · RX 1,0 kbit/s · TX 2,0 kbit/s · Router: aP1".
 */
export function portSummary(
  port: SwitchPort,
  state: LedState,
  routerName: (id: string) => string,
  extras: readonly string[] = [],
): string {
  const parts = [`Port ${portNumber(port)}`, LED_TEXT[state]];
  if (state === 'up') {
    parts.push(speedText(port.speedMbps) ?? 'Geschwindigkeit unbekannt');
    parts.push(`RX ${formatBitRate(port.rxBps)}`, `TX ${formatBitRate(port.txBps)}`);
  }
  if (port.alias) parts.push(port.alias);
  if (port.routers.length > 0) parts.push(`Router: ${port.routers.map(routerName).join(', ')} (eingetragen)`);
  parts.push(...extras);
  return parts.join(' · ');
}

// ── Provenance, uplink and conflict texts ───────────────────────────────────

export const PROVENANCE_TEXT: Record<SwitchProvenance, string> = {
  observed: 'gemessen',
  configured: 'eingetragen',
  inferred: 'vermutet',
};

const portUpper = (name: string): string => name.toUpperCase();

/** One line under the switch name: where it hangs and how that is known. */
export function uplinkSummary(sw: SwitchNode): string {
  const u = sw.uplink;
  if (!u || !u.gatewayPort) return 'Anschluss unbekannt';
  const parts = [`hinter ${portUpper(u.gatewayPort)}`, PROVENANCE_TEXT[u.provenance]];
  if (u.switchPort != null) parts.push(`Switch-Port ${u.switchPort}`);
  return parts.join(' · ');
}

/** German text of one conflict entry (all reasons of contract 7.4). */
export function conflictText(c: SwitchConflict): string {
  const n = (v: unknown) => (typeof v === 'number' || typeof v === 'string' ? String(v) : '?');
  switch (c.reason) {
    case 'port_down_router_online':
      return `Port ${n(c.if_index)} hat keinen Link, der Router ist aber online`;
    case 'speed_mismatch':
      return `Geschwindigkeit weicht ab: Switch ${n(c.switch_mbps)} Mbit/s, Router ${n(c.router_mbps)} Mbit/s (${n(c.router_port)})`;
    case 'gateway_port_differs': {
      const observed = Array.isArray(c.observed) ? c.observed.map(String).join(', ') : '?';
      return `Eingetragen ${n(c.configured)}, gemessen ${observed}`;
    }
    case 'replaces_observed_uplink':
      return `Der Eintrag ersetzt eine gemessene Verbindung (${n(c.detection_method)} an ${n(c.gateway_port)})`;
    case 'router_has_other_uplink':
      return 'Der Router hat zusätzlich eine andere Verbindung';
    default:
      return `Widerspruch: ${c.reason}`;
  }
}

/** How a switch line is drawn: solid = measured, solid + badge = entered, dashed + "?" = guessed. */
export interface SwitchEdgeStyle {
  provenance: SwitchProvenance;
  dashed: boolean;
  badge: string | null;
  conflict: boolean;
}

export function switchEdgeStyle(
  provenance: SwitchProvenance | undefined,
  conflict: readonly SwitchConflict[] | null | undefined,
): SwitchEdgeStyle {
  const p = provenance ?? 'inferred';
  return {
    provenance: p,
    dashed: p === 'inferred',
    badge: p === 'configured' ? 'eingetragen' : p === 'inferred' ? '?' : null,
    conflict: (conflict?.length ?? 0) > 0,
  };
}

/** Port text on a switch line: "Port 5", or "Port ?" when the port is unknown. */
export function switchPortText(port: number | null | undefined): string {
  return port != null ? `Port ${port}` : 'Port ?';
}

// ── Per-port marks on the front panel ───────────────────────────────────────

/** What the front panel marks on one port besides its LED. */
export interface PortMarks {
  /** The port faces the gateway (uplink switch port, or the gateway is entered on it). */
  gateway: boolean;
  /** Router node ids entered on the port (owner entry, "eingetragen"), gateway excluded. */
  routers: string[];
  /** Contradictions of the edges that use this switch port. */
  conflicts: SwitchConflict[];
}

/** Minimal AP shape for the marks (uplinkTo, switchPort, conflicts). */
export interface PortMarkAp {
  id: string;
  uplinkTo: string;
  switchPort?: number | null;
  uplinkConflict?: SwitchConflict[];
}

/** Marks of every listed port of a switch, keyed by ifIndex. */
export function portMarks(sw: SwitchNode, gatewayId: string, aps: readonly PortMarkAp[]): Map<number, PortMarks> {
  const marks = new Map<number, PortMarks>();
  for (const p of sw.ports ?? []) {
    marks.set(p.ifIndex, {
      gateway: p.routers.includes(gatewayId) || sw.uplink?.switchPort === p.ifIndex,
      routers: p.routers.filter((r) => r !== gatewayId),
      conflicts: [],
    });
  }
  const add = (port: number | null | undefined, list: readonly SwitchConflict[] | null | undefined) => {
    if (port == null || !list) return;
    const m = marks.get(port);
    if (m) m.conflicts.push(...list);
  };
  add(sw.uplink?.switchPort, sw.uplink?.conflict);
  for (const ap of aps) if (ap.uplinkTo === sw.id) add(ap.switchPort, ap.uplinkConflict);
  return marks;
}

/** All conflict texts that belong to the switch (its uplink and its AP lines), de-duplicated. */
export function switchConflictTexts(sw: SwitchNode, aps: readonly PortMarkAp[]): string[] {
  const all = [...(sw.uplink?.conflict ?? [])];
  for (const ap of aps) if (ap.uplinkTo === sw.id) all.push(...(ap.uplinkConflict ?? []));
  return [...new Set(all.map(conflictText))];
}
