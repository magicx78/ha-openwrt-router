/**
 * simpleModel.ts — the snapshot in plain words, for the view "Einfach".
 *
 * Pure logic, no React. The problems are exactly those of collectProblems
 * (same total as the expert view), only grouped by kind and reworded with a
 * hint what to do. Nothing is claimed that the data does not say: unknown
 * stays "unbekannt".
 */

import { recordText } from '../records/recordModel';
import type { Client, TopologyData } from '../types';
import { SHARED_ADVICE, sharedCauses, sharedTitle, type SharedCause } from '../sharedCause';
import { GATEWAY_UNCHECKED, WAN_FLOW_MIN_BPS, internetAnswers, type Alert, type Problems } from '../useAlerts';
import { signalQuality } from '../layout';

export type Tone = 'ok' | 'warn' | 'bad' | 'unknown';

// ── Internet ─────────────────────────────────────────────────────────────

export interface InternetInfo { tone: Tone; label: string; detail: string }

const PING_SLOW_MS = 100; // same limit as rule 3 in useAlerts.ts

export function internetInfo(data: TopologyData): InternetInfo {
  const gw = data.gateway;
  if (data.noRouters) {
    return { tone: 'unknown', label: 'Unbekannt', detail: 'Gerade antwortet kein Router.' };
  }
  const answered = internetAnswers(gw);
  if (gw.status === 'offline') {
    // The poll failed: that says nothing about the line. Only a test of this
    // very moment (measured in Home Assistant, api.ts drops old ones) counts.
    if (answered) {
      return { tone: 'ok', label: 'Internet läuft', detail: 'Home Assistant bekommt Antwort aus dem Internet, erreicht aber den Hauptrouter gerade nicht.' };
    }
    if (gw.pingMs === null) {
      return { tone: 'warn', label: 'Antwortet nicht', detail: 'Home Assistant erreicht weder den Hauptrouter noch das Internet.' };
    }
    return { tone: 'unknown', label: 'Ungeprüft', detail: GATEWAY_UNCHECKED };
  }
  // An answer from the Internet beats the WAN flag (it can come over another interface).
  if (gw.wanConnected === false && gw.pingMs === undefined) {
    return { tone: 'unknown', label: 'Unbekannt', detail: 'Der Hauptrouter meldet keine Verbindung. Der Test ins Internet läuft noch.' };
  }
  if (gw.wanConnected === false && !answered) {
    return { tone: 'bad', label: 'Kein Internet', detail: 'Der Hauptrouter hat keine Verbindung zum Anbieter.' };
  }
  if (gw.pingMs === null) {
    const bps = Math.max(gw.wanTraffic?.downstream_bps ?? 0, gw.wanTraffic?.upstream_bps ?? 0);
    return bps >= WAN_FLOW_MIN_BPS
      ? { tone: 'warn', label: 'Test ohne Antwort', detail: 'Der Test ins Internet blieb ohne Antwort, über die Leitung fließen aber Daten.' }
      : { tone: 'warn', label: 'Antwortet nicht', detail: 'Der Test ins Internet blieb ohne Antwort.' };
  }
  if (gw.pingMs != null && gw.pingMs > PING_SLOW_MS) {
    return { tone: 'warn', label: 'Reagiert langsam', detail: 'Webseiten und Videoanrufe können haken.' };
  }
  if (answered) {
    return { tone: 'ok', label: 'Internet läuft', detail: 'Die Verbindung steht.' };
  }
  // The router has a connection to the provider, the test is still to come:
  // a line is no proof that the Internet answers.
  if (gw.wanConnected === true) {
    return { tone: 'unknown', label: 'Wird geprüft', detail: 'Der Hauptrouter meldet eine Verbindung. Der Test ins Internet läuft noch.' };
  }
  return { tone: 'unknown', label: 'Unbekannt', detail: 'Es gibt noch keine Messung.' };
}

// ── Wi-Fi ────────────────────────────────────────────────────────────────

/**
 * "Geht mein WLAN?": which routers have a network for devices switched on.
 * A router that does not answer takes its Wi-Fi along as far as anybody knows
 * (`warn`); routers without any reading are left out.
 */
