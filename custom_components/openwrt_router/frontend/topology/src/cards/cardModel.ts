/**
 * cardModel.ts — what the dashboard cards show (pure logic, no DOM).
 *
 * Input is the panel's own TopologyData, so a card and the panel can never
 * disagree on names, counts or problems (collectProblems is the one count).
 */

import type { DeviceRecord, KnownDevice } from '../records/recordApi';
import { knownManufacturer, recordText } from '../records/recordModel';
import type { AccessPoint, Client, Gateway, NodeStatus, PortStat, SwitchNode, TopologyData } from '../types';
import { signalQuality } from '../layout';
import { clientDisplayName } from '../utils/clientName';
import { connectionOf, internetInfo, receptionOf, type Connection, type Tone } from '../simple/simpleModel';
import { collectProblems } from '../useAlerts';
import { sharedCauses, sharedTitle } from '../sharedCause';

// ── Configuration ────────────────────────────────────────────────────────

export type CardView = 'simple' | 'expert';
export type CardDesign = 'ha' | 'owl';

export const SECTIONS = {
  search: 'Gerätesuche',
  status: 'Überblick in Zahlen',
  problems: 'Probleme',
  internet: 'Internet',
  routers: 'Router',
  weak: 'Schwacher Empfang',
  recent: 'Zuletzt verbunden',
  top: 'Meiste Daten',
  wifi: 'WLAN-Netze',
  switches: 'Switch',
  devices: 'Alle Geräte',
} as const;
export type SectionKey = keyof typeof SECTIONS;
export const DEFAULT_SECTIONS: SectionKey[] = [
  'search', 'status', 'problems', 'internet', 'routers', 'weak', 'recent', 'top', 'devices',
];

export const MINI_ITEMS = {
  internet: 'Internet',
  routers: 'Router',
  devices: 'Geräte',
  traffic: 'Datenrate',
  weak: 'Schwacher Empfang',
  problems: 'Probleme',
  search: 'Gerätesuche',
} as const;
export type MiniItem = keyof typeof MINI_ITEMS;
export const DEFAULT_MINI_ITEMS: MiniItem[] = ['internet', 'routers', 'devices', 'traffic', 'problems'];

export interface CardConfig {
  type: string;
  title?: string;
  view: CardView;
  design: CardDesign;
  /** HA device ids of the routers to show; empty = all. */
  routers: string[];
}
export interface DashboardConfig extends CardConfig { sections: SectionKey[]; rows: number }
export interface MiniConfig extends CardConfig { items: MiniItem[]; navigation_path: string }

export type Raw = Record<string, unknown>;

/** Known keys in the order given, once each; the default when the option is absent. */
function keyList<K extends string>(raw: unknown, name: string, known: Record<K, string>, fallback: K[]): K[] {
  if (raw === undefined || raw === null) return [...fallback];
  if (!Array.isArray(raw)) throw new Error(`„${name}“ muss eine Liste sein.`);
  const bad = raw.find(k => typeof k !== 'string' || !Object.keys(known).includes(k));
  if (bad !== undefined) {
    throw new Error(`„${name}“: „${String(bad)}“ gibt es nicht. Möglich: ${Object.keys(known).join(', ')}.`);
  }
  return [...new Set(raw as K[])];
}

export function common(raw: Raw): CardConfig {
  if (!raw || typeof raw !== 'object') throw new Error('Ungültige Konfiguration.');
  const { routers } = raw;
  return {
    type: String(raw.type ?? ''),
    title: typeof raw.title === 'string' && raw.title.trim() ? raw.title.trim() : undefined,
    view: raw.view === 'expert' ? 'expert' : 'simple',
    design: raw.design === 'owl' ? 'owl' : 'ha',
    routers: Array.isArray(routers) ? routers.map(String) : routers ? [String(routers)] : [],
  };
}

export function parseDashboardConfig(raw: Raw): DashboardConfig {
  const rows = Math.round(Number(raw?.rows ?? 5));
  return {
    ...common(raw),
    sections: keyList(raw.sections, 'sections', SECTIONS, DEFAULT_SECTIONS),
    rows: Number.isFinite(rows) ? Math.min(20, Math.max(1, rows)) : 5,
  };
}

