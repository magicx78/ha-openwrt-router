/**
 * logModel.ts — the log page without React: what the answer of
 * /api/openwrt_router/log means, in words, and how it is searched and saved
 * (docs/log.md). A mark is one of the Time Machine's; what only the log has is
 * under `log`.
 */

import type { ChangeRow } from '../changes/changeApi';
import { changeTitle, dayText } from '../changes/changeText';
import { TITLE_TEXT } from '../enterprise/timemachine/tmTexts.ts';
import { detailText, parseMark, titleOf } from '../enterprise/timemachine/tmLogic.ts';
import type { Mark, Severity } from '../enterprise/timemachine/tmTypes';
import { CAUSE_TEXT, durationText } from '../internetlog/ilLogic';
import type { CsvCell } from '../utils/csv';
import { countLabel } from '../utils/format';
import { FIELD_NAME, LOG_TITLE } from './logTexts';

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Obj) : {});
const text = (v: unknown): string | null => (typeof v === 'string' && v !== '' ? v : null);
const number = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

/** What only an entry of the log has; empty for the marks of the Time Machine. */
export interface LogPart {
  program: string | null;
  fields: Array<[string, string]>;
  count: number;
  last: number | null;
  aboutDevice: boolean;
  estimated: boolean;
  received: boolean;
  /** A change (docs/changes.md): what changeTitle needs. */
  change: Pick<ChangeRow, 'action' | 'name' | 'before' | 'after' | 'origin' | 'ok'> | null;
}

export interface Entry extends Mark { log: LogPart }

export interface SourceState { id: string; state: string }

export interface LogPage {
  entries: Entry[];
  sources: SourceState[];
  routers: Array<{ id: string; name: string }>;
  nextCursor: string | null;
  truncated: boolean;
  /** UTC days of which a part cannot be read, newest first. Not the same as `nextCursor`: no further page brings it. */
  damagedDays: string[];
  /** Router messages are being kept. */
  recording: boolean;
}

export interface LogSettings {
  enabled: boolean;
  presence: boolean;
  assistant: boolean;
  since: number | null;
  /** null: nobody can look right now, which is not the same as nothing. */
  bytes: number | null;
  oldestDay: string | null;
  problem: string | null;
  /** Everything that is wrong, each with its own sentence: write_failed, settings_not_stored, mapping_lost, not_deleted, router_gone. */
  problems: string[];
  /** Switches that are off now but not proven to be stored as off: a restart may find them on. */
  notStored: LogSwitch[];
  /** Entries up to this day (ISO) can no longer be matched to a device; null when all can. */
  unmappedUntil: string | null;
  receiving: boolean;
  /** How many rows the last "delete one device" removed. */
  deleted: number | null;
  /** False: older entries of the device may be left that nobody can find any more. */
  complete: boolean;
}

export type LogSwitch = 'enabled' | 'presence' | 'assistant';

export interface LogQuery {
  days: number;
  group: string;
  router: string;
  severity: 'info' | 'warning' | 'critical';
  words: string;
}

export const DEFAULT_QUERY: LogQuery = { days: 1, group: '', router: '', severity: 'info', words: '' };

export const PERIODS: ReadonlyArray<readonly [number, string]> = [
  [1, '24 Stunden'], [7, '7 Tage'], [30, '30 Tage'], [90, '90 Tage'],
];

/** The sources as somebody looks for them, not as they are stored. */
export const LOG_GROUPS: ReadonlyArray<{ id: string; label: string; sources: readonly string[] }> = [
  { id: 'routers', label: 'Router-Meldungen', sources: ['router_log'] },
  { id: 'events', label: 'Störungen und Ereignisse', sources: ['ni_events', 'ni_incidents', 'tm_index', 'tm_refs'] },
  { id: 'internet', label: 'Internet-Ausfälle', sources: ['internet_log'] },
  { id: 'changes', label: 'Änderungen', sources: ['changes'] },
  { id: 'security', label: 'Sicherheit', sources: ['security_timeline'] },
  { id: 'config', label: 'Konfiguration und Verwaltung', sources: ['config_versions', 'core_audit'] },
  { id: 'own', label: 'Meldungen der Integration', sources: ['integration_log'] },
];

export const groupOf = (source: string) => LOG_GROUPS.find(g => g.sources.includes(source)) ?? null;

export const SEVERITY_LABEL: Record<Severity, string> = { info: 'Info', warning: 'Warnung', critical: 'Kritisch' };

