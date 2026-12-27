/**
 * ilLogic.ts — the internet log in words, and the files made from it.
 *
 * Pure logic, no React. Time without a measurement and time without an answer
 * from the main router are always named separately: neither is an outage nor
 * "the internet worked". The files are built here in the browser; they carry
 * times and causes only, no address, name or router.
 */

import type { ResponseDay, ResponseReport, InternetReport, OtherSpan, Outage } from './ilTypes';
import { countLabel, num } from '../utils/format';

export const PERIODS: ReadonlyArray<readonly [number, string]> = [
  [7, '7 Tage'], [30, '30 Tage'], [90, '90 Tage'], [365, '1 Jahr'],
];

/** Rough, for reading: "unter 1 Min.", "12 Min.", "3 Std. 5 Min.", "2 Tage 4 Std.". */
export function durationText(seconds: number): string {
  const min = Math.round(seconds / 60);
  if (seconds < 60) return 'unter 1 Min.';
  if (min < 60) return `${min} Min.`;
  const h = Math.floor(min / 60);
  if (h < 24) return min % 60 ? `${h} Std. ${min % 60} Min.` : `${h} Std.`;
  const d = Math.floor(h / 24);
  const days = countLabel(d, 'Tag', 'Tage');
  return h % 24 ? `${days} ${h % 24} Std.` : days;
}

/** Exact, for the files: h:mm:ss. */
export function durationExact(seconds: number): string {
  const s = Math.round(seconds);
  const two = (n: number) => String(n).padStart(2, '0');
  return `${Math.floor(s / 3600)}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}`;
}

export function dateTime(epoch: number, timeZone?: string, seconds = false): string {
  return new Date(epoch * 1000).toLocaleString('de-DE', {
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
    ...(seconds ? { second: '2-digit' } : {}), timeZone,
  });
}

/** "27.12.2026, 11:00 bis 11:10"; the date again only when it is another day. */
export function rangeText(start: number, end: number, timeZone?: string, least = false): string {
  const [a, b] = [dateTime(start, timeZone), dateTime(end, timeZone)];
  const day = (s: string) => s.slice(0, 10);
  return `${a} bis ${least ? 'mindestens ' : ''}${day(a) === day(b) ? b.slice(12) : b}`;
}

export const CAUSE_TEXT: Record<Outage['cause'], string> = {
  wan: 'Hauptrouter ohne Verbindung zum Anbieter',
  no_answer: 'Keine Antwort aus dem Internet',
};

const OTHER_TEXT: Record<string, string> = {
  unreachable: 'Hauptrouter antwortete nicht',
  restart: 'Hauptrouter startete neu',
  ha_off: 'Home Assistant lief nicht oder startete neu',
  gap: 'Keine Messung',
  no_test: 'Test ins Internet nicht möglich',
  unclear: 'Test ohne Antwort, aber es flossen Daten',
};
export const otherText = (o: Pick<OtherSpan, 'code' | 'state'>): string =>
  OTHER_TEXT[o.code] ?? (o.state === 'router' ? 'Hauptrouter nicht erreichbar' : 'Nicht gemessen');

/** True when the asked period begins before the recording. */
export function startsLater(r: InternetReport, days: number, nowMs: number): boolean {
  return r.recording_since != null && r.recording_since > nowMs / 1000 - days * 86_400 + 3600;
}

export const measuredSeconds = (r: InternetReport): number => r.online_s + r.offline_s;

export function summaryText(r: InternetReport): string {
  if (measuredSeconds(r) === 0) return 'Es gibt noch keine Messung.';
  if (r.outage_count === 0) return 'Kein Ausfall gemessen.';
  return `Das Internet war ${r.outage_count === 1 ? 'einmal' : `${r.outage_count}-mal`} weg, zusammen ${durationText(r.offline_s)}`;
}

/** What the numbers leave out; null when everything was measured. */
export function notCountedText(r: InternetReport): string | null {
  const parts = [
    ...(r.unmeasured_s > 0 ? [`${durationText(r.unmeasured_s)} nicht gemessen`] : []),
    ...(r.router_s > 0 ? [`${durationText(r.router_s)} Hauptrouter nicht erreichbar`] : []),
  ];
  return parts.length ? `${parts.join(', ')}. Diese Zeit zählt weder als Ausfall noch als „Internet lief“.` : null;
}