export function parseMiniConfig(raw: Raw): MiniConfig {
  const path = raw?.navigation_path;
  return {
    ...common(raw),
    items: keyList(raw.items, 'items', MINI_ITEMS, DEFAULT_MINI_ITEMS),
    // Only paths inside Home Assistant ("//host" would leave it).
    navigation_path: typeof path === 'string' && /^\/(?![/\\])/.test(path) ? path : '/openwrt-topology',
  };
}

// ── Internet ─────────────────────────────────────────────────────────────

export type Level = Tone;

/** The panel's own rule (internetInfo), plus one short word for a tile. */
export function internetState(data: TopologyData): { level: Level; short: string; label: string; detail: string } {
  const { tone, label, detail } = internetInfo(data);
  const short = tone === 'ok' ? 'läuft' : tone === 'bad' ? 'weg' : tone === 'unknown' ? 'unbekannt'
    : data.gateway.pingMs === null ? 'gestört' : 'langsam';
  return { level: tone, short, label, detail };
}

// ── Routers ──────────────────────────────────────────────────────────────

/** Measured Internet rates of the last hour (bit/s), oldest first; the gaps are left out. */
export function rateHistory(data: TopologyData, key: 'down' | 'up'): number[] {
  return (data.gateway.cpuHistoryBackend ?? [])
    .map(p => p[key])
    .filter((v): v is number => typeof v === 'number' && Number.isFinite(v) && v >= 0);
}

export interface RouterRow {
  id: string;
  entryId?: string;
  name: string;
  model: string;
  ip: string;
  main: boolean;
  status: NodeStatus;
  devices: number;
  uptime: string;
  firmware?: string;
  cpu?: number;
  ram?: number;
  cpuHistory: number[];
  ports: PortStat[];
  /** "Kabel an …"; absent for the main router and where nobody has measured the way (`uplinkGuess`). */
  uplink?: string;
  uplinkSignal?: number;
}

const ports = (list?: PortStat[]): PortStat[] => (list ?? []).filter(p => p.jack !== false);

/** Said instead of a cable or a router nobody has measured. */
export const UPLINK_UNKNOWN = 'Verbindungsweg unbekannt';

export function routerRows(data: TopologyData, entryIds: ReadonlySet<string> | null = null): RouterRow[] {
  if (data.noRouters) return [];
  const names = new Map<string, string>([
    [data.gateway.id, data.gateway.name],
    ...data.accessPoints.map(a => [a.id, a.name] as [string, string]),
    ...data.switchNodes.map(s => [s.id, s.label] as [string, string]),
  ]);
  const base = (r: Gateway | AccessPoint): RouterRow => ({
    id: r.id, entryId: r.entryId, name: r.name, model: r.model, ip: r.ip, main: false, status: r.status,
    devices: data.clients.filter(c => c.apId === r.id && !c.stale).length,
    uptime: r.uptime ?? '', firmware: r.firmwareVersion, cpu: r.cpuLoad, ram: r.memUsage,
    cpuHistory: (r.cpuHistoryBackend ?? []).map(p => p.cpu), ports: ports(r.portStats),
  });
  const rows = [
    { ...base(data.gateway), main: true },
    ...data.accessPoints.map((ap): RouterRow => {
      const wireless = ap.uplinkType === 'repeater' || ap.uplinkType === 'mesh';
      return {
        ...base(ap),
        uplink: ap.uplinkGuess ? undefined : `${wireless ? 'WLAN' : 'Kabel'} an ${names.get(ap.uplinkTo) ?? 'unbekannt'}`,
        uplinkSignal: wireless && ap.backhaulSignalKnown ? ap.backhaulSignal : undefined,
      };
    }),
  ];
  return entryIds ? rows.filter(r => r.entryId !== undefined && entryIds.has(r.entryId)) : rows;
}

// ── Devices ──────────────────────────────────────────────────────────────

export interface DeviceRow {
  id: string;
  kind: 'device' | 'router' | 'away';
  name: string;
  hostname: string;
  ip: string;
  mac: string;
  manufacturer: string;
  routerId: string;
  where: string;
  link: Connection;
  band: string;
  signal?: number;
  status: NodeStatus;
  stale: boolean;
  /** Seconds since it connected. */
  since?: number;
  bytes?: number;
  vlan?: number;
  webUrl?: string;
  record?: DeviceRecord;
  /** Away devices: when a router last saw it (ms); missing while unknown. */
  lastSeen?: number;
}

