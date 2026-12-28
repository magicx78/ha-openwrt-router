/**
 * weeklyModel.ts — the weekly report in words, for both views.
 *
 * Pure logic, no React. A gap is never read as "all fine": without enough
 * data the headline says so, and what was not measured is "nicht gemessen".
 */

import type { WeeklyData, WeeklyDay, WeeklyGroup, WeeklyIncidents, WeeklyReport, WeeklyRouter } from './weeklyApi';
import type { Tone } from '../simple/simpleModel';
import { countLabel, formatBytes, num } from '../utils/format';
import { typeLabel } from '../utils/intel';

/** From here on a day or a week counts as complete (restarts take minutes). */
export const COMPLETE = 0.95;
/** Below this a day is missing, not just partly recorded. */
const MISSING = 0.05;

const DAY_MS = 86_400_000;

// ── Dates ────────────────────────────────────────────────────────────────

const utc = (iso: string): Date => new Date(`${iso}T00:00:00Z`);
const dayFormat = (iso: string, options: Intl.DateTimeFormatOptions): string =>
  utc(iso).toLocaleDateString('de-DE', { ...options, timeZone: 'UTC' });

/** "Mo., 21.12." */
export const dayLabel = (iso: string): string =>
  dayFormat(iso, { weekday: 'short', day: '2-digit', month: '2-digit' });

/** "21.12. – 27.12.2026" */
export const weekLabel = (r: Pick<WeeklyReport, 'start' | 'end'>): string =>
  `${dayFormat(r.start, { day: '2-digit', month: '2-digit' })} – ${dayFormat(r.end, { day: '2-digit', month: '2-digit', year: 'numeric' })}`;

/** Time stamp in Home Assistant's time zone, "Mo., 21.12., 14:05". */
export function timeLabel(ts: number, timeZone: string | null): string {
  const options: Intl.DateTimeFormatOptions = {
    weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
  };
  try {
    return new Date(ts * 1000).toLocaleString('de-DE', { ...options, timeZone: timeZone ?? undefined });
  } catch {
    return new Date(ts * 1000).toLocaleString('de-DE', options); // unknown zone name
  }
}

/** "unter 1 Minute", "12 Minuten", "1 Std. 5 Min.", "2 Tage 3 Std." */
export function plainDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  if (minutes < 1) return 'unter 1 Minute';
  if (minutes < 60) return countLabel(minutes, 'Minute', 'Minuten');
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return minutes % 60 ? `${hours} Std. ${minutes % 60} Min.` : `${hours} Std.`;
  const days = Math.floor(hours / 24);
  const text = countLabel(days, 'Tag', 'Tage');
  return hours % 24 ? `${text} ${hours % 24} Std.` : text;
}

/** 0.9996 is not "100 %": only a whole one is. */
export const percent = (ratio: number): string => `${num(Math.floor(ratio * 100))} %`;

// ── Weeks to choose from ─────────────────────────────────────────────────

export function allWeeks(data: WeeklyData): WeeklyReport[] {
  return [data.current, ...data.reports];
}

/** The last finished week; the running one while there is none. */
export function defaultWeek(data: WeeklyData): string {
  return (data.reports[0] ?? data.current).start;
}

export const weekOption = (r: WeeklyReport): string =>
  r.final ? `Woche ${weekLabel(r)}` : `Diese Woche bis jetzt (seit ${dayLabel(r.start)})`;

// ── Problems ─────────────────────────────────────────────────────────────

export function problemCount(inc: WeeklyIncidents | null): number | null {
  return inc === null ? null : inc.warning + inc.critical;
}

