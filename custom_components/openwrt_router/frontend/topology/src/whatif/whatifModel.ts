/**
 * whatifModel.ts — types and wording of "what stops working without this
 * router" (docs/router-outage.md). Pure: no React, no network. Both views read
 * the same answer of GET …/openwrt_topology/what_if. What is known says
 * "sicher", everything else "vermutlich".
 */

export type Tone = 'ok' | 'warn' | 'bad' | 'unknown';
export type Fate = 'lost' | 'cut' | 'maybe' | 'moves';

export interface OutageDevice {
  name: string | null;
  /** Last two groups of the MAC; the whole address is never sent. */
  id: string;
  router: string;
  /** Connected to the failing router itself, not to one behind it. */
  here: boolean;
  wifi: boolean;
  to: string | null;
  dbm: number | null;
  why: 'heard' | 'before' | null;
  fate: Fate;
  sure: boolean;
}

export interface OutageRouter {
  id: string;
  name: string;
  fate: 'cut' | 'moves';
  sure: boolean;
  via: string | null;
  wifi: boolean;
  devices: number;
}

export interface Outage {
  id: string;
  name: string;
  main: boolean;
  online: boolean;
  internet: 'gone' | 'part' | 'stays' | 'unknown';
  dhcp: boolean;
  cable_known: boolean;
  only_here: string[];
  routers: OutageRouter[];
  unsure: string[];
  devices: OutageDevice[];
  counts: Record<Fate, number>;
  affected: number;
  ha: 'lost' | 'maybe' | 'stays' | 'unknown';
  ha_sure: boolean;
}

export interface WhatIfData {
  devices: number;
  routers: Outage[];
  /** Router ids, best order for a restart or an update. */
  order: string[];
  order_known: boolean;
  missing: string[];
}

export interface WhatIfApi { load: () => Promise<WhatIfData> }

export const FATES: readonly Fate[] = ['lost', 'cut', 'maybe', 'moves'];

export const deviceName = (d: OutageDevice): string => d.name ?? `Unbekanntes Gerät (…${d.id})`;