export function deviceRows(data: TopologyData): DeviceRow[] {
  const names = new Map([[data.gateway.id, data.gateway.name], ...data.accessPoints.map(a => [a.id, a.name] as const)]);
  return data.clients.map((c: Client): DeviceRow => {
    const link = connectionOf(c);
    const known = c.rxBytes != null || c.txBytes != null;
    return {
      id: c.id, kind: 'device', name: c.name, hostname: c.hostname, ip: c.ip, mac: c.mac,
      manufacturer: c.manufacturer ?? '', routerId: c.apId, where: names.get(c.apId) ?? 'unbekannt',
      link, band: link === 'wlan' ? c.band : '',
      // Only a real, current reading: the adapter fills a missing one with -65.
      signal: receptionOf(c) === null ? undefined : c.signal,
      status: c.status, stale: c.stale === true, since: c.connectedSince,
      bytes: known ? (c.rxBytes ?? 0) + (c.txBytes ?? 0) : undefined,
      vlan: c.vlanId, webUrl: c.webUrl, record: c.record,
    };
  });
}

/** Words of the panel's simple view (borders: signalQuality). */
const SIGNAL: Record<ReturnType<typeof signalQuality>, { word: string; level: Level; bars: number }> = {
  excellent: { word: 'gut', level: 'ok', bars: 4 },
  good: { word: 'gut', level: 'ok', bars: 3 },
  fair: { word: 'mittel', level: 'warn', bars: 2 },
  poor: { word: 'schwach', level: 'bad', bars: 1 },
};
export const signalWord = (dbm: number) => SIGNAL[signalQuality(dbm)];
export const isWeak = (d: DeviceRow): boolean => d.signal !== undefined && signalQuality(d.signal) === 'poor';

export const weakDevices = (rows: DeviceRow[]): DeviceRow[] =>
  rows.filter(isWeak).sort((a, b) => (a.signal ?? 0) - (b.signal ?? 0));
export const recentDevices = (rows: DeviceRow[]): DeviceRow[] =>
  rows.filter(d => d.since !== undefined && !d.stale).sort((a, b) => a.since! - b.since!);
export const topDevices = (rows: DeviceRow[]): DeviceRow[] =>
  rows.filter(d => (d.bytes ?? 0) > 0).sort((a, b) => b.bytes! - a.bytes!);

interface HassState { state?: string; attributes?: Record<string, unknown> }
export interface HassRegistries {
  states?: Record<string, HassState | undefined>;
  entities?: Record<string, { platform?: string; device_id?: string | null } | undefined>;
  devices?: Record<string, { config_entries?: string[]; name?: string | null; name_by_user?: string | null } | undefined>;
}

/** MAC in lower case -> what the device list of the backend knows. */
export type KnownMap = ReadonlyMap<string, KnownDevice>;

/**
 * This integration's device trackers that are away. Their display name starts
 * with the router they belong to ("Flur Handy"), which says nothing here.
 * `known` adds the names given by the user, the last address and the record.
 */
export function awayDevices(hass: HassRegistries | null, present: DeviceRow[], known: KnownMap = new Map()): DeviceRow[] {
  const here = new Set(present.map(d => d.mac.toLowerCase()));
  const text = (v: unknown): string => (typeof v === 'string' ? v : '');
  const rows: DeviceRow[] = [];
  for (const [id, entity] of Object.entries(hass?.entities ?? {})) {
    if (entity?.platform !== 'openwrt_router' || !id.startsWith('device_tracker.')) continue;
    const st = hass?.states?.[id];
    const mac = text(st?.attributes?.mac);
    if (st?.state !== 'not_home' || !mac || here.has(mac.toLowerCase())) continue;
    here.add(mac.toLowerCase());
    const k = known.get(mac.toLowerCase());
    const router = hass?.devices?.[entity.device_id ?? ''];
    const prefix = `${router?.name_by_user || router?.name || ''} `;
    const full = text(st.attributes?.friendly_name);
    const manufacturer = (k && knownManufacturer(k)) ?? text(st.attributes?.vendor);
    // `last_changed` is no answer: a restart of Home Assistant sets it anew.
    const seen = Date.parse(text(st.attributes?.last_seen));
    rows.push({
      id: `away:${mac}`, kind: 'away', name: clientDisplayName({
        mac, manufacturer, haName: k?.ha_name ?? undefined, randomMac: k?.random_mac,
        hostname: k?.hostname ?? (prefix.length > 1 && full.startsWith(prefix) ? full.slice(prefix.length) : full),
      }),
      hostname: k?.hostname ?? '', ip: k?.ip ?? '', mac,
      manufacturer, routerId: '', where: '', link: 'unknown', band: '', status: 'offline', stale: false,
      record: k?.record ?? undefined, lastSeen: Number.isFinite(seen) ? seen : undefined,
    });
  }
  return rows;
}