export function percentText(r: InternetReport): string {
  return r.availability_pct == null ? '—' : `${num(r.availability_pct, 2)} %`;
}

export function outageWhen(o: Outage, timeZone?: string): string {
  const lead = o.start_unknown ? 'spätestens ab ' : '';
  if (o.end == null) return `${lead}${dateTime(o.start, timeZone)}, dauert an`;
  return lead + rangeText(o.start, o.end, timeZone, o.end_unknown);
}

/** Seconds counted for the outage; "mindestens" when its limits are unknown. */
export function outageLength(o: Outage): string {
  return `${o.start_unknown || o.end_unknown ? 'mind. ' : ''}${durationText(o.offline_s)}`;
}

// ── Files ────────────────────────────────────────────────────────────────

export const METHOD =
  'Home Assistant prüft im Heimnetz bei jeder Abfrage der Router, meist einmal pro Minute, ob eine Verbindung '
  + 'ins Internet zustande kommt (TCP zu 8.8.8.8, Port 53). Ein Ausfall zählt erst, wenn mindestens zwei Prüfungen '
  + 'im Abstand von 20 Sekunden ohne Antwort bleiben oder der Router selbst keine Verbindung zum Anbieter meldet. Beginn und '
  + 'Ende sind so genau wie der Abstand der Prüfungen. Sehr kurze Ausfälle können fehlen. Zeiten ohne Messung und '
  + 'Zeiten, in denen der Router im Heimnetz nicht antwortete, stehen getrennt und zählen weder als Ausfall noch '
  + 'als verfügbare Zeit.';

const TITLE = 'Internet-Protokoll';

interface Row { kind: string; start: string; end: string; seconds: number; note: string }

function rows(r: InternetReport, tz: string): Row[] {
  const list: Array<[number, Row]> = [
    ...r.outages.map((o): [number, Row] => [o.start, {
      kind: 'Internet weg',
      start: dateTime(o.start, tz, true),
      end: o.end == null ? 'dauert an' : dateTime(o.end, tz, true),
      seconds: o.offline_s,
      note: [
        CAUSE_TEXT[o.cause],
        ...(o.start_unknown ? ['Beginn unbekannt, davor nicht gemessen'] : []),
        ...(o.end_unknown ? ['Ende unbekannt, danach nicht gemessen'] : []),
        // Longer than its counted time: parts of it were not measured or not the line's fault.
        ...(o.end != null && o.start >= r.from && o.end <= r.until && o.end - o.start - o.offline_s > 2
          ? ['Dauer ohne nicht gemessene Zeit'] : []),
        ...(o.start < r.from ? ['Dauer nur innerhalb des Zeitraums'] : []),
      ].join('; '),
    }]),
    ...r.others.map((o): [number, Row] => {
      const start = Math.max(o.start, r.from);
      const end = Math.min(o.end, r.until);
      return [start, {
        kind: o.state === 'router' ? 'Router nicht erreichbar' : 'Nicht gemessen',
        start: dateTime(start, tz, true), end: dateTime(end, tz, true), seconds: end - start, note: otherText(o),
      }];
    }),
  ];
  return list.sort((a, b) => a[0] - b[0]).map(([, row]) => row);
}

function facts(r: InternetReport, tz: string): Array<[string, string]> {
  return [
    ['Zeitraum', `${dateTime(r.from, tz)} bis ${dateTime(r.until, tz)}`],
    ['Zeitzone', tz],
    ['Ausfälle', String(r.outage_count)],
    ['Ausfallzeit zusammen', durationExact(r.offline_s)],
    ['Längster Ausfall', r.outage_count ? durationExact(r.longest_s) : '—'],
    ['Internet lief', durationExact(r.online_s)],
    ['Router nicht erreichbar', durationExact(r.router_s)],
    ['Nicht gemessen', durationExact(r.unmeasured_s)],
    ['Verfügbarkeit der gemessenen Zeit', percentText(r)],
  ];
}

