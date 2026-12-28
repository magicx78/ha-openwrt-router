/**
 * usageModel.ts — the internet usage in words, for both views.
 *
 * Pure logic, no React. Three questions: is it usual, who is it, do I have to
 * do anything? What was not measured is said, never shown as 0 or "normal".
 */

import type { Tone } from '../simple/simpleModel';
import { clientDisplayName, clientVendor } from '../utils/clientName';
import { formatBitRate, formatBytes, num } from '../utils/format';
import type { Direction, UsageData, UsageDay, UsageDevice } from './usageApi';

/** A film in HD needs about 5 Mbit/s: a rate people can picture. */
const FILM_BPS = 5e6;
const QUIET_BPS = 1e6;
/** Below this a device is not worth a line in "Einfach". */
const SMALL_BYTES = 10e6;
export const SHOWN_BARS = 8;

export interface Head {
  tone: Tone;
  title: string;
  sub: string;
  advice: string;
}

export const today = (data: UsageData): UsageDay | null => data.day?.days[data.day.days.length - 1] ?? null;

const VERB: Record<Direction, string> = { down: 'geladen', up: 'gesendet' };

/** "3,0 GB geladen und 1,0 GB gesendet"; empty without a measurement. */
export function todayText(data: UsageData): string {
  const day = today(data);
  if (!day || day.down === null) return '';
  return `${formatBytes(day.down)} geladen und ${formatBytes(day.up)} gesendet`;
}

const ADVICE: Record<Direction, string> = {
  down: 'Meist ist das ein großes Update, ein Spiel oder viel Video. Du musst nur etwas tun, wenn das Internet langsam ist oder dein Vertrag eine Datengrenze hat.',
  up: 'Oft ist das eine Foto-Sicherung oder eine Kamera, die ins Internet speichert. Kommt dir das fremd vor, frage den Administrator.',
};

function moreHead(data: UsageData): Head {
  const { reason, directions } = data.verdict;
  const advice = directions.map(d => ADVICE[d]).join(' ');
  const verbs = directions.map(d => VERB[d]).join(' und ');
  if (reason === 'now') {
    return {
      tone: 'warn',
      title: `Gerade wird mehr ${verbs} als sonst um diese Uhrzeit`,
      sub: todayText(data) && `Heute bisher ${todayText(data)}.`,
      advice,
    };
  }
  const day = today(data);
  const facts = directions.map(d =>
    `${formatBytes(day?.[d])} ${VERB[d]}, an einem üblichen Tag sind es etwa ${formatBytes(data.day?.[d].median)}.`);
  return { tone: 'warn', title: `Heute wurde deutlich mehr ${verbs} als sonst`, sub: facts.join(' '), advice };
}

/** The one answer on top of the card. */
export function usageHead(data: UsageData): Head {
  const amount = todayText(data);
  switch (data.verdict.state) {
    case 'more': return moreHead(data);
    case 'usual':
      return {
        tone: 'ok',
        title: 'Alles im üblichen Rahmen',
        sub: `Heute bisher ${amount}. An einem üblichen Tag werden etwa ${formatBytes(data.day?.down.median)} geladen.`,
        advice: 'Du musst nichts tun.',
      };
    case 'learning': {
      const { days_needed: needed = 0, down } = data.day ?? {};
      return {
        tone: 'unknown',
        title: 'Was bei dir üblich ist, wird noch gelernt',
        sub: `${amount ? `Heute bisher ${amount}. ` : ''}Für den Vergleich braucht es ${needed} ganz gemessene Tage, bisher sind es ${down?.days ?? 0}.`,
        advice: 'Du musst nichts tun, das läuft von selbst.',
      };
    }
    default:
      return {
        tone: 'unknown',
        title: 'Der Verbrauch ist gerade nicht bekannt',
        sub: 'Für heute gibt es noch keine Messung vom Hauptrouter.',
        advice: 'Nach einem Neustart dauert es ein paar Minuten. Bleibt es so, liefert der Router keine Zähler.',
      };
  }
}

export function usageDeviceName(d: UsageDevice): string {
  if (!d.mac) return 'Nicht mehr bekanntes Gerät';
  const { randomMac, manufacturer } = clientVendor({
    mac: d.mac,
    randomMac: d.random_mac ?? undefined,
    haManufacturer: d.manufacturer ?? undefined,
    serverVendor: d.vendor ?? undefined,
  });
  return clientDisplayName({
    mac: d.mac, haName: d.ha_name ?? undefined, hostname: d.hostname ?? undefined, manufacturer, randomMac,
  });
}

/** What a rate means: "etwa so viel wie 3 Filme in HD gleichzeitig". */
export function rateMeaning(bps: number): string {
  if (bps < QUIET_BPS) return 'fast nichts';
  const films = Math.round(bps / FILM_BPS);
  if (films < 1) return 'weniger als ein Film in HD';
  return films === 1 ? 'etwa so viel wie ein Film in HD' : `etwa so viel wie ${num(films)} Filme in HD gleichzeitig`;
}

