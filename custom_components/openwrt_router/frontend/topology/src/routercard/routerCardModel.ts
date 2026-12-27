/**
 * routerCardModel.ts — pure data for the router card (gateway and access points).
 *
 * One card for every router, built after the owner's drawing (plan
 * docs/plans/2026-12-06-topology-router-card.md). Only values the snapshot
 * really has are shown: a missing value is "–", a port the router does not
 * report is not drawn, a port without link stays dark. No React, no DOM.
 */

import type { AccessPoint, Gateway, NodeStatus, PortStat } from '../types';
import { historySeries } from '../devices/deviceModel';
import { NO_VALUE } from '../utils/format';

/** Missing value: the panel's dash (utils/format NO_VALUE). */
export const DASH = NO_VALUE;

export type LedState = 'off' | 'on' | 'act';

export interface RouterCardPort {
  /** Lower-case port name, also the cable anchor key ("wan", "lan1"). */
  key: string;
  label: string;
  role: 'wan' | 'lan';
  up: boolean;
  speed: string;
  vlan: string;
  /** All VLANs of the port ("VLAN 10, 20, 30"), '' without. */
  vlanTitle: string;
  stat: PortStat;
}

export interface RouterCardVlan {
  id: number;
  state: 'up' | 'down' | 'unknown';
}

export interface RouterCardModel {
  id: string;
  kind: 'gateway' | 'ap';
  name: string;
  model: string;
  status: NodeStatus;
  statusText: string;
  lan: string;
  wan: string;
  uptime: string;
  cpu: number | null;
  cpuHistory: number[];
  mem: number | null;
  memHistory: number[];
  vlans: RouterCardVlan[];
  vlansStale: boolean;
  ports: RouterCardPort[];
  /** null = unknown (shown as "–"). */
  clients: number | null;
}

const STATUS_TEXT: Record<NodeStatus, string> = { online: 'Online', warning: 'Warnung', offline: 'Offline' };

function text(v: string | null | undefined): string {
  return v != null && String(v).trim() !== '' ? String(v) : DASH;
}

function finite(v: number | null | undefined): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}

/** "1 Gbit/s", "2,5 Gbit/s", "100 Mbit/s"; "–" without a value. */
export function portSpeedText(mbps: number | null | undefined): string {
  const v = finite(mbps);
  if (v == null || v <= 0) return DASH;
  if (v >= 1000) return `${(v / 1000).toLocaleString('de-DE', { maximumFractionDigits: 1 })} Gbit/s`;
  return `${Math.round(v)} Mbit/s`;
}

/** "WAN", "LAN1", "ETH0" — the label printed on the device. */
export function portLabel(name: string): string {
  return name.trim().toUpperCase();
}

function portRole(p: PortStat): 'wan' | 'lan' {
  if (p.role) return p.role;
  return /^wan/i.test(p.name) ? 'wan' : 'lan';
}

function portVlanIds(p: PortStat): number[] {
  return [...new Set((p.vlanIds ?? []).filter(n => Number.isFinite(n)))].sort((a, b) => a - b);
}

/** VLANs shown in a tile before the rest is counted ("10 · 20 +2"). */
export const TILE_VLANS = 2;

/** VLAN line of a port tile: its VLAN ids, "Internet" for a WAN port without VLANs, else "–". */
export function portVlanText(p: PortStat): string {
  const ids = portVlanIds(p);
  if (ids.length > TILE_VLANS) return `${ids.slice(0, TILE_VLANS).join(' · ')} +${ids.length - TILE_VLANS}`;
  if (ids.length > 0) return ids.join(' · ');
  return portRole(p) === 'wan' ? 'Internet' : DASH;
}

/** Every VLAN of a port, for the tile's tooltip. */
export function portVlanTitle(p: PortStat): string {
  const ids = portVlanIds(p);
  return ids.length > 0 ? `VLAN ${ids.join(', ')}` : '';
}

// Interfaces that are never a socket, by name — only used for snapshots from
// backends before the "jack" flag (Wi-Fi, tunnels, bridges, loopback, VLAN
// sub-interfaces). The DSA conduit cannot be told by name alone; see isJackPort.
const NOT_A_JACK = /^(phy\d|wlan|wl\d|wds|mesh|ath|ra\d|rai\d|sta\d|radio|wg|tun|tap|gre|gretap|ip6|sit|vti|xfrm|ppp|pppoe|l2tp|ifb|veth|lo$|br-|bond|teql|dummy|docker|zt)/i;