export function wifiInfo(data: TopologyData): { tone: Tone; label: string; known: boolean } {
  const unknown = { tone: 'unknown', label: 'Unbekannt', known: false } as const;
  if (data.noRouters) return unknown;
  const routers = [data.gateway, ...data.accessPoints];
  const withWifi = routers.filter(r => (r.ssids ?? []).length > 0);
  const offers = withWifi.filter(r => (r.ssids ?? []).some(s => !s.off));
  const on = offers.filter(r => r.status !== 'offline').length;
  if (on > 0) {
    return on === offers.length
      ? { tone: 'ok', label: 'WLAN läuft', known: true }
      : { tone: 'warn', label: `An ${on} von ${offers.length} Routern`, known: true };
  }
  // Nobody sends: only "switched off" when every router that answers says so.
  const answering = routers.filter(r => r.status !== 'offline');
  return offers.length === 0 && answering.length > 0 && answering.every(r => withWifi.includes(r))
    ? { tone: 'unknown', label: 'Ausgeschaltet', known: true }
    : unknown;
}

// ── Devices ──────────────────────────────────────────────────────────────

export type Connection = 'wlan' | 'kabel' | 'unknown';
export type Reception = string; // the word shown: 'gut', 'mittel' or 'schwach' (English panel: good, fair, weak)

export function connectionOf(c: Client): Connection {
  if (c.connectionType === 'wireless') return 'wlan';
  if (c.connectionType === 'wired' || c.connectionType === 'router_uplink') return 'kabel';
  if (c.isWifiClient === true || (c.isWifiClient === undefined && c.band)) return 'wlan';
  return 'unknown';
}

export const CONNECTION_LABEL: Record<Connection, string> = {
  wlan: 'WLAN', kabel: 'Kabel', unknown: 'Verbindung unbekannt',
};

/**
 * What is known about a device right now. `confirmed`: its router names it in
 * the current poll. `lastSeen`: the router does not answer, the record is its
 * last word. Whether the device is still there, nobody knows; it is neither
 * counted as connected nor reported as gone.
 */
export type Presence = 'confirmed' | 'lastSeen';

export const presenceOf = (c: Client): Presence => (c.stale ? 'lastSeen' : 'confirmed');

export const PRESENCE_LABEL: Record<Presence, string> = {
  confirmed: 'verbunden', lastSeen: 'zuletzt gesehen, Router antwortet nicht',
};

/** `known` false: no router answers, so nobody can count. */
export function deviceCounts(data: TopologyData): { confirmed: number; lastSeen: number; known: boolean } {
  const lastSeen = data.clients.filter(c => c.stale).length;
  return { confirmed: data.clients.length - lastSeen, lastSeen, known: !data.noRouters };
}

export function devicesLabel(data: TopologyData): string {
  const n = deviceCounts(data);
  if (!n.known) return 'Unbekannt';
  return n.lastSeen > 0 ? `${n.confirmed} verbunden, ${n.lastSeen} zuletzt gesehen` : `${n.confirmed} verbunden`;
}

/**
 * How old the list of connected devices is: the oldest poll of a router that
 * answers, against the time of the snapshot (both from Home Assistant's clock,
 * never the browser's). null when that is not known; then nothing is claimed.
 */
export function listAge(data: Pick<TopologyData, 'devicesAsOf' | 'timestamp' | 'noRouters'>): string | null {
  if (data.noRouters || !data.devicesAsOf) return null;
  const seconds = (new Date(data.timestamp).getTime() - new Date(data.devicesAsOf).getTime()) / 1000;
  if (!Number.isFinite(seconds) || seconds < -5) return null;
  const rest = 'Wer seitdem kurz weg war, steht trotzdem hier.';
  if (seconds < 90) return `Die Router wurden vor weniger als zwei Minuten gefragt. ${rest}`;
  return `Die Router wurden vor ${Math.round(seconds / 60)} Minuten gefragt. ${rest}`;
}

/** "dreimal kurz weg": short losses the list itself cannot show; null = none counted. */
export function dropsLabel(client: Pick<Client, 'recentDrops'>): string | null {
  const n = client.recentDrops?.count ?? 0;
  if (n <= 0) return null;
  return n === 1 ? 'einmal kurz weg' : `${n}-mal kurz weg`;
}