// ── The answer ───────────────────────────────────────────────────────────

function fieldText(name: string, value: unknown): string | null {
  if (name === 'user') return value === 'root' ? 'root' : 'ein anderer Name';
  if (name === 'from') return 'aus deinem Netz';
  return typeof value === 'string' || typeof value === 'number' ? String(value) : null;
}

function parseLog(source: string, raw: unknown): LogPart {
  const l = obj(raw);
  const fields = Object.entries(obj(l.fields)).flatMap(([k, v]): Array<[string, string]> => {
    const shown = fieldText(k, v);
    return shown === null || !FIELD_NAME[k] ? [] : [[FIELD_NAME[k], shown]];
  });
  return {
    program: text(l.program), fields, count: Math.max(1, number(l.count) ?? 1), last: number(l.last),
    aboutDevice: l.about_device === true, estimated: l.estimated === true, received: l.received === true,
    change: source !== 'changes' ? null : {
      action: text(l.action) ?? '', name: text(l.name) ?? '', before: l.before ?? null, after: l.after ?? null,
      origin: text(l.origin) ?? '', ok: l.ok !== false,
    },
  };
}

export function parseEntry(raw: unknown): Entry | null {
  const mark = parseMark(raw);
  return mark && { ...mark, log: parseLog(mark.source, obj(raw).log) };
}

const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);

export function parsePage(raw: unknown): LogPage {
  const b = obj(raw);
  return {
    entries: list(b.marks).map(parseEntry).filter((e): e is Entry => e !== null),
    sources: list(b.sources).map(obj).flatMap(s => (text(s.id) ? [{ id: text(s.id)!, state: text(s.state) ?? '' }] : [])),
    routers: list(b.routers).map(obj).flatMap(r => (text(r.id) ? [{ id: text(r.id)!, name: text(r.name) ?? 'Router ohne Namen' }] : [])),
    nextCursor: text(b.next_cursor), truncated: b.truncated === true, recording: b.recording === true,
    damagedDays: allDays(list(b.sources).map(s => list(obj(s).damaged_days).filter((d): d is string => typeof d === 'string' && /^\d{4}-\d\d-\d\d$/.test(d)))),
  };
}

/** The days of several pages or sources, each once, newest first. */
export const allDays = (lists: ReadonlyArray<readonly string[]>): string[] => [...new Set(lists.flat())].sort().reverse();

/** "2026-12-30" as the page writes a date. */
export const dayLabel = (iso: string): string => new Date(`${iso}T12:00:00Z`).toLocaleDateString('de-DE');

/** "30.12.2026, 28.12.2026"; the newest four and how many more when it gets long. */
export function dayList(days: readonly string[]): string {
  if (days.length <= 5) return days.map(dayLabel).join(', ');
  return `${days.slice(0, 4).map(dayLabel).join(', ')} und ${days.length - 4} weitere`;
}

export function parseSettings(raw: unknown): LogSettings {
  const b = obj(raw);
  return {
    enabled: b.enabled === true, presence: b.presence === true, assistant: b.assistant === true, since: number(b.since),
    bytes: b.bytes === null ? null : number(b.bytes) ?? 0, oldestDay: text(b.oldest_day), problem: text(b.problem), receiving: b.receiving === true,
    // An older server only says `problem`, and means the rows by it.
    problems: Array.isArray(b.problems) ? list(b.problems).filter((p): p is string => typeof p === 'string') : b.problem ? ['write_failed'] : [],
    notStored: list(b.not_stored).filter((n): n is LogSwitch => n === 'enabled' || n === 'presence' || n === 'assistant'),
    unmappedUntil: text(b.unmapped_until),
    deleted: number(b.deleted), complete: b.complete !== false,
  };
}

/**
 * The sentence for a change of a switch that the server did not store (codes `not_stored`, `on_unclear`), else undefined.
 * Off holds at once and only the storing failed; on was not done at all. `on_unclear`: off now, but the file may say on.
 */
export function changeFailedText(err: unknown, on: boolean): string | undefined {
  const code = err && typeof err === 'object' ? (err as { code?: unknown }).code : undefined;
  if (code === 'on_unclear') {
    return 'Nicht eingeschaltet, aber unklar gespeichert: Nach einem Neustart von Home Assistant kann es trotzdem an sein. Home Assistant nimmt es zurück, sobald der Speicher wieder geht. Bis dahin steht hier ein Hinweis.';
  }
  if (code !== 'not_stored') return undefined;
  return on
    ? 'Nicht eingeschaltet: Home Assistant konnte die Einstellung nicht speichern. Prüfe, ob auf dem Speicher von Home Assistant noch Platz ist.'
    : 'Jetzt ausgeschaltet, aber nicht gespeichert. Nach einem Neustart von Home Assistant kann es wieder an sein.';
}