export function joinNames(names: string[]): string {
  return names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} und ${names[names.length - 1]}`;
}

const devices = (n: number): string => (n === 1 ? 'Ein Gerät' : `${n} Geräte`);

/** The one sentence on top. */
export function outageHead(o: Outage): { tone: Tone; title: string; text: string } {
  const down = o.counts.lost + o.counts.cut;
  if (o.internet === 'gone') {
    return { tone: 'bad', title: 'Das Internet ist dann für alle weg', text: 'Alle Geräte brauchen diesen Router, um ins Internet zu kommen. Das WLAN der anderen Router bleibt sichtbar.' };
  }
  if (o.internet === 'part') {
    return { tone: 'bad', title: 'Das Internet ist dann für einen Teil deines Netzes weg', text: 'Es gibt mehrere Hauptrouter. Was an einem anderen hängt, läuft weiter.' };
  }
  const net = o.internet === 'unknown'
    ? 'Ob das Internet bleibt, ist nicht bekannt: Es ist kein Hauptrouter erkannt.'
    : 'Das Internet bleibt für die übrigen Geräte.';
  if (down > 0) return { tone: 'warn', title: down === 1 ? 'Ein Gerät fällt dann aus' : `${down} Geräte fallen dann aus`, text: net };
  if (o.counts.maybe > 0) return { tone: 'warn', title: o.counts.maybe === 1 ? 'Ein Gerät fällt dann vielleicht aus' : `${o.counts.maybe} Geräte fallen dann vielleicht aus`, text: net };
  if (o.counts.moves > 0) return { tone: 'ok', title: 'Vermutlich fällt kein Gerät aus', text: net };
  if (o.routers.some(r => r.fate === 'cut')) return { tone: 'warn', title: 'Dann fallen auch andere Router aus', text: net };
  return { tone: o.internet === 'unknown' ? 'unknown' : 'ok', title: 'Dann fällt kein bekanntes Gerät aus', text: net };
}

/** Certain and likely are said in words next to every entry. */
export const sureLabel = (sure: boolean): string => (sure ? 'sicher' : 'vermutlich');

export function fateSure(d: OutageDevice): string {
  return d.fate === 'maybe' ? 'unklar' : sureLabel(d.sure);
}

/** Heading of one group of devices. */
export function groupTitle(fate: Fate, n: number): string {
  switch (fate) {
    case 'lost': return `${devices(n)} ohne Verbindung`;
    case 'cut': return `${devices(n)} ohne Internet`;
    case 'maybe': return `${devices(n)} vielleicht ohne Verbindung`;
    default: return n === 1 ? 'Ein Gerät wechselt vermutlich den Router' : `${n} Geräte wechseln vermutlich den Router`;
  }
}

export function groupText(fate: Fate, o: Outage): string {
  const gone = o.internet === 'gone';
  switch (fate) {
    case 'lost': return 'Direkt an diesem Router, ohne anderen Weg.';
    case 'cut': return gone
      ? 'Die Verbindung zum Router oder Switch bleibt, nur das Internet fehlt.'
      : 'Der eigene Router läuft weiter, hat aber keinen Weg mehr zum Hauptrouter.';
    case 'maybe': return 'Ein anderer Router sendet dasselbe WLAN. Ob er das Gerät erreicht, ist nicht gemessen.';
    default: return gone
      ? 'Ein anderer Router ist in Reichweite. Internet gibt es dort dann aber auch nicht.'
      : 'Ein anderer Router ist in Reichweite. Manche Geräte brauchen für den Wechsel einige Minuten.';
  }
}

/** Second line of a device. */
export function deviceText(d: OutageDevice): string {
  if (d.fate === 'moves') {
    return d.why === 'heard' ? `Zu „${d.to}“, dort ist das Gerät jetzt zu hören` : `Zu „${d.to}“, dort war es in den letzten 24 Stunden angemeldet`;
  }
  if (d.here) return d.wifi ? 'Im WLAN dieses Routers' : 'Am Kabel dieses Routers';
  return d.wifi ? `Im WLAN von „${d.router}“` : `Am Kabel von „${d.router}“`;
}

export function routerText(r: OutageRouter): string {
  if (r.fate === 'moves') return 'Findet vermutlich über einen anderen Router per Funk wieder Anschluss';
  const link = r.wifi ? 'per Funk' : 'am Kabel';
  return r.via === null ? `Hängt ${link} an diesem Router` : `Hängt ${link} an „${r.via}“`;
}

/** What Home Assistant itself loses; null: nothing to say. */
export function haText(o: Outage): string | null {
  if (o.ha === 'lost') {
    return o.ha_sure
      ? 'Home Assistant hängt an diesem Router und ist dann nicht erreichbar, auch dieses Panel nicht.'
      : 'Home Assistant ist dann vermutlich nicht erreichbar, auch dieses Panel nicht.';
  }
  if (o.ha === 'maybe') return 'Home Assistant ist dann vielleicht nicht erreichbar.';
  if (o.ha === 'unknown') return 'Wo Home Assistant angeschlossen ist, ließ sich nicht feststellen.';
  return null;
}

export function dhcpText(o: Outage): string | null {
  return o.dhcp ? 'Er vergibt die Adressen im Netz. Neue Geräte können sich dann nicht anmelden.' : null;
}

export function onlyHereText(o: Outage): string | null {
  if (o.only_here.length === 0) return null;
  const names = joinNames(o.only_here.map(n => `„${n}“`));
  return o.only_here.length === 1 ? `Das WLAN ${names} sendet nur dieser Router.` : `Diese WLANs sendet nur dieser Router: ${names}.`;
}

/** What the answer cannot know, said openly. */
export function gapTexts(o: Outage, data: WhatIfData): string[] {
  return [
    o.online ? null : 'Dieser Router antwortet gerade nicht. Gezeigt wird sein letzter bekannter Stand.',
    o.unsure.length > 0 ? `Woran ${joinNames(o.unsure.map(n => `„${n}“`))} hängt, ist nicht bekannt.` : null,
    o.cable_known ? null : 'Welche Kabelgeräte an ihm hängen, ist nicht genau bekannt.',
    data.missing.length > 0 ? `Ohne Daten: ${joinNames(data.missing)}. Was daran hängt, fehlt hier.` : null,
  ].filter((t): t is string => t !== null);
}

export function orderNames(data: WhatIfData): string[] {
  const names = new Map(data.routers.map(r => [r.id, r.name]));
  return data.order.map(id => names.get(id)).filter((n): n is string => n !== undefined);
}

export function orderText(data: WhatIfData): string {
  return data.order_known
    ? 'Nacheinander, immer warten bis der vorige wieder läuft. Erst die Router am Rand, zuletzt der Hauptrouter: So fällt jedes Mal möglichst wenig aus.'
    : 'Nacheinander, immer warten bis der vorige wieder läuft. Es ist kein Hauptrouter erkannt, die Reihenfolge ist deshalb nur geraten.';
}

export function internetLabel(o: Outage): string {
  switch (o.internet) {
    case 'gone': return 'für alle weg';
    case 'part': return 'teilweise weg';
    case 'stays': return 'bleibt';
    default: return 'unbekannt';
  }
}

export function evidence(d: OutageDevice): string {
  if (d.why === 'heard') return `jetzt zu hören, ${d.dbm} dBm`;
  if (d.why === 'before') return 'Anmeldung in den letzten 24 h';
  if (d.fate === 'maybe') return 'gleicher Netzname, nicht gemessen';
  return d.wifi ? 'WLAN-Anmeldung' : 'Port-Tabelle';
}

export function fateLabel(d: OutageDevice): string {
  switch (d.fate) {
    case 'lost': return 'ohne Verbindung';
    case 'cut': return 'ohne Internet';
    case 'maybe': return 'vielleicht ohne Verbindung';
    default: return `wechselt zu ${d.to}`;
  }
}