/** For Excel and the like: UTF-8 with BOM, semicolons, CRLF. */
export function reportCsv(r: InternetReport, tz: string): string {
  const cell = (v: string | number) => (/[";\r\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
  const lines: Array<Array<string | number>> = [
    [TITLE], ...facts(r, tz), ['Messung', METHOD], [],
    ['Art', 'Beginn', 'Ende', 'Dauer (h:mm:ss)', 'Dauer in Sekunden', 'Hinweis'],
    ...rows(r, tz).map(x => [x.kind, x.start, x.end, durationExact(x.seconds), Math.round(x.seconds), x.note]),
  ];
  return `\uFEFF${lines.map(l => l.map(cell).join(';')).join('\r\n')}\r\n`;
}

const esc = (s: string): string =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

/** One page to read, print or save as PDF; opens without network access. */
export function reportHtml(r: InternetReport, tz: string): string {
  const all = rows(r, tz);
  const table = (list: Row[]) => `<table><thead><tr><th>Beginn</th><th>Ende</th><th>Dauer</th><th>Hinweis</th></tr></thead><tbody>${
    list.map(x => `<tr><td>${esc(x.start)}</td><td>${esc(x.end)}</td><td>${durationExact(x.seconds)}</td><td>${esc(x.note)}</td></tr>`).join('')
  }</tbody></table>`;
  const outages = all.filter(x => x.kind === 'Internet weg');
  const others = all.filter(x => x.kind !== 'Internet weg');
  return `<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${TITLE}</title>
<style>
body{font:15px/1.5 system-ui,sans-serif;max-width:820px;margin:32px auto;padding:0 20px}
h1{font-size:26px}h2{font-size:18px;margin-top:32px}
table{border-collapse:collapse;width:100%}th,td{text-align:left;vertical-align:top;padding:6px 10px 6px 0;border-bottom:1px solid}
td{font-variant-numeric:tabular-nums}td:not(:last-child){white-space:nowrap}tr{break-inside:avoid}
</style></head><body>
<h1>${TITLE}</h1>
<table><tbody>${facts(r, tz).map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`).join('')}</tbody></table>
<h2>Ausfälle</h2>
${outages.length ? table(outages) : `<p>${measuredSeconds(r) ? 'In der gemessenen Zeit gab es keinen Ausfall.' : 'Es gibt noch keine Messung.'}</p>`}
${others.length ? `<h2>Nicht gezählte Zeiten</h2>\n${table(others)}` : ''}
<h2>So wurde gemessen</h2>
<p>${esc(METHOD)}</p>
</body></html>
`;
}

export function fileName(r: InternetReport, tz: string, ext: string): string {
  const day = (t: number) => new Date(t * 1000).toLocaleDateString('sv-SE', { timeZone: tz });
  return `internet-protokoll_${day(r.from)}_${day(r.until)}.${ext}`;
}

const msText = (ms: number | null): string => (ms === null ? '—' : `${ms} ms`);

/** Share of the tests without an answer; never "0 %" with one missed. */
export function missedText(r: Pick<ResponseReport, 'tests' | 'missed'>): string {
  if (!r.tests) return '—';
  const pct = (100 * r.missed) / r.tests;
  if (r.missed > 0 && pct < 0.1) return 'unter 0,1 %';
  return `${pct.toLocaleString('de-DE', { maximumFractionDigits: 1 })} %`;
}

export function responseSummary(r: ResponseReport | undefined): string | null {
  if (!r || r.avg_ms === null) return null;
  const word = r.avg_ms <= 50 ? 'schnell' : r.avg_ms <= 120 ? 'normal' : 'langsam';
  return `Antwortzeit im Schnitt ${r.avg_ms} ms (${word}). Ohne Antwort: ${missedText(r)} der Prüfungen.`;
}

export function responseRow(d: ResponseDay): { day: string; avg: string; range: string; missed: string } {
  const [y, m, t] = d.day.split('-');
  return {
    day: `${t}.${m}.${y}`,
    avg: msText(d.avg_ms),
    range: d.min_ms === null || d.max_ms === null ? '—' : `${d.min_ms} bis ${d.max_ms} ms`,
    missed: missedText(d),
  };
}