/**
 * Is this port a socket on the device? The backend's flag decides (DSA port,
 * or ethernet that is no DSA conduit). Older snapshots without the flag: drop
 * Wi-Fi/tunnel/bridge names and VLAN sub-interfaces, and an "eth" interface
 * when the router also reports a "wan" switch port (then eth is the DSA CPU
 * port; without one, eth may well be the WAN socket and stays).
 */
export function isJackPort(p: PortStat, all: readonly PortStat[]): boolean {
  if (typeof p.jack === 'boolean') return p.jack;
  if (all.some(o => typeof o.jack === 'boolean')) return false;
  const name = p.name.trim();
  if (NOT_A_JACK.test(name) || name.includes('.') || name.includes('@')) return false;
  if (/^eth\d+$/i.test(name) && all.some(o => /^wan\d*$/i.test(o.name.trim()))) return false;
  return true;
}

/** WAN ports first, then by the number in the name (lan1, lan2 … lan10), then by name. */
export function orderPorts(ports: readonly PortStat[]): PortStat[] {
  const num = (n: string) => { const m = /(\d+)\s*$/.exec(n); return m ? Number(m[1]) : -1; };
  return ports
    .filter(p => p && typeof p.name === 'string' && p.name.trim() !== '')
    .slice()
    .sort((a, b) => {
      const ra = portRole(a) === 'wan' ? 0 : 1, rb = portRole(b) === 'wan' ? 0 : 1;
      if (ra !== rb) return ra - rb;
      const na = num(a.name), nb = num(b.name);
      if (na !== nb) return na - nb;
      return a.name.localeCompare(b.name);
    });
}

export function cardPorts(ports: readonly PortStat[] | undefined): RouterCardPort[] {
  const all = ports ?? [];
  return orderPorts(all.filter(p => p && typeof p.name === 'string' && isJackPort(p, all))).map(p => ({
    key: p.name.trim().toLowerCase(),
    label: portLabel(p.name),
    role: portRole(p),
    up: p.up === true,
    speed: p.up === true ? portSpeedText(p.speed_mbps) : DASH,
    vlan: portVlanText(p),
    vlanTitle: portVlanTitle(p),
    stat: p,
  }));
}

export function gatewayCardModel(gw: Gateway, clients: number | null): RouterCardModel {
  const backend = gw.cpuHistoryBackend ?? [];
  const cpuHistory = backend.length > 1 ? historySeries(backend, 'cpu') : (gw.cpuHistory ?? []).filter(Number.isFinite);
  return {
    id: gw.id,
    kind: 'gateway',
    name: text(gw.name),
    model: text(gw.model),
    status: gw.status,
    statusText: STATUS_TEXT[gw.status] ?? DASH,
    lan: text(gw.ip),
    wan: text(gw.wanIp),
    uptime: text(gw.uptime),
    cpu: finite(gw.cpuLoad),
    cpuHistory,
    mem: finite(gw.memUsage),
    memHistory: historySeries(backend, 'mem'),
    vlans: (gw.vlans ?? []).map(v => ({ id: v.id, state: v.status === 'up' ? 'up' : v.status === 'down' ? 'down' : 'unknown' })),
    vlansStale: gw.vlansStale === true,
    ports: cardPorts(gw.portStats),
    clients,
  };
}

/** VLANs an access point carries: on its ports, on its uplink and of its clients. */
export function apVlanIds(ap: AccessPoint): number[] {
  const ids = new Set<number>();
  for (const p of ap.portStats ?? []) for (const id of p.vlanIds ?? []) ids.add(id);
  for (const id of ap.vlanTags ?? []) ids.add(id);
  if (ap.primaryVlanId != null) ids.add(ap.primaryVlanId);
  return [...ids].filter(Number.isFinite).sort((a, b) => a - b);
}

export function apCardModel(ap: AccessPoint): RouterCardModel {
  return {
    id: ap.id,
    kind: 'ap',
    name: text(ap.name),
    model: text(ap.model),
    status: ap.status,
    statusText: STATUS_TEXT[ap.status] ?? DASH,
    lan: text(ap.ip),
    wan: DASH,      // the snapshot has no WAN address for access points
    uptime: text(ap.uptime),
    cpu: finite(ap.cpuLoad),
    cpuHistory: historySeries(ap.cpuHistoryBackend, 'cpu'),
    mem: finite(ap.memUsage),
    memHistory: historySeries(ap.cpuHistoryBackend, 'mem'),
    vlans: apVlanIds(ap).map(id => ({ id, state: 'unknown' as const })),
    vlansStale: false,
    ports: cardPorts(ap.portStats),
    clients: finite(ap.clientCount),
  };
}