/** Plain words per incident type; the expert view keeps its own label. */
const PLAIN: Record<string, string> = {
  internet_outage: 'Das Internet war weg',
  wan_down: 'Das Internet war weg',
  wan_unstable: 'Das Internet war wackelig',
  router_unreachable: 'Ein Router war nicht erreichbar',
  lan_unreachable: 'Alle Router waren nicht erreichbar',
  system_reboot: 'Ein Router wurde neu gestartet',
  system_service_restart: 'Ein Dienst im Router wurde neu gestartet',
  system_cpu_high: 'Ein Router war stark ausgelastet',
  system_ram_high: 'Ein Router hatte wenig freien Speicher',
  system_clock_skew: 'Die Uhr eines Routers ging falsch',
  system_conntrack_jump: 'Plötzlich sehr viele Verbindungen',
  wifi_reconnect_storm: 'Ein Gerät hat sich ständig neu verbunden',
  wifi_auth_failures: 'Ein Gerät kam nicht ins WLAN',
  wifi_auth_wave: 'Viele Geräte kamen nicht ins WLAN',
  wifi_mass_disconnect: 'Viele Geräte verloren gleichzeitig das WLAN',
  wifi_no_ip: 'Ein WLAN-Gerät bekam keine Adresse',
  wifi_dhcp_after_connect: 'Ein WLAN-Gerät bekam keine Adresse',
  wifi_band_flapping: 'Ein Gerät wechselte ständig das Funkband',
  wifi_roam_flapping: 'Ein Gerät sprang zwischen Routern hin und her',
  wifi_weak_clients: 'Mehrere Geräte hatten schlechten Empfang',
  wifi_channel_busy: 'Ein Funkkanal war überfüllt',
  wifi_radio_change: 'Ein Router hat den Funkkanal gewechselt',
  lan_port_flap: 'Eine Kabelverbindung war wackelig',
  lan_port_speed_drop: 'Eine Kabelverbindung war langsamer als sonst',
  lan_port_errors: 'Eine Kabelverbindung hatte Fehler',
  lan_port_load: 'Eine Kabelverbindung war stark ausgelastet',
  lan_uplink_down: 'Das Kabel zu einem Router war getrennt',
  dhcp_pool_full: 'Die Adressen für Geräte wurden knapp',
  dhcp_conflict: 'Zwei Geräte hatten dieselbe Adresse',
};

/** Label of the expert view; the outage type of the internet log is ours alone. */
export const expertTitle = (type: string): string =>
  type === 'internet_outage' ? 'Internet ausgefallen' : typeLabel(type);

export const plainTitle = (type: string): string => PLAIN[type] ?? typeLabel(type);

/** Over in a moment: their duration is only how long the incident was kept open. */
const MOMENTS = new Set(['system_reboot', 'system_service_restart']);

/** "3-mal, zusammen 1 Std. 5 Min., Router Flur" */
export function groupDetail(g: WeeklyGroup, final: boolean): string {
  const moment = MOMENTS.has(g.type);
  const parts = moment
    ? [`${g.count}-mal`]
    : [g.count === 1 ? plainDuration(g.duration_s) : `${g.count}-mal, zusammen ${plainDuration(g.duration_s)}`];
  if (!moment && g.open > 0) parts.push(final ? 'am Ende der Woche noch nicht vorbei' : 'noch nicht vorbei');
  if (g.routers.length > 0) parts.push(g.routers.join(', '));
  return parts.join(' · ');
}

// ── Gaps ─────────────────────────────────────────────────────────────────

/** What the whole statement rests on: watched time with the problem search on. */
export const coverageOf = (r: WeeklyReport): number => Math.min(r.coverage.ratio, r.coverage.incidents, r.internet?.ratio ?? 1);

const partial = (d: WeeklyDay): string => (d.ratio < MISSING ? dayLabel(d.date) : `${dayLabel(d.date)} teilweise`);

/** Local calendar day and the part of it that has passed, in Home Assistant's time zone. */
function localDay(ts: number, timeZone: string | null): { date: string; passed: number } {
  const options: Intl.DateTimeFormatOptions = {
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  };
  let format: Intl.DateTimeFormat;
  try {
    format = new Intl.DateTimeFormat('en-US', { ...options, timeZone: timeZone ?? undefined });
  } catch {
    format = new Intl.DateTimeFormat('en-US', options); // unknown zone name
  }
  const part = Object.fromEntries(format.formatToParts(new Date(ts * 1000)).map(p => [p.type, p.value]));
  return {
    date: `${part.year}-${part.month}-${part.day}`,
    passed: (Number(part.hour) * 60 + Number(part.minute)) / 1440,
  };
}

/** Days with a gap that the start of the recording does not explain. */
function unexplainedHoles(r: WeeklyReport, timeZone: string | null): WeeklyDay[] {
  const holes = r.days.filter(d => d.ratio < COMPLETE);
  if (r.recorded_from === null) return holes;
  const from = localDay(r.recorded_from, timeZone);
  const now = localDay(r.generated_at ?? 0, timeZone);
  return holes.filter(d => {
    if (d.date !== from.date) return d.date > from.date;
    const length = now.date === d.date ? now.passed : 1;
    const possible = length - from.passed;
    // the first minutes prove nothing either way
    return possible > MISSING && d.ratio * length < possible * COMPLETE;
  });
}

