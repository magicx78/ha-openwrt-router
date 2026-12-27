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
  SwitchPortDevice,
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
  const routers = ids(p.routers);
  // An unreachable switch: its last port values are not trusted (contract 7.4).
  const port: SwitchPort = {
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
  // 1.57.0 (contract 7.12): only present while the MAC table round is valid.
  if (typeof p.uplink === 'boolean') {
    port.uplink = p.uplink;
    port.routersObserved = ids(p.routers_observed);
    port.clients = ids(p.clients);
    const unknown = p.unknown_mac_count;
    port.unknownMacCount = typeof unknown === 'number' && Number.isInteger(unknown) && unknown >= 0 ? unknown : null;
    port.devices = adaptDevices(p.devices);
  }
  return port;
}

/** 1.57.2: `devices` of a port; entries without name, IP and manufacturer are dropped. */
function adaptDevices(raw: unknown): SwitchPortDevice[] {
  if (!Array.isArray(raw)) return [];
  const out: SwitchPortDevice[] = [];
  for (const d of raw) {
    if (!d || typeof d !== 'object') continue;
    const r = d as Record<string, unknown>;
    const device: SwitchPortDevice = { name: str(r.name), ip: str(r.ip) };
    const vendor = str(r.vendor);
    if (vendor) device.vendor = vendor;
    if (device.name == null && device.ip == null && !vendor) continue;
    const client = str(r.client);
    if (client) device.client = client;
    out.push(device);
  }
  return out;
}

/** Sorted non-empty strings of a list; anything else → []. */
function ids(v: unknown): string[] {
  return Array.isArray(v) ? v.filter((r): r is string => typeof r === 'string' && r !== '').sort() : [];
}

const asProvenance = (v: unknown): SwitchProvenance | null =>
  typeof v === 'string' && (PROVENANCES as readonly string[]).includes(v) ? (v as SwitchProvenance) : null;

function uplinkFromEdge(edge: RawSwitchEdge, fallbackPort: string | null): SwitchUplink {
  const a = edge.attributes ?? {};
  const uplink: SwitchUplink = {
    gatewayPort: str(a.gateway_port) ?? fallbackPort,
    switchPort: posInt(a.switch_port),
    provenance: edgeProvenance(edge),
    detectionMethod: str(a.detection_method) ?? undefined,
    conflict: adaptConflicts(a.conflict) ?? null,
  };
  if (asProvenance(a.gateway_port_provenance) === 'inferred') uplink.gatewayPortDerived = true;
  if ('switch_port_provenance' in a) uplink.switchPortProvenance = asProvenance(a.switch_port_provenance);
  return uplink;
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
      const node: SwitchNode = {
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
      // 1.57.0 (contract 7.12): present only with a valid MAC table round.
      if (managed && 'hints' in attr) {
        node.fdbStatus = str(attr.fdb_status);
        node.hints = adaptConflicts(attr.hints) ?? [];
      }
      return node;
    });
}

/** Provenance, switch port and conflicts of an edge that starts at a switch. */
export function switchEdgeInfo(edge: RawSwitchEdge): {
  provenance: SwitchProvenance;
  switchPort: number | null;
  conflict: SwitchConflict[] | undefined;
  configuredMatches: boolean;
} {
  return {
    provenance: edgeProvenance(edge),
    switchPort: posInt(edge.attributes?.switch_port),
    conflict: adaptConflicts(edge.attributes?.conflict),
    configuredMatches: edge.attributes?.configured_matches === true,
  };
}

/**
 * Rank of an incoming router uplink edge when a router has several (contract
 * 7.8, `router_has_other_uplink`): on a managed switch the owner's entry wins
 * (2), then a line measured from the switch's MAC table (1, 1.57.0), then
 * everything else (0), so the result does not depend on edge order; equal
 * ranks keep the old "last edge wins" rule.
 */
export function uplinkRank(edge: RawSwitchEdge, managedSwitchIds: ReadonlySet<string>): number {
  if (!managedSwitchIds.has(edge.from)) return 0;
  const p = edge.attributes?.provenance;
  return p === 'configured' ? 2 : p === 'observed' ? 1 : 0;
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
  if (mbps >= 1000) return `${(mbps / 1000).toLocaleString('de-DE')} Gbit/s`;
  return `${mbps} Mbit/s`;
}

/** Short speed under a lit LED: "1G", "100M"; '' when unknown. */
export function speedShort(mbps: number | null | undefined): string {
  if (mbps == null || !(mbps > 0)) return '';
  if (mbps >= 1000) return `${(mbps / 1000).toLocaleString('de-DE')}G`;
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
  parts.push(...fdbPortTexts(port, routerName));
  parts.push(...extras);
  return parts.join(' · ');
}