/** Percent as printed on the card ("7%"), "–" when unknown. */
export function percentText(v: number | null): string {
  return v == null ? DASH : `${Math.round(v)}%`;
}

// ── Sparklines ─────────────────────────────────────────────────────────────

/** Polyline points for a sparkline in a w×h box; [] with fewer than two values. */
export function sparkPoints(values: readonly number[], w: number, h: number, max?: number): string {
  const vals = values.filter(Number.isFinite);
  if (vals.length < 2) return '';
  const top = Math.max(max ?? 0, ...vals, 1);
  const step = w / (vals.length - 1);
  return vals.map((v, i) => `${(i * step).toFixed(1)},${(h - (Math.max(0, v) / top) * (h - 1) - 0.5).toFixed(1)}`).join(' ');
}

// ── Port activity (from two polls of the byte counters) ─────────────────────

export interface CounterSample {
  at: number;
  bytes: Record<string, number>;
}

/** Total byte counter of a port, null when the router does not report one. */
export function portBytes(p: PortStat): number | null {
  const rx = finite(p.rxBytes), tx = finite(p.txBytes);
  if (rx == null && tx == null) return null;
  return (rx ?? 0) + (tx ?? 0);
}

export function counterSample(ports: readonly PortStat[] | undefined, at: number): CounterSample {
  const bytes: Record<string, number> = {};
  for (const p of ports ?? []) {
    const b = portBytes(p);
    if (b != null && typeof p.name === 'string') bytes[p.name.trim().toLowerCase()] = b;
  }
  return { at, bytes };
}

/**
 * Bytes per second per port between two samples. A port is missing when a
 * counter is missing, went backwards (router reboot) or no time passed.
 */
export function portRates(prev: CounterSample | null, cur: CounterSample): Record<string, number> {
  const out: Record<string, number> = {};
  if (!prev) return out;
  const dt = (cur.at - prev.at) / 1000;
  if (!(dt > 0)) return out;
  for (const [k, b] of Object.entries(cur.bytes)) {
    const a = prev.bytes[k];
    if (a == null || b < a) continue;
    out[k] = (b - a) / dt;
  }
  return out;
}

/** Bytes per second per port as the backend measured them between its last two polls. */
export function backendRates(ports: readonly RouterCardPort[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const p of ports) {
    const rx = finite(p.stat.rxRate), tx = finite(p.stat.txRate);
    if (rx != null || tx != null) out[p.key] = (rx ?? 0) + (tx ?? 0);
  }
  return out;
}

/**
 * How long a measured rate stays valid when the counters stop changing. The
 * panel fetches every 30 s, the router is polled every 60 s (300 s with the
 * SSH fallback), so equal counters in two snapshots are normal; after 2.5
 * change intervals without a change the LED goes quiet (150 s … 660 s, so
 * a 30 s fetch never races the 60 s poll).
 */
export function ratesStaleMs(changeIntervalMs: number): number {
  const v = Number.isFinite(changeIntervalMs) ? changeIntervalMs * 2.5 : 0;
  return Math.round(Math.min(660_000, Math.max(150_000, v)));
}

/** Below this rate (bytes/s) the activity LED stays steady. */
export const ACTIVITY_MIN_BPS = 64;

/** Link LED: lit with link, dark without. Activity LED: blinks only with measured traffic. */
export function portLeds(port: RouterCardPort, rate: number | undefined, online: boolean): { link: LedState; act: LedState } {
  if (!online || !port.up) return { link: 'off', act: 'off' };
  if (rate != null && rate >= ACTIVITY_MIN_BPS) return { link: 'on', act: 'act' };
  return { link: 'on', act: 'off' };
}

/** Blink period for a rate: faster with more traffic (0.35 s … 1.6 s). */
export function blinkSeconds(rate: number): number {
  const kbit = (rate * 8) / 1000;
  const s = 1.6 - Math.log10(Math.max(1, kbit)) * 0.25;
  return Math.round(Math.min(1.6, Math.max(0.35, s)) * 100) / 100;
}