// ── Order ────────────────────────────────────────────────────────────────

export type DeviceShow = 'online' | 'offline' | 'all';
export type DeviceSort = 'name' | 'recent' | 'router' | 'signal';

/** Absent devices have no router and no reception. */
export const sortsFor = (show: DeviceShow): DeviceSort[] =>
  show === 'offline' ? ['recent', 'name'] : ['name', 'recent', 'router', 'signal'];

/** The user's choice if it fits the list, else its natural order. */
export const effectiveSort = (show: DeviceShow, chosen: DeviceSort | null): DeviceSort =>
  chosen && sortsFor(show).includes(chosen) ? chosen : sortsFor(show)[0];

/** A copy in order. Present devices always come before absent ones, unknown values last. */
export function sortDevices(rows: DeviceRow[], sort: DeviceSort): DeviceRow[] {
  const last = Number.POSITIVE_INFINITY;
  const byName = (a: DeviceRow, b: DeviceRow): number => a.name.localeCompare(b.name, 'de', { numeric: true });
  // Smaller = earlier: the newest connection, the last one to leave, the weakest signal.
  const value = (d: DeviceRow): number =>
    sort === 'signal' ? d.signal ?? last
      : sort !== 'recent' ? 0
      : d.kind === 'away' ? (d.lastSeen === undefined ? last : -d.lastSeen)
      : d.stale ? last : d.since ?? last;
  const compare = (a: number, b: number): number => (a === b ? 0 : a < b ? -1 : 1);
  return [...rows].sort((a, b) =>
    Number(a.kind === 'away') - Number(b.kind === 'away')
    || compare(value(a), value(b))
    || (sort === 'router' ? a.where.localeCompare(b.where, 'de', { numeric: true }) : 0)
    || byName(a, b));
}

/** The remembered order of the device lists, per browser. */
export const LIST_KEY = 'openwrt-cards-devices';
export interface ListChoice { show: DeviceShow; sort: DeviceSort | null }
type ChoiceStore = Pick<Storage, 'getItem' | 'setItem'>;
const browserStore = (): ChoiceStore | null => {
  try { return typeof localStorage !== 'undefined' ? localStorage : null; } catch { return null; }
};

export function loadListChoice(store: ChoiceStore | null = browserStore()): ListChoice {
  let raw: Partial<ListChoice> | null = null;
  try { raw = JSON.parse(store?.getItem(LIST_KEY) ?? 'null'); } catch { /* the default */ }
  return {
    show: raw?.show === 'offline' || raw?.show === 'all' ? raw.show : 'online',
    sort: sortsFor('all').find(s => s === raw?.sort) ?? null,
  };
}

export function saveListChoice(choice: ListChoice, store: ChoiceStore | null = browserStore()): void {
  try { store?.setItem(LIST_KEY, JSON.stringify(choice)); } catch { /* nothing remembered */ }
}

export const routerAsDevice = (r: RouterRow): DeviceRow => ({
  id: r.id, kind: 'router', name: r.name, hostname: '', ip: r.ip, mac: '', manufacturer: r.model, routerId: r.id,
  where: r.main ? 'Hauptrouter' : r.uplink ?? UPLINK_UNKNOWN, link: 'unknown', band: '', status: r.status, stale: false,
});

/** Entry ids behind the configured HA devices; null = no filter. */
export function configuredEntries(hass: HassRegistries | null, deviceIds: string[]): Set<string> | null {
  if (!deviceIds.length) return null;
  return new Set(deviceIds.flatMap(id => hass?.devices?.[id]?.config_entries ?? []));
}

// ── Search ───────────────────────────────────────────────────────────────

const fold = (s: string): string =>
  s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ß/g, 'ss');

/**
 * Hex digits of a (partial) MAC address in any common spelling
 * ("AA:BB", "aa-bb", "aabb.cc", "aabbcc"); null when the text is no MAC.
 * Without separators at least four digits are needed: "fe" is a name.
 */
