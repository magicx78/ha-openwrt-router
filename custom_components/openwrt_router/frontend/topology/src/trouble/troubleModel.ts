/**
 * troubleModel.ts — types and wording of "which device keeps dropping out"
 * (docs/trouble-devices.md). Pure: no React, no network. Both views read the
 * same answer of GET /api/openwrt_topology/intelligence/clients/trouble.
 */

import type { Tone } from '../simple/simpleModel';

export type TroubleReason =
  | 'no_address' | 'refused' | 'login' | 'better_router' | 'weak' | 'shared' | 'one_router' | 'time' | 'unknown';

export interface TroubleDevice {
  mac: string;
  name: string | null;
  router_name: string | null;
  band: string | null;
  online: boolean;
  drops: number;
  /** Days with at least one drop. */
  days: number;
  fails: { no_address: number; refused: number; login: number };
  outages: number;
  rssi_mean: number | null;
  weak_share: number | null;
  reason: TroubleReason;
  /** measured: a router's log says so; guess: probable; unknown: no lead. */
  certainty: 'measured' | 'guess' | 'unknown';
  /** Router name the reason is about. */
  about: string | null;
  /** Local hour of the day for `time`. */
  hour: number | null;
}

export interface TroubleWeak { mac: string; name: string | null; router_name: string | null; rssi_mean: number | null }

export interface TroubleData {
  state: 'hints' | 'ok' | 'learning' | 'empty' | 'off';
  counted_days: number;
  watched: number;
  asleep: number;
  total: number;
  devices: TroubleDevice[];
  weak_total: number;
  weak: TroubleWeak[];
}

export interface TroubleApi { trouble: () => Promise<TroubleData> }

const tail = (mac: string): string => mac.slice(-5);

export const troubleName = (d: { name: string | null; mac: string }): string => (
  d.name ?? `Unbekanntes Gerät (…${tail(d.mac)})`
);

export function troubleHead(d: TroubleData): { tone: Tone; title: string; text: string } {
  switch (d.state) {
    case 'hints':
      return {
        tone: 'warn',
        title: d.total === 1 ? 'Ein Gerät fliegt immer wieder raus' : `${d.total} Geräte fliegen immer wieder raus`,
        text: 'Hier steht, woran es liegt oder liegen könnte, und was du tun kannst.',
      };
    case 'ok':
      return { tone: 'ok', title: 'Kein Gerät fliegt ständig raus', text: '' };
    case 'learning':
      return { tone: 'unknown', title: 'Ich sammle noch', text: 'Nach drei Tagen kann ich sagen, welche Geräte immer wieder rausfliegen.' };
    default:
      return { tone: 'unknown', title: 'Noch keine Aussage möglich', text: 'In den letzten Tagen war kein Gerät im WLAN.' };
  }
}

/** What was counted, in one or two sentences. */
export function countText(d: TroubleDevice, countedDays: number): string {
  const out: string[] = [];
  const span = Math.min(7, Math.max(countedDays, d.days));
  if (d.drops > 1) out.push(`In ${span} Tagen ${d.drops}-mal rausgeflogen, verteilt auf ${d.days === 1 ? 'einen Tag' : `${d.days} Tage`}.`);
  if (d.reason === 'login') out.push(`${d.fails.login}-mal ist die Anmeldung gescheitert.`);
  if (d.reason === 'refused') out.push(`${d.fails.refused}-mal hat der Router es abgewiesen.`);
  if (d.reason === 'no_address') out.push(`${d.fails.no_address}-mal hat es keine Adresse bekommen.`);
  return out.join(' ');
}

export const certaintyLabel = (d: TroubleDevice): string => (
  d.certainty === 'measured' ? 'Grund:' : d.certainty === 'guess' ? 'Vermutung:' : 'Grund unbekannt:'
);

const clock = (hour: number | null): string => `${hour ?? 0} Uhr`;