/**
 * What the switch's MAC table says about one port (1.57.0), e.g.
 * ["Uplink (gemessen)"], ["gemessen: Router aP2", "Geräte: 2", "weitere MACs: 1"].
 * Empty without a valid MAC table round. Routers are worded "hinter Port n"
 * elsewhere (contract 7.4): a MAC behind a port says nothing about the cable.
 */
export function fdbPortTexts(port: SwitchPort, routerName: (id: string) => string): string[] {
  if (port.uplink === undefined) return [];
  if (port.uplink) return ['Uplink (Richtung Gateway)'];
  const out: string[] = [];
  const observed = port.routersObserved ?? [];
  if (observed.length > 0) out.push(`gemessen: Router ${observed.map(routerName).join(', ')}`);
  const { named, otherClients, otherMacs } = portDeviceParts(port);
  if (named.length > 0) out.push(`Geräte: ${named.join(', ')}`);
  if (otherClients > 0) out.push(named.length > 0 ? `weitere Geräte: ${otherClients}` : `Geräte: ${otherClients}`);
  if (otherMacs > 0) out.push(`weitere MACs: ${otherMacs}`);
  return out;
}

/** "nas (192.0.2.20)", "nas", "AVM (192.0.2.9)", "AVM" or "192.0.2.9" for one end device. */
export function deviceLabel(d: SwitchPortDevice): string {
  const name = d.name ?? d.vendor;
  if (name && d.ip) return `${name} (${d.ip})`;
  return name ?? d.ip ?? '?';
}

/**
 * Named devices of a port and what is left over (1.57.2): `devices` is a
 * part of `clients` (with `client`) plus the unknown MACs (without), so the
 * rest are known clients without a lease name and MACs nobody names.
 */
export function portDeviceParts(port: SwitchPort): { named: string[]; otherClients: number; otherMacs: number } {
  const devices = port.devices ?? [];
  const namedClients = new Set(devices.map(d => d.client).filter((c): c is string => !!c));
  const otherClients = (port.clients ?? []).filter(c => !namedClients.has(c)).length;
  const namedUnknown = devices.filter(d => !d.client).length;
  const otherMacs = Math.max(0, (port.unknownMacCount ?? 0) - namedUnknown);
  return { named: devices.map(deviceLabel), otherClients, otherMacs };
}

/** One row of the visible port list under the switch face (1.57.2). */
export interface PortAssignment {
  ifIndex: number;
  port: number;
  uplink: boolean;
  /** Words for the row: routers, named devices, counts. */
  items: string[];
}

/**
 * What sits on which port, for the always visible list under the face
 * (1.57.2: the face only carried it in tooltips, which phones lack). Lists
 * the uplink and every port with a router (entered or measured), a named
 * device or a count; empty ports are left out. Port order.
 */
export function portAssignments(
  sw: SwitchNode,
  gatewayId: string,
  routerName: (id: string) => string,
): PortAssignment[] {
  const rows: PortAssignment[] = [];
  for (const p of sw.ports ?? []) {
    const uplink = p.uplink === true || sw.uplink?.switchPort === p.ifIndex || p.routers.includes(gatewayId);
    const items: string[] = [];
    const entered = p.routers.filter(r => r !== gatewayId);
    const observed = (p.routersObserved ?? []).filter(r => r !== gatewayId && !entered.includes(r));
    if (entered.length > 0) items.push(`Router ${entered.map(routerName).join(', ')} (eingetragen)`);
    if (observed.length > 0) items.push(`Router ${observed.map(routerName).join(', ')} (gemessen)`);
    if (!uplink) {
      const { named, otherClients, otherMacs } = portDeviceParts(p);
      items.push(...named);
      if (otherClients > 0) items.push(`${otherClients} ${otherClients === 1 ? 'Gerät' : 'Geräte'} ohne Namen`);
      if (otherMacs > 0) items.push(`${otherMacs} ${otherMacs === 1 ? 'MAC' : 'MACs'} ohne Namen`);
    }
    if (uplink || items.length > 0) rows.push({ ifIndex: p.ifIndex, port: portNumber(p), uplink, items });
  }
  return rows;
}

// ── Provenance, uplink and conflict texts ───────────────────────────────────

export const PROVENANCE_TEXT: Record<SwitchProvenance, string> = {
  observed: 'gemessen',
  configured: 'eingetragen',
  inferred: 'vermutet',
};

/** 1.57.0: the switch's MAC table measured what the owner entered (configured_matches). */
export const CONFIRMED_TEXT = 'gemessen, bestätigt Eintragung';