/** Reception in three steps; null for cable, old data and when the router sent no value. */
export function receptionOf(c: Client): Reception | null {
  if (connectionOf(c) !== 'wlan' || c.signalKnown === false || c.stale) return null;
  const q = signalQuality(c.signal);
  return q === 'excellent' || q === 'good' ? 'gut' : q === 'fair' ? 'mittel' : 'schwach';
}

const hexOnly = (s: string): string => s.replace(/[\s:.-]/g, '').toLowerCase();

/** Search by name, IP, manufacturer, record or MAC (with ":", "-", "." or nothing between). */
export function matchesDevice(c: Client, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  if ([c.name, c.hostname, c.ip, c.mac, c.manufacturer ?? '', recordText(c.record)].some(v => v.toLowerCase().includes(q))) return true;
  const hex = hexOnly(q);
  return hex.length >= 4 && /^[0-9a-f]+$/.test(hex) && hexOnly(c.mac).includes(hex);
}

export function findDevices(clients: readonly Client[], query: string): Client[] {
  return clients
    .filter(c => matchesDevice(c, query))
    // confirmed devices first, old records stay findable below them
    .sort((a, b) => Number(!!a.stale) - Number(!!b.stale) || a.name.localeCompare(b.name, 'de', { sensitivity: 'base', numeric: true }));
}

// ── Routers ──────────────────────────────────────────────────────────────

export interface RouterInfo {
  id: string; name: string; main: boolean; tone: Tone; label: string;
  /** Devices confirmed in the current poll. */
  devices: number;
  /** Devices from the router's last answer while it does not answer. */
  lastSeen: number;
}

export function routerList(data: TopologyData): RouterInfo[] {
  if (data.noRouters) return [];
  return [data.gateway, ...data.accessPoints].map((r, i) => ({
    id: r.id,
    name: r.name,
    main: i === 0,
    tone: r.status === 'offline' ? 'bad' : r.status === 'warning' ? 'warn' : 'ok',
    label: r.status === 'offline' ? 'antwortet nicht' : r.status === 'warning' ? 'läuft mit Einschränkung' : 'läuft',
    devices: data.clients.filter(c => c.apId === r.id && !c.stale).length,
    lastSeen: data.clients.filter(c => c.apId === r.id && c.stale).length,
  }));
}

// ── Problems in plain words ──────────────────────────────────────────────

export interface PlainProblem {
  key: string;
  tone: 'warn' | 'bad';
  title: string;
  /** What to do, one or two short sentences. */
  advice: string;
  /** Names of the devices or routers concerned. */
  names: string[];
  /** How many of the counted problems this entry stands for. */
  count: number;
  /** One spot behind several problems: the single messages, shown folded. */
  folded?: string[];
}

interface Kind {
  title: (n: number) => string;
  advice: string;
  /** Passes by itself or is no fault: nobody has to do anything. */
  waits?: true;
}