/** The sentence for a deletion the server did not confirm (codes `files_left`, `may_return`), else undefined. */
export function deleteFailedText(err: unknown): string | undefined {
  const code = err && typeof err === 'object' ? (err as { code?: unknown }).code : undefined;
  if (code === 'files_left') return 'Nicht alles gelöscht: Ein Teil der Meldungen ließ sich nicht löschen und ist noch da. Versuche es noch einmal. Ist eine Datei beschädigt, hilft nur „Alles löschen“ oder warten, bis die Meldungen abgelaufen sind.';
  if (code === 'may_return') {
    return 'Gelöscht, aber noch nicht gespeichert. Nach einem Neustart von Home Assistant kann ein Teil wieder erscheinen. Prüfe, ob auf dem Speicher von Home Assistant noch Platz ist.';
  }
  return undefined;
}

// ── Words ────────────────────────────────────────────────────────────────

/** Is there a sentence for it, or only what the router wrote? */
export const isKnown = (e: Entry): boolean => e.code !== 'message';

const changeRow = (kind: string, c: NonNullable<LogPart['change']>): ChangeRow => ({
  ...c, id: '', ts: 0, kind, detail: {}, bands: [], routers: [], refs: [], user: null, status: 'final', confirm: false,
  undo_of: null, undone_at: null, redo: null, redo_confirm: false,
});

export function entryTitle(e: Entry): string {
  switch (e.source) {
    case 'router_log':
    case 'integration_log':
      if (isKnown(e)) return LOG_TITLE[e.code ?? ''] ?? e.text ?? 'Meldung ohne Text';
      return e.text ?? 'Meldung ohne Text';
    case 'changes': return e.log.change ? changeTitle(changeRow(e.code ?? '', e.log.change)) : 'Einstellung am Router geändert';
    case 'internet_log': return e.endState === 'open' ? 'Das Internet ist weg' : 'Das Internet war weg';
    default: return titleOf(e);
  }
}

/** The same for somebody who does not know the words of a router: never a raw line. */
export function plainTitle(e: Entry): string {
  if (e.source === 'router_log' && !isKnown(e)) return e.severity === 'critical' ? 'Der Router meldet einen schweren Fehler' : 'Der Router meldet einen Fehler';
  if (e.source === 'ni_incidents') return e.kind === 'incident_resolved' ? `Behoben: ${titleOf({ ...e, source: '' })}` : titleOf({ ...e, source: '' });
  return entryTitle(e);
}

export const routerOf = (e: Entry): string => e.routerName ?? (e.fleet ? '' : 'Router unbekannt');