/** Provenance word of a switch line, with the confirmed entry worded as such. */
export function provenanceText(provenance: SwitchProvenance, configuredMatches?: boolean): string {
  return provenance === 'observed' && configuredMatches ? CONFIRMED_TEXT : PROVENANCE_TEXT[provenance];
}

const portUpper = (name: string): string => name.toUpperCase();

export const UPLINK_UNKNOWN = 'Anschluss unbekannt';

/** 1.59.3: gateway port derived from both MAC tables (devices behind the switch). */
export const DERIVED_METHOD = 'switch_fdb_devices';
export const DERIVED_TEXT = 'abgeleitet';

/** Provenance word of a switch uplink; a gateway port from both MAC tables is "abgeleitet", not "vermutet". */
export function uplinkProvenanceText(u: Pick<SwitchUplink, 'provenance' | 'detectionMethod'>): string {
  return isDerivedUplink(u) ? DERIVED_TEXT : PROVENANCE_TEXT[u.provenance];
}

/** The gateway port follows from both MAC tables: more than a guess, less than a measurement. */
export function isDerivedUplink(u: Pick<SwitchUplink, 'provenance' | 'detectionMethod'>): boolean {
  return u.provenance === 'inferred' && u.detectionMethod === DERIVED_METHOD;
}

/** One line under the switch name: where it hangs and how that is known. */
export function uplinkSummary(sw: SwitchNode): string {
  const u = sw.uplink;
  if (!u || !u.gatewayPort) {
    // 1.59.2: the MAC table may know the uplink port even when the
    // gateway's own port is unknown; then say that instead of "unknown".
    const up = (sw.ports ?? []).find(p => p.uplink === true || (u?.switchPort != null && p.ifIndex === u.switchPort));
    if (!up) return UPLINK_UNKNOWN;
    const how = up.uplink === true || u?.switchPortProvenance === 'observed' ? ' (gemessen)' : '';
    return `Uplink an Switch-Port ${portNumber(up)}${how} · Gateway-Port unbekannt`;
  }
  const derivedPort = u.gatewayPortDerived ? ` (${DERIVED_TEXT})` : '';
  const parts = [`hinter ${portUpper(u.gatewayPort)}${derivedPort}`, uplinkProvenanceText(u)];
  if (u.switchPort != null) {
    // 1.57.0: a switch port taken from the MAC table says so.
    const how = u.switchPortProvenance === 'observed' ? ' (gemessen)' : '';
    parts.push(`Switch-Port ${u.switchPort}${how}`);
  }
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
    // 1.57.0: the switch's MAC table contradicts the entry (contract 7.12)
    case 'uplink_port_differs':
      return `Uplink-Port eingetragen ${n(c.configured)}, laut MAC-Tabelle ${n(c.observed)}`;
    case 'fdb_port_differs':
      return `Eingetragen Port ${n(c.configured)}, laut MAC-Tabelle hinter Port ${n(c.observed)}`;
    case 'fdb_seen_at_uplink':
      return `Laut MAC-Tabelle steht der Router am Uplink-Port ${n(c.uplink)}, also vor dem Switch`;
    // 1.59.3: the owner's entry and the port derived from both MAC tables differ
    case 'derived_gateway_port_differs':
      return `Gateway-Port eingetragen ${n(c.configured)}, laut MAC-Tabellen ${n(c.derived)}`;
    default:
      return `Widerspruch: ${c.reason}`;
  }
}