export function nowText(data: UsageData): string {
  const { down_bps: down, up_bps: up } = data.now;
  if (down === null || up === null) return 'Nicht gemessen.';
  const way: Direction = up > down ? 'up' : 'down';
  const rate = Math.max(down, up);
  if (rate < QUIET_BPS) return 'Es ist fast nichts los.';
  return `${formatBitRate(rate)} ${way === 'down' ? 'werden geladen' : 'werden gesendet'}, ${rateMeaning(rate)}.`;
}

/** Who keeps the line busy; empty while nobody does. */
export function causeText(data: UsageData): string {
  const { cause } = data.now;
  if (!cause) return '';
  const verb = cause.direction === 'down' ? 'lädt' : 'sendet';
  const device = cause.device === null ? undefined : data.devices.rows[cause.device];
  switch (cause.who) {
    case 'device': return device ? `Wahrscheinlich ${verb} gerade: ${usageDeviceName(device)}.` : '';
    case 'several': return `Mehrere Geräte im WLAN ${cause.direction === 'down' ? 'laden' : 'senden'} gleichzeitig.`;
    case 'not_wifi': return `Vermutlich ${verb} ein Gerät am Kabel. Im WLAN ist gerade keines so aktiv.`;
    default: return data.devices.state === 'off' ? '' : 'Welches Gerät es ist, lässt sich gerade nicht sagen.';
  }
}

export const amount24h = (d: UsageDevice): number => (d.windows['24h'].down ?? 0) + (d.windows['24h'].up ?? 0);

/** Devices worth a line, the largest first; unusual ones always. */
export const notable = (data: UsageData): UsageDevice[] =>
  data.devices.rows.filter(d => amount24h(d) >= SMALL_BYTES || d.unusual.length > 0);

export function unusualText(d: UsageDevice): string {
  if (d.unusual.length === 0) return '';
  return `${d.unusual.map(x => (x === 'down' ? 'lädt' : 'sendet')).join(' und ')} mehr als sonst`;
}

/** Said next to the device list: what is missing in it. */
export function deviceNotes(data: UsageData): string[] {
  const { devices } = data;
  const hours = Math.floor(devices.measured_s / 3600);
  return [
    ...(devices.state === 'ready' && hours < 23
      ? [`Von den letzten 24 Stunden ${hours < 1 ? 'ist erst weniger als eine Stunde' : hours === 1 ? 'ist erst eine Stunde' : `sind erst ${hours} Stunden`} gemessen.`]
      : []),
    ...(devices.state !== 'off' && devices.routers_on < devices.routers
      ? [`Gemessen wird an ${devices.routers_on} von ${devices.routers} Routern.`] : []),
  ];
}

const parseDay = (iso: string): Date => new Date(`${iso}T12:00:00Z`);
export const weekday = (iso: string): string => parseDay(iso).toLocaleDateString('de-DE', { weekday: 'short', timeZone: 'UTC' });
export const dayTitle = (iso: string): string =>
  parseDay(iso).toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', timeZone: 'UTC' });

export interface Bar { date: string; label: string; value: string; spoken: string; height: number; today: boolean; complete: boolean; known: boolean }

/** Bars of the last days (download) and the height of the usual day. */
export function dayBars(data: UsageData): { bars: Bar[]; usual: number | null } {
  const days = data.day?.days.slice(-SHOWN_BARS) ?? [];
  const learned = data.day && data.day.down.days >= data.day.days_needed ? data.day.down.median : null;
  const top = Math.max(learned ?? 0, ...days.map(d => d.down ?? 0));
  const pct = (v: number): number => (top > 0 ? (v / top) * 100 : 0);
  return {
    usual: learned === null || top === 0 ? null : pct(learned),
    bars: days.map((d, i) => {
      const last = i === days.length - 1;
      const gb = d.down === null ? null : d.down / 1e9;
      return {
        date: d.date,
        label: last ? 'heute' : weekday(d.date),
        value: gb === null ? '–' : gb > 0 && gb < 0.95 ? '<1' : num(gb),
        spoken: `${last ? 'Heute' : dayTitle(d.date)}: ${d.down === null ? 'nicht gemessen' : formatBytes(d.down)}${!last && d.down !== null && !d.complete ? ', nur teilweise gemessen' : ''}`,
        height: pct(d.down ?? 0),
        today: last,
        complete: last || d.complete,
        known: d.down !== null,
      };
    }),
  };
}

/** The days from the first measured one on; the empty ones before the recording began say nothing. */
export function measuredDays(days: UsageDay[]): UsageDay[] {
  const first = days.findIndex(d => d.measured_s > 0);
  return days.slice(first < 0 ? -1 : first);
}