export function clock(ts: number, seconds = false): string {
  return new Date(ts * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit', ...(seconds ? { second: '2-digit' } : {}) });
}

/** "12-mal, zuletzt 14:05"; '' for a single one. */
export function repeatText(e: Entry): string {
  if (e.log.count < 2) return '';
  return e.log.last !== null ? `${e.log.count}-mal, zuletzt ${clock(e.log.last)}` : `${e.log.count}-mal`;
}

/** How long, why, on which device: one short line below the title. */
export function entryNote(e: Entry, nowMs: number): string {
  if (e.source === 'internet_log') {
    const length = durationText(e.params.offline_s ?? 0);
    return [length, e.code === 'wan' || e.code === 'no_answer' ? CAUSE_TEXT[e.code] : ''].filter(Boolean).join(' · ');
  }
  if (e.source === 'changes') return e.log.change?.ok === false ? 'Der Router hat es nicht bestätigt' : '';
  if (e.source === 'router_log' || e.source === 'integration_log') {
    return e.clientName ? `Gerät: ${e.clientName}` : e.log.aboutDevice ? 'Gerät nicht mehr bekannt' : '';
  }
  return detailText(e, nowMs) ?? '';
}

/** Everything that is known, for the part that opens. */
export function entryFacts(e: Entry): Array<[string, string]> {
  const { log } = e;
  const local = (ts: number) => new Date(ts * 1000).toLocaleString('de-DE');
  return [
    ['Zeit', `${local(e.ts)}${log.estimated ? ' (geschätzt, der Router hatte noch keine Uhrzeit)' : ''}`],
    ...(log.last !== null ? [['Zuletzt', local(log.last)] as [string, string]] : []),
    ...(log.program ? [['Programm', log.program] as [string, string]] : []),
    ...log.fields,
    ...(log.received ? [['Weg', 'über das Netz empfangen, der Absender ist nicht bewiesen'] as [string, string]] : []),
    ['Kennung', e.titleKey],
  ];
}

export const dayGroups = (entries: readonly Entry[], nowMs: number): Array<[string, Entry[]]> => {
  const days: Array<[string, Entry[]]> = [];
  for (const e of entries) {
    const day = dayText(e.ts, nowMs);
    if (days[days.length - 1]?.[0] === day) days[days.length - 1][1].push(e);
    else days.push([day, [e]]);
  }
  return days;
};

/** How many of the loaded entries each group has; groups without any stay out. */
export const groupCounts = (entries: readonly Entry[]): Array<{ id: string; label: string; count: number }> =>
  LOG_GROUPS.map(g => ({ id: g.id, label: g.label, count: entries.filter(e => g.sources.includes(e.source)).length })).filter(g => g.count > 0);

const NOT_THERE: Record<string, string> = { unreadable: 'gerade nicht lesbar', off: 'ausgeschaltet' };

/** What is missing in the list, by name: "Sicherheit (ausgeschaltet)". */
export function missingText(sources: readonly SourceState[]): string {
  const seen = new Map<string, string>();
  for (const s of sources) {
    const group = groupOf(s.id);
    const why = NOT_THERE[s.state];
    // a group with one readable source still has something to show
    if (group && why && !sources.some(o => o.id !== s.id && group.sources.includes(o.id) && !NOT_THERE[o.state])) seen.set(group.label, why);
  }
  return [...seen].map(([label, why]) => `${label} (${why})`).join(', ');
}

// ── Searching ────────────────────────────────────────────────────────────

const CHANGE_KINDS = [
  'wifi', 'service', 'tunnel', 'ddns', 'vpn.access', 'port', 'port.rule', 'internet', 'vpn.device', 'wifi.channel', 'wifi.width',
  'dhcp.fixed', 'dhcp.range', 'wifi.password', 'wifi.reload', 'service.restart', 'router.reboot', 'router.firmware', 'router.owut',
  'router.replace', 'firewall.rule', 'internet_pause.install', 'internet_pause.remove',
];

/** Every text the page can show for a key, in the page's language: the server only knows the keys. */
function* labels(): Generator<[string, string]> {
  for (const [code, label] of Object.entries(LOG_TITLE)) yield [`router_log.${code}`, label];
  for (const kind of CHANGE_KINDS) {
    const say = (before: unknown, after: unknown) => changeTitle(changeRow(kind, { action: '', name: 'x', before, after, origin: '', ok: true }));
    yield [`changes.${kind}`, [say(true, false), say(false, true), say(null, {}), say({}, null)].join(' ')];
  }
  for (const cause of ['wan', 'no_answer'] as const) yield [`internet_log.${cause}`, `Das Internet war weg, ist weg. ${CAUSE_TEXT[cause]}`];
  yield* Object.entries(TITLE_TEXT);
}

export const wordsOf = (words: string): string[] => words.toLowerCase().split(/\s+/).filter(Boolean);

const MATCH_KEYS = 300;

/** For every word the keys whose text holds it, as the server takes them; '' when there is none. */
export function matchParam(words: string): string {
  const all = [...labels()].map(([key, label]) => [key, label.toLowerCase()] as const);
  let left = MATCH_KEYS;
  const parts = wordsOf(words).map(word => {
    const keys = word.length < 3 ? [] : all.filter(([, label]) => label.includes(word)).map(([key]) => key).slice(0, left);
    left -= keys.length;
    return keys.join(',');
  });
  return parts.some(Boolean) ? parts.join(';') : '';
}

/** A change has one key for "on" and "off": which one it was only shows in the finished sentence. */
export function fits(e: Entry, words: string): boolean {
  if (e.source !== 'changes') return true;
  const hay = [plainTitle(e), e.text, e.routerName, e.titleKey, e.log.change?.action, e.log.change?.name, JSON.stringify([e.log.change?.before, e.log.change?.after])].join(' ').toLowerCase();
  return wordsOf(words).every(w => hay.includes(w));
}

export const Q_MAX = 64;

/** Where the next page starts (seconds): everything newer was searched. */
export const cursorTime = (cursor: string | null): number => (cursor ? (Number(cursor.split(':')[0]) || 0) / 1000 : 0);

/** The server stops after a moment, even without a hit: go on until there is one or nothing is left. */
export async function firstHits(load: (cursor: string | null) => Promise<LogPage>, cursor: string | null = null, most = 20): Promise<LogPage> {
  let page = await load(cursor);
  const damaged = [page.damagedDays];
  for (let i = 1; i < most && page.entries.length === 0 && page.nextCursor; i++) {
    page = await load(page.nextCursor);
    damaged.push(page.damagedDays);
  }
  return { ...page, damagedDays: allDays(damaged) };
}

export function queryString(q: LogQuery & { sources?: readonly string[] }, nowMs: number, limit: number, cursor: string | null = null): string {
  const until = Math.floor(nowMs / 1000) + 1;
  const p = new URLSearchParams({ from: String(until - q.days * 86_400), until: String(until), limit: String(limit) });
  const sources = q.sources ?? groupById(q.group);
  if (sources) p.set('source', sources.join(','));
  if (q.router) p.set('router_id', q.router);
  if (q.severity !== 'info') p.set('min_severity', q.severity);
  const words = q.words.trim().slice(0, Q_MAX);
  if (words) {
    p.set('q', words);
    const match = matchParam(words);
    if (match) p.set('match', match);
  }
  if (cursor) p.set('cursor', cursor);
  return p.toString();
}

const groupById = (id: string) => LOG_GROUPS.find(g => g.id === id)?.sources ?? null;

// ── Saving ───────────────────────────────────────────────────────────────

export function entryTable(entries: readonly Entry[], nowMs: number): CsvCell[][] {
  return [
    ['Zeit', 'Zuletzt', 'Anzahl', 'Stufe', 'Router', 'Art', 'Meldung', 'Zusatz', 'Programm', 'Einzelheiten', 'Kennung'],
    ...entries.map((e): CsvCell[] => [
      new Date(e.ts * 1000).toLocaleString('sv-SE'), e.log.last !== null ? new Date(e.log.last * 1000).toLocaleString('sv-SE') : '', e.log.count,
      SEVERITY_LABEL[e.severity], routerOf(e), groupOf(e.source)?.label ?? e.source, entryTitle(e), entryNote(e, nowMs), e.log.program,
      e.log.fields.map(([k, v]) => `${k}: ${v}`).join(', '), e.titleKey,
    ]),
  ];
}

export function sizeText(bytes: number): string {
  if (bytes < 100_000) return `${Math.ceil(bytes / 1000)} KB`;
  return `${(bytes / 1_000_000).toLocaleString('de-DE', { maximumFractionDigits: 1 })} MB`;
}

export function deletedText(rows: number, complete = true): string {
  if (!complete) {
    return rows === 0
      ? 'Kein Eintrag gefunden. Ob ältere Einträge zu diesem Gerät gehören, lässt sich nicht mehr prüfen.'
      : `${countLabel(rows, 'Eintrag', 'Einträge')} gelöscht. Ob ältere Einträge zu diesem Gerät gehören, lässt sich nicht mehr prüfen.`;
  }
  return rows === 0 ? 'Zu diesem Gerät stand nichts im Protokoll.' : `${countLabel(rows, 'Eintrag', 'Einträge')} gelöscht.`;
}

// ── "Einfach" ────────────────────────────────────────────────────────────

/** What belongs to "Was ist passiert?": routine and technical notes stay in "Experte". */
export const PLAIN_SOURCES: readonly string[] = ['changes', 'internet_log', 'ni_incidents', 'security_timeline'];

/** Equal sentences of one router within a day become one. */
export function foldPlain(entries: readonly Entry[], nowMs: number): Array<{ entry: Entry; count: number }> {
  const rows = new Map<string, { entry: Entry; count: number }>();
  for (const entry of [...entries].sort((a, b) => b.ts - a.ts)) {
    const key = [dayText(entry.ts, nowMs), plainTitle(entry), routerOf(entry), entry.source === 'internet_log' ? entry.id : ''].join('|');
    const row = rows.get(key);
    if (row) row.count += entry.log.count;
    else rows.set(key, { entry, count: entry.log.count });
  }
  return [...rows.values()];
}