export function macQuery(query: string): string | null {
  const q = query.trim();
  if (!/^[0-9a-f][0-9a-f:.\- ]*$/i.test(q) || /^\d{1,3}(\.\d{0,3}){1,3}$/.test(q)) return null;
  const hex = q.replace(/[^0-9a-f]/gi, '').toLowerCase();
  return hex.length >= (/[:-]/.test(q) ? 2 : 4) ? hex : null;
}

/** Name, MAC, IP, manufacturer or router; every word must match. Best matches first. */
export function searchDevices(rows: DeviceRow[], query: string): DeviceRow[] {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const mac = macQuery(query);
  const scored: Array<{ row: DeviceRow; score: number }> = [];
  for (const row of rows) {
    const name = fold(row.name);
    const text = [name, fold(row.hostname), row.ip, fold(row.manufacturer), fold(row.where), row.mac.toLowerCase(), fold(recordText(row.record))].join('\n');
    const macHit = mac !== null && row.mac.replace(/[^0-9a-f]/gi, '').toLowerCase().includes(mac);
    if (!macHit && !words.every(w => text.includes(w))) continue;
    const score = (name.startsWith(words[0]) || row.ip === words[0] ? 0 : name.includes(words[0]) || macHit ? 1 : 2)
      + (row.kind === 'away' ? 10 : 0);
    scored.push({ row, score });
  }
  return scored
    .sort((a, b) => a.score - b.score || a.row.name.localeCompare(b.row.name, 'de'))
    .map(s => s.row);
}

// ── Problems ─────────────────────────────────────────────────────────────

export interface ProblemRow {
  id: string; level: 'warn' | 'bad'; name: string; text: string; expert: string; nodeId: string;
  /** One spot behind several routers: their rows, shown folded below this one. */
  behind?: ProblemRow[];
}

/** Everyday words for the panel's rule texts; the original stays for experts. */
function plainProblem(id: string, message: string): string {
  if (id === 'gw-wan-offline') return 'Home Assistant erreicht den Hauptrouter gerade nicht';
  if (id === 'gw-cpu-high') return 'Der Router ist stark ausgelastet';
  if (id === 'gw-ram-high') return 'Der Arbeitsspeicher ist fast voll';
  if (id === 'gw-ping-null') return 'Das Internet antwortet nicht';
  if (id === 'gw-ping-high') return 'Das Internet reagiert langsam';
  if (id === 'gw-wan-traffic-high') return 'Der Anschluss des Hauptrouters ist fast voll ausgelastet';
  if (id.startsWith('ap-offline-')) return 'Der Router antwortet nicht';
  if (id.startsWith('ap-overloaded-')) return 'Viele Geräte an diesem Router';
  if (id.startsWith('ap-backhaul-poor-')) return 'Schwache Funkverbindung zum nächsten Router';
  return message;
}

/** One row per problem: exactly the rows the panel's tab "Alarme" counts. */
export function problemRows(data: TopologyData): ProblemRow[] {
  const p = collectProblems(data);
  const rules = [...p.critical, ...p.warning].map((a): ProblemRow => ({
    id: a.id, level: a.severity === 'critical' ? 'bad' : 'warn', name: a.nodeName,
    text: a.variant === 'traffic' ? 'Der Test ins Internet bekommt keine Antwort, Daten fließen aber' : plainProblem(a.id, a.message),
    expert: a.message, nodeId: a.nodeId,
  }));
  const state = (n: { id: string; name: string; status: NodeStatus }, text: string, expert: string): ProblemRow => ({
    id: `status-${n.id}`, level: n.status === 'offline' ? 'bad' : 'warn', name: n.name, text, expert, nodeId: n.id,
  });
  const router = (n: Gateway | AccessPoint) => n.status === 'offline'
    ? state(n, 'Der Router antwortet nicht', 'Router offline')
    : state(n, 'Der Router meldet eine Warnung', 'Status: Warnung');
  const rows = [
    ...rules,
    ...(p.statusGateway ? [router(p.statusGateway)] : []),
    ...p.statusAPs.map(router),
    ...p.statusClients.map(c => state(c, 'Gerät ist nicht erreichbar', 'Gerät offline')),
  ];
  return rows.sort((a, b) => Number(b.level === 'bad') - Number(a.level === 'bad'));
}

/**
 * The rows for a list: routers that do not answer behind one spot stand
 * folded below the row of that spot (sharedCause.ts). `problemRows` stays
 * the count; nothing is dropped here.
 */