/** German text of a MAC table hint (no contradiction, contract 7.12). */
export function hintText(h: SwitchConflict, routerName: (id: string) => string = (id) => id): string {
  const list = (v: unknown) => (Array.isArray(v) ? v.map(String).join(', ') : '?');
  switch (h.reason) {
    case 'uplink_ambiguous':
      return `Gateway an mehreren Ports gesehen (${list(h.if_indexes)}): Uplink unklar, keine Zuordnung`;
    case 'router_ambiguous': {
      const who = typeof h.router === 'string' ? routerName(h.router) : 'Ein Router';
      return Array.isArray(h.if_indexes)
        ? `${who} an mehreren Ports gesehen (${list(h.if_indexes)}): nicht zugeordnet`
        : `${who} an zwei Switches gesehen: nicht zugeordnet`;
    }
    // 1.59.3: why the switch has no line to the gateway
    case 'gateway_port_unknown': {
      const found = typeof h.mac_count === 'number' && h.mac_count > 0
        ? `nur ${h.mac_count} Gerät hinter dem Switch am Gateway gefunden, zu wenig als Beleg`
        : 'weder der Switch noch Geräte dahinter stehen in den Tabellen des Gateways';
      return `Gateway-Port unbekannt: ${found}. Keine Linie; Port in den Switch-Optionen eintragen`;
    }
    case 'gateway_not_direct': {
      const where = typeof h.gateway_port === 'string' ? `An Gateway-Port ${h.gateway_port.toUpperCase()}` : 'Am Gateway';
      if (h.via === 'router') return `${where} steht auch ein Router, den der Switch am Uplink sieht: keine direkte Linie zum Gateway`;
      if (h.order_unknown === true) return `${where} stehen zwei Switches, Reihenfolge unklar: keine direkte Linie zum Gateway`;
      return `Der Switch hängt hinter einem anderen Switch (${where.replace(/^An /, '').replace(/^Am /, '')}): keine direkte Linie zum Gateway`;
    }
    case 'gateway_port_ambiguous':
      return `Geräte hinter dem Switch stehen am Gateway an mehreren Ports (${Array.isArray(h.gateway_ports) ? h.gateway_ports.map((p) => String(p).toUpperCase()).join(', ') : '?'}): Gateway-Port unklar, keine Linie`;
    case 'shared_port': {
      const who = Array.isArray(h.routers) ? h.routers.map((r) => routerName(String(r))).join(', ') : '?';
      return `Mehrere Router hinter Port ${typeof h.if_index === 'number' ? h.if_index : '?'} (${who}), keiner eindeutig zuerst: nicht zugeordnet`;
    }
    default:
      return `Hinweis: ${h.reason}`;
  }
}

/** One line for the MAC table state of a switch, or null when it reads fine. */
export function fdbStatusText(sw: SwitchNode): string | null {
  if (sw.hints === undefined) return null;
  switch (sw.fdbStatus) {
    case 'ok':
    case null:
    case undefined:
      return null;
    case 'failed':
      return 'MAC-Tabelle: letzte Abfrage fehlgeschlagen, ältere Runde gilt noch';
    case 'too_large':
      return 'MAC-Tabelle: zu groß, nicht ausgewertet';
    case 'too_slow':
      return 'MAC-Tabelle: Runde zu langsam, nicht ausgewertet';
    default:
      return `MAC-Tabelle: ${sw.fdbStatus}`;
  }
}

/** How a switch line is drawn: solid = measured, solid + badge = entered, long dashes + badge = derived, dashed + "?" = guessed. */
export interface SwitchEdgeStyle {
  provenance: SwitchProvenance;
  dashed: boolean;
  derived?: true;
  badge: string | null;
  conflict: boolean;
}

export function switchEdgeStyle(
  provenance: SwitchProvenance | undefined,
  conflict: readonly SwitchConflict[] | null | undefined,
  configuredMatches?: boolean,
  derived?: boolean,
): SwitchEdgeStyle {
  const p = provenance ?? 'inferred';
  if (p === 'inferred' && derived) {
    return { provenance: p, dashed: false, derived: true, badge: DERIVED_TEXT, conflict: (conflict?.length ?? 0) > 0 };
  }
  return {
    provenance: p,
    dashed: p === 'inferred',
    badge:
      p === 'configured' ? 'eingetragen'
        : p === 'inferred' ? '?'
          : configuredMatches ? CONFIRMED_TEXT : null,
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
  /** Router node ids entered on the port (owner entry) or, since 1.57.0, measured behind it; gateway excluded. */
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
    const routers = [...new Set([...p.routers, ...(p.routersObserved ?? [])])].sort();
    marks.set(p.ifIndex, {
      gateway: p.routers.includes(gatewayId) || sw.uplink?.switchPort === p.ifIndex || p.uplink === true,
      routers: routers.filter((r) => r !== gatewayId),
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

/**
 * Extra words of one port in its tooltip: "Richtung Gateway" and the
 * conflict count. "Richtung Gateway" is left out when the MAC table part
 * already says "Uplink (Richtung Gateway)" (it stood there twice).
 */
export function portExtras(port: SwitchPort, mark: PortMarks | undefined): string[] {
  const extras: string[] = [];
  if (mark?.gateway && port.uplink !== true) extras.push('Richtung Gateway');
  if (mark && mark.conflicts.length > 0) extras.push(`${mark.conflicts.length} Widerspruch`);
  return extras;
}

/** All conflict texts that belong to the switch (its uplink and its AP lines), de-duplicated. */
export function switchConflictTexts(sw: SwitchNode, aps: readonly PortMarkAp[]): string[] {
  const all = [...(sw.uplink?.conflict ?? [])];
  for (const ap of aps) if (ap.uplinkTo === sw.id) all.push(...(ap.uplinkConflict ?? []));
  return [...new Set(all.map(conflictText))];
}