/** Sentences that name every gap; empty only for a complete report. */
export function gapNotes(r: WeeklyReport, timeZone: string | null): string[] {
  const notes: string[] = [];
  if (r.recorded_from !== null) {
    notes.push(`Die Aufzeichnung begann erst am ${timeLabel(r.recorded_from, timeZone)} Uhr.`);
  }
  const holes = unexplainedHoles(r, timeZone);
  if (holes.length > 0) {
    // a date already ends with a full stop
    notes.push(`Es fehlen Daten: ${holes.map(partial).join('; ').replace(/\.$/, '')}. Home Assistant lief da nicht oder kannte noch keinen Router.`);
  }
  if (r.incidents === null) {
    notes.push('Die Problemsuche lief nicht. Ob es Probleme gab, ist nicht bekannt.');
  } else if (r.coverage.ratio - r.coverage.incidents > 1 - COMPLETE) {
    notes.push(`Die Problemsuche lief nur in ${percent(r.coverage.incidents)} der Zeit.`);
  }
  const net = r.internet;
  if (net && net.recorded_from !== null) {
    notes.push(`Das Internet wird erst seit ${timeLabel(net.recorded_from, timeZone)} Uhr gemessen.`);
  } else if (net && r.coverage.ratio - net.ratio > 1 - COMPLETE) {
    notes.push(`Das Internet wurde nur in ${percent(net.ratio)} der Zeit gemessen.`);
  }
  // only what the days above do not already explain
  const blind = r.routers.filter(x => r.coverage.ratio - x.ratio > 1 - COMPLETE);
  if (blind.length > 0) {
    notes.push(`Nicht durchgehend beobachtet: ${blind.map(x => `${x.name} (${percent(x.ratio)} der Zeit)`).join(', ')}.`);
  }
  return notes;
}

export interface WeeklyHeadline { tone: Tone; title: string; sub: string }

export function weeklyHeadline(r: WeeklyReport): WeeklyHeadline {
  const problems = problemCount(r.incidents);
  const complete = coverageOf(r) >= COMPLETE && r.routers.every(x => x.ratio >= COMPLETE);
  const span = r.final ? `in der Woche ${weekLabel(r)}` : 'bis jetzt';
  if (problems === null) {
    return { tone: 'unknown', title: 'Dazu gibt es keine Daten', sub: 'Ob es Probleme gab, ist nicht bekannt.' };
  }
  if (problems > 0) {
    return {
      tone: r.incidents!.critical > 0 ? 'bad' : 'warn',
      title: `${countLabel(problems, 'Problem', 'Probleme')} ${span}`,
      sub: complete ? 'Was los war, steht hier.' : 'Es können mehr gewesen sein: Der Bericht hat Lücken.',
    };
  }
  if (!complete) {
    return { tone: 'unknown', title: 'Keine Probleme bemerkt, aber mit Lücken', sub: 'Für einen Teil der Zeit gibt es keine Daten.' };
  }
  return { tone: 'ok', title: r.final ? 'Eine ruhige Woche' : 'Bis jetzt eine ruhige Woche', sub: 'Es gab keine Probleme.' };
}

// ── Data volume ──────────────────────────────────────────────────────────

export const measuredRouters = (r: WeeklyReport): WeeklyRouter[] => r.routers.filter(x => x.rx !== null);

function weekSeconds(r: WeeklyReport): number {
  return ((utc(r.end).getTime() - utc(r.start).getTime()) / DAY_MS + 1) * 86_400;
}

/**
 * Change of the download against the week before in percent; null unless both
 * weeks are over and were measured (almost) completely for this router.
 */
export function downloadChange(r: WeeklyReport, x: WeeklyRouter, weeks: WeeklyReport[]): number | null {
  const start = new Date(utc(r.start).getTime() - 7 * DAY_MS).toISOString().slice(0, 10);
  const before = weeks.find(w => w.start === start);
  const old = before?.routers.find(o => o.id === x.id);
  if (!r.final || !before?.final || !old?.rx || x.rx === null) return null;
  if (Math.min(x.wan_s / weekSeconds(r), old.wan_s / weekSeconds(before)) < COMPLETE) return null;
  return Math.round((x.rx / old.rx - 1) * 100);
}

export function changeText(change: number | null): string {
  if (change === null) return '';
  if (Math.abs(change) < 5) return 'etwa so viel wie in der Woche davor';
  return `${num(Math.abs(change))} % ${change > 0 ? 'mehr' : 'weniger'} Download als in der Woche davor`;
}

export function volumeText(x: WeeklyRouter): string {
  return `${formatBytes(x.rx)} geladen, ${formatBytes(x.tx)} gesendet`;
}

/** "Handy", "Gerät von Espressif" or "Gerät ohne Namen". */
export const deviceName = (d: { name: string | null; vendor?: string | null }): string =>
  d.name ?? (d.vendor ? `Gerät von ${d.vendor}` : 'Gerät ohne Namen');