export function foldedProblemRows(data: TopologyData, rows: ProblemRow[] = problemRows(data)): ProblemRow[] {
  const down = (r: ProblemRow) => r.id.startsWith('ap-offline-') || r.id === 'gw-wan-offline' || (r.id === `status-${r.nodeId}` && r.level === 'bad');
  let out = rows;
  for (const cause of sharedCauses(data)) {
    const ids = new Set(cause.behind.map(b => b.id));
    const behind = out.filter(r => ids.has(r.nodeId) && down(r));
    if (!behind.length) continue;
    const own = out.find(r => r.nodeId === cause.id && down(r));
    const head: ProblemRow = {
      ...(own ?? { id: `shared-${cause.id}`, level: 'bad' as const, name: cause.name, nodeId: cause.id, expert: '' }),
      text: sharedTitle(cause),
      expert: own ? `${own.expert} · ${behind.length} dahinter` : `${behind.length} Router dahinter offline`,
      behind,
    };
    const at = out.indexOf(own ?? behind[0]);
    out = out.filter(r => r !== own && !behind.includes(r));
    out.splice(Math.min(at, out.length), 0, head);
  }
  return out;
}

// ── Wi-Fi networks and switches ──────────────────────────────────────────

export interface WifiRow {
  ssid: string; bands: string[];
  /** Channels in use now: only from routers that answer and send this network. */
  channels: string[];
  /** Routers that answer and send this network. */
  routers: number;
  /** Routers that do not answer and sent it at their last poll: nobody knows whether they still do. */
  silent: number;
  /** Every router that reports the network says it is switched off. */
  off: boolean;
}

/**
 * One row per network name. A network a router reports as switched off is no
 * sending router and its channel is no channel in use; the readings of a
 * router that does not answer are old (docs/status-claims.md).
 */
export function wifiRows(data: TopologyData): WifiRow[] {
  const map = new Map<string, { bands: Set<string>; channels: Set<string>; routers: Set<string>; silent: Set<string> }>();
  for (const r of [data.gateway, ...data.accessPoints]) {
    const answers = r.status !== 'offline';
    for (const s of r.ssids ?? []) {
      const row = map.get(s.ssid) ?? { bands: new Set(), channels: new Set(), routers: new Set(), silent: new Set() };
      map.set(s.ssid, row);
      if (s.off) continue;
      if (s.band) row.bands.add(s.band);
      if (answers && s.channel) row.channels.add(String(s.channel));
      (answers ? row.routers : row.silent).add(r.id);
    }
  }
  return [...map].map(([ssid, r]) => ({
    ssid, bands: [...r.bands].sort(), channels: [...r.channels].sort((a, b) => +a - +b),
    routers: r.routers.size, silent: r.silent.size, off: r.routers.size + r.silent.size === 0,
  })).sort((a, b) => b.routers - a.routers || b.silent - a.silent || a.ssid.localeCompare(b.ssid, 'de'));
}

/** The line under the network name: who sends it now, who does not answer, or that it is off. */
export function wifiRowText(w: WifiRow): string {
  if (w.off) return 'ausgeschaltet';
  const sending = w.routers === 0 ? '' : w.routers === 1 ? '1 Router' : `${w.routers} Router`;
  const silent = w.silent === 0 ? '' : sending
    ? (w.silent === 1 ? '1 antwortet nicht' : `${w.silent} antworten nicht`)
    : (w.silent === 1 ? 'Router antwortet nicht' : `${w.silent} Router antworten nicht`);
  return [sending, silent, w.bands.join(' + ')].filter(Boolean).join(' · ');
}

export const managedSwitches = (data: TopologyData): SwitchNode[] => data.switchNodes.filter(s => s.managed);

// ── Words ────────────────────────────────────────────────────────────────

/** "gerade eben", "vor 5 Min.", "vor 3 Std.", "vor 2 Tagen". */
export function ago(seconds: number): string {
  if (seconds < 60) return 'gerade eben';
  if (seconds < 3600) return `vor ${Math.floor(seconds / 60)} Min.`;
  if (seconds < 86400) return `vor ${Math.floor(seconds / 3600)} Std.`;
  const days = Math.floor(seconds / 86400);
  return `vor ${days} ${days === 1 ? 'Tag' : 'Tagen'}`;
}