export function reasonText(d: TroubleDevice): string {
  switch (d.reason) {
    case 'no_address': return 'Es kommt ins WLAN, bekommt dort aber keine Adresse. Ohne sie geht nichts.';
    case 'refused': return 'Der Router lehnt das Gerät ab. Er ist voll, oder das Gerät ist dort gesperrt.';
    case 'login': return 'Die Anmeldung am WLAN scheitert, obwohl der Empfang reicht.';
    case 'better_router': return `Es hängt am falschen Router. „${d.about}“ hört es deutlich besser.`;
    case 'weak': return 'Der Empfang ist oft schwach. Dann reißt die Verbindung leicht ab.';
    case 'shared': return `Mehrere Geräte an „${d.about}“ haben dasselbe Problem. Dann liegt es eher am Router als am Gerät.`;
    case 'one_router': return `Fast nur an „${d.about}“, an einem anderen Router hält die Verbindung.`;
    case 'time': return `Meistens passiert es gegen ${clock(d.hour)}. Etwas läuft dann regelmäßig ab.`;
    default: return 'Der Router nennt keinen, und die Messwerte sind unauffällig.';
  }
}

export function troubleAdvice(d: TroubleDevice): string {
  switch (d.reason) {
    case 'no_address': return 'Das Gerät neu starten. Trifft es mehrere Geräte, auch den Hauptrouter neu starten.';
    case 'refused': return 'Nachsehen, ob das Gerät am Router gesperrt ist. Sonst ein paar Geräte an einen anderen Router bringen.';
    case 'login': return 'Das WLAN am Gerät löschen und mit dem richtigen Passwort neu verbinden.';
    case 'better_router': return 'WLAN am Gerät kurz aus- und wieder einschalten, dann sucht es sich den besseren Router.';
    case 'weak': return 'Das Gerät oder den Router etwas umstellen, weg von Metall und dicken Wänden. Hilft das nicht, fehlt dort ein Router in der Nähe.';
    case 'shared': return 'Diesen Router einmal neu starten. Kommt es wieder, ihn freier aufstellen oder seinen Kanal prüfen.';
    case 'one_router': return 'Diesen Router einmal neu starten. Kommt es wieder, ihn freier aufstellen.';
    case 'time': return 'Überlegen, was um diese Zeit läuft: eine Zeitschaltuhr, ein Stromsparmodus oder ein geplanter Neustart.';
    default: return 'Das Gerät neu starten und seine Software aktualisieren. Bleibt es dabei, liegt es wahrscheinlich am Gerät selbst.';
  }
}

/** The devices with weak reception but without drops, in one sentence. */
export function weakText(d: TroubleData): string {
  const names = d.weak.slice(0, 4).map(troubleName);
  const rest = d.weak_total - names.length;
  return rest > 0 ? `${names.join(', ')} und ${rest} weitere` : names.join(', ');
}

export function limitsText(d: TroubleData): string {
  const slept = d.asleep === 0 ? '' : d.asleep === 1 ? ' Ein Gerät schläft zwischendurch absichtlich und zählt nicht.' : ` ${d.asleep} Geräte schlafen zwischendurch absichtlich und zählen nicht.`;
  return `Gezählt wird, wenn ein Gerät ungewollt kurz weg war. Router wechseln, ausschalten, aus dem Haus gehen und Neustarts der Router zählen nicht.${slept}`;
}

export const reasonLabel = (reason: TroubleReason): string => ({
  no_address: 'keine Adresse (DHCP)',
  refused: 'vom Router abgelehnt',
  login: 'Anmeldung scheitert',
  better_router: 'besserer Router da',
  weak: 'schwacher Empfang',
  shared: 'mehrere Geräte am selben Router',
  one_router: 'nur an einem Router',
  time: 'feste Uhrzeit',
  unknown: 'kein Hinweis',
}[reason] ?? 'kein Hinweis');