const KINDS: Record<string, Kind> = {
  gatewayDown: {
    title: () => 'Der Hauptrouter antwortet nicht',
    advice: 'Ob das Internet geht, ist damit nicht gesagt. Tippe zuerst oben auf „Mein Internet geht nicht“: Das prüft, ohne etwas zu ändern. Läuft gerade ein Router-Update, warte 10 Minuten und trenne den Router nicht vom Strom. Sonst prüfe, ob er Strom hat und seine Lampen leuchten.',
  },
  noAnswer: {
    title: () => 'Das Internet antwortet nicht',
    advice: 'Warte ein paar Minuten. Bleibt es so, starte zuerst das Modem und dann den Hauptrouter neu. Sonst hilft dein Anbieter.',
  },
  answerless: {
    title: () => 'Der Test ins Internet bekommt keine Antwort',
    advice: 'Über die Leitung fließen aber Daten. Vermutlich ist nur die Testadresse nicht erreichbar. Geht bei dir eine Webseite auf, musst du nichts tun.',
    waits: true,
  },
  slow: {
    title: () => 'Das Internet reagiert langsam',
    advice: 'Oft läuft gerade ein großer Download oder ein Update. Meist gibt sich das von selbst.',
    waits: true,
  },
  busyLine: {
    title: () => 'Der Anschluss des Hauptrouters ist fast voll ausgelastet',
    advice: 'Ein Gerät lädt gerade sehr viel. Das ist kein Defekt.',
    waits: true,
  },
  busyRouter: {
    title: () => 'Der Hauptrouter ist stark ausgelastet',
    advice: 'Meist geht das von selbst vorbei. Hält es an, sage dem Administrator Bescheid.',
    waits: true,
  },
  routerDown: {
    title: n => (n === 1 ? 'Ein Router antwortet nicht' : `${n} Router antworten nicht`),
    advice: 'Prüfe Strom und Kabel. Geräte in der Nähe haben so lange vielleicht schlechteres oder kein WLAN.',
  },
  routerWarn: {
    title: n => (n === 1 ? 'Ein Router läuft mit Einschränkung' : `${n} Router laufen mit Einschränkung`),
    advice: 'Du musst nichts tun. Hält es an, sage dem Administrator Bescheid.',
    waits: true,
  },
  crowded: {
    title: n => (n === 1 ? 'An einem Router hängen viele Geräte' : `An ${n} Routern hängen viele Geräte`),
    advice: 'Die Anzahl allein ist kein Problem. Ist das WLAN dort langsam, geht es näher an einem anderen Router oft schneller.',
    waits: true,
  },
  weakLink: {
    title: n => (n === 1 ? 'Ein Router ist nur schwach verbunden' : `${n} Router sind nur schwach verbunden`),
    advice: 'Stelle ihn näher an den nächsten Router oder schließe ihn mit einem Kabel an.',
  },
  reception: {
    title: n => (n === 1 ? 'Ein Gerät hat keinen guten Empfang' : `${n} Geräte haben keinen guten Empfang`),
    advice: 'Stelle das Gerät näher an einen Router. Dicke Wände und Metall schwächen das WLAN. Läuft alles, musst du nichts tun.',
    waits: true,
  },
  deviceDown: {
    title: n => (n === 1 ? 'Ein Gerät ist nicht erreichbar' : `${n} Geräte sind nicht erreichbar`),
    advice: 'Prüfe, ob es eingeschaltet ist.',
  },
  other: {
    title: n => (n === 1 ? 'Ein weiterer Hinweis' : `${n} weitere Hinweise`),
    advice: 'Einzelheiten stehen in der Ansicht „Experte“ unter „Alarme“.',
  },
};

/** Rule id of useAlerts.ts → kind; ids with a node behind them match by prefix. */
const RULES: ReadonlyArray<readonly [string, keyof typeof KINDS]> = [
  ['gw-wan-offline', 'gatewayDown'],
  ['gw-ping-null', 'noAnswer'],
  ['gw-ping-high', 'slow'],
  ['gw-wan-traffic-high', 'busyLine'],
  ['gw-cpu-high', 'busyRouter'],
  ['gw-ram-high', 'busyRouter'],
  ['ap-offline-', 'routerDown'],
  ['ap-overloaded-', 'crowded'],
  ['ap-backhaul-poor-', 'weakLink'],
  ['client-signal-poor-', 'reception'],
];

export function kindOfAlert(alert: Pick<Alert, 'id' | 'variant'>): string {
  if (alert.id === 'gw-ping-null' && alert.variant === 'traffic') return 'answerless';
  return RULES.find(([id]) => alert.id === id || (id.endsWith('-') && alert.id.startsWith(id)))?.[1] ?? 'other';
}

/**
 * The counted problems, grouped by kind; the counts add up to `problems.total`.
 * Reception comes as an uncounted hint. With `data`, routers that do not
 * answer behind one spot become one entry naming that spot (sharedCause.ts);
 * the single messages stay in it, folded.
 */
export function plainProblems(problems: Problems, data?: TopologyData): PlainProblem[] {
  const spotOf = new Map<string, SharedCause>();
  for (const cause of data ? sharedCauses(data) : []) {
    spotOf.set(cause.id, cause);
    for (const r of cause.behind) spotOf.set(r.id, cause);
  }
  const groups = new Map<string, PlainProblem>();
  const add = (kind: string, name: string, bad: boolean, nodeId?: string) => {
    const cause = kind === 'routerDown' || kind === 'gatewayDown' ? spotOf.get(nodeId ?? '') : undefined;
    const key = cause ? `shared-${cause.id}` : kind;
    const g = groups.get(key) ?? (cause
      ? { key, tone: 'warn', title: sharedTitle(cause), advice: SHARED_ADVICE, names: [], count: 0, folded: [] }
      : { key, tone: 'warn', title: '', advice: KINDS[kind].advice, names: [], count: 0 });
    g.count += 1;
    if (bad) g.tone = 'bad';
    if (cause) {
      const line = `${name}: antwortet nicht`;
      if (!g.folded!.includes(line)) g.folded!.push(line);
      if (nodeId !== cause.id && !g.names.includes(name)) g.names.push(name);
    } else if (!g.names.includes(name)) g.names.push(name);
    groups.set(key, g);
  };
  for (const a of [...problems.critical, ...problems.warning]) add(kindOfAlert(a), a.nodeName, a.severity === 'critical', a.nodeId);
  if (problems.statusGateway) {
    const off = problems.statusGateway.status === 'offline';
    add(off ? 'gatewayDown' : 'routerWarn', problems.statusGateway.name, off, problems.statusGateway.id);
  }
  for (const ap of problems.statusAPs) add(ap.status === 'offline' ? 'routerDown' : 'routerWarn', ap.name, ap.status === 'offline', ap.id);
  for (const c of problems.statusClients) add('deviceDown', c.name, true);
  for (const a of problems.hints) if (kindOfAlert(a) === 'reception') add('reception', a.nodeName, false);
  for (const c of problems.hintClients) add('reception', c.name, false);

  return [...groups.values()]
    .map(g => ({ ...g, title: g.title || KINDS[g.key].title(g.count) }))
    .sort((a, b) => (a.tone === b.tone ? 0 : a.tone === 'bad' ? -1 : 1));
}

// ── "Muss ich etwas tun?" ────────────────────────────────────────────────

/**
 * One sentence below the state. Counts the problems somebody has to look at
 * and the lines that warn (`lines`). Null when too little is known to say
 * that nothing has to be done, or while the lines may still be loading
 * (`settled` false).
 */
export function todoLine(data: TopologyData, plain: readonly PlainProblem[], lines: number, settled = true): string | null {
  const n = plain.filter(p => !KINDS[p.key]?.waits).length + lines;
  if (n > 0) return n === 1 ? 'Bitte sieh dir unten eine Sache an.' : `Bitte sieh dir unten ${n} Dinge an.`;
  const net = internetInfo(data).tone;
  return !settled || data.noRouters || !wifiInfo(data).known || net === 'unknown' || net === 'bad' ? null : 'Du musst nichts tun.';
}

// ── The one sentence on top ──────────────────────────────────────────────

export interface Headline { tone: Tone; title: string; sub: string }

export function headline(data: TopologyData, plain: readonly PlainProblem[]): Headline {
  const net = internetInfo(data);
  if (data.noRouters) {
    return { tone: 'unknown', title: 'Gerade antwortet kein Router', sub: 'Sobald einer antwortet, siehst du hier dein Heimnetz.' };
  }
  if (net.tone === 'bad') return { tone: 'bad', title: 'Kein Internet', sub: net.detail };
  const first = plain[0];
  if (!first) {
    return net.tone === 'ok'
      ? { tone: 'ok', title: 'Alles in Ordnung', sub: 'Das Internet läuft und alle Router antworten.' }
      : { tone: net.tone, title: 'Internet noch nicht geprüft', sub: net.detail };
  }
  if (first.tone === 'bad') return { tone: 'bad', title: first.title, sub: net.tone === 'ok' ? 'Das Internet läuft trotzdem.' : net.detail };
  // Only devices with poor reception: the network itself is fine.
  if (net.tone === 'ok' && plain.every(p => p.key === 'reception')) {
    return { tone: 'ok', title: 'Internet und Router laufen', sub: `${first.title}.` };
  }
  const main = plain.find(p => p.key !== 'reception') ?? first;
  return { tone: 'warn', title: main.title, sub: net.tone === 'ok' ? 'Das Internet läuft.' : net.detail };
}
