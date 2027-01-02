/**
 * LogView — "Meldungen" of the tab "Protokoll" in "Experte": one list of what
 * routers, integration and modules reported, with search and filters
 * (docs/log.md). The settings are below the list.
 */

import React, { useMemo, useState } from 'react';
import { ErrorNote } from '../brand/Controls';
import { plainError } from '../brand/plainError';
import { FilterFold } from '../components/FilterFold';
import { CsvButton } from '../components/ListTools';
import { saveCsv } from '../utils/csv';
import { countLabel } from '../utils/format';
import type { LogApi } from './logApi';
import {
  clock, dayGroups, dayList, DEFAULT_QUERY, entryFacts, entryNote, entryTable, entryTitle, groupCounts, groupOf, LOG_GROUPS, missingText, PERIODS,
  firstHits, Q_MAX, repeatText, routerOf, SEVERITY_LABEL, type Entry, type LogQuery,
} from './logModel';
import { LogSettingsPanel } from './LogSettingsPanel';
import { useLogPage, useSettled } from './useLogPage';

const PAGE = 200;

export function LogRow({ e, now }: { e: Entry; now: number }) {
  const repeat = repeatText(e);
  const where = [routerOf(e), groupOf(e.source)?.label, e.log.program].filter(Boolean).join(' · ');
  const note = entryNote(e, now);
  return (
    <li className={`log-row log-row--${e.severity}`}>
      <details>
        <summary>
          <time dateTime={new Date(e.ts * 1000).toISOString()}>{clock(e.ts, true)}</time>
          <span className="log-row__main">
            <span className="log-row__title">
              {e.severity !== 'info' && <span className="log-row__level">{SEVERITY_LABEL[e.severity]}: </span>}
              {entryTitle(e)}
            </span>
            {(note || repeat) && <span className="log-row__note">{[note, repeat].filter(Boolean).join(' · ')}</span>}
            <span className="log-row__where">{where}</span>
          </span>
        </summary>
        <dl className="simple-facts log-row__facts">
          {entryFacts(e).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        </dl>
      </details>
    </li>
  );
}

export function LogView({ api }: { api: LogApi }) {
  const [query, setQuery] = useState<LogQuery>(DEFAULT_QUERY);
  const [typed, setTyped] = useState('');
  const words = useSettled(typed.trim());
  // The switches are below: a new recording or a deletion shows up here at once.
  const [stamp, setStamp] = useState(0);
  const seeking = useMemo<LogApi>(() => ({ ...api, page: (q, at, limit, from = null) => firstHits(c => api.page(q, at, limit, c), from) }), [api]);
  const question = useMemo(() => ({ ...query, words }), [query, words]);
  const { page, entries, loading, more, error, reload, loadMore } = useLogPage(seeking, question, PAGE, stamp);
  const now = Date.now();
  const set = (change: Partial<LogQuery>) => setQuery(q => ({ ...q, ...change }));
  const active = [query.group, query.router, query.severity !== 'info', query.days !== DEFAULT_QUERY.days].filter(Boolean).length;
  const missing = page ? missingText(page.sources) : '';
  const counts = groupCounts(entries);
  const routersOff = page !== null && !page.recording;

  return (
    <div className="log-view">
      <div className="view-header">
        <span className="view-title">Meldungen</span>
        <button type="button" className="diag-btn" disabled={loading} onClick={reload}>Aktualisieren</button>
      </div>
      <p className="log-hint">Was Router und Integration gemeldet haben, das Neueste oben. Die Liste kommt aus dem Speicher von Home Assistant, kein Router wird dafür gefragt.</p>
      {routersOff && (
        <p className="log-hint log-hint--off" role="note">Die Meldungen der Router werden noch nicht aufgehoben. Einschalten kannst du das unten unter „Aufzeichnung“.</p>
      )}
      <div className="log-tools" role="search">
        <input type="search" className="log-search" aria-label="Protokoll durchsuchen" placeholder="Suchen: Wort, Programm, Router" maxLength={Q_MAX}
          value={typed} onChange={e => setTyped(e.target.value)} />
        <FilterFold active={active}>
          <select className="status-bar__select" aria-label="Zeitraum" value={query.days} onChange={e => set({ days: Number(e.target.value) })}>
            {PERIODS.map(([days, label]) => <option key={days} value={days}>{label}</option>)}
          </select>
          <select className="status-bar__select" aria-label="Router" value={query.router} onChange={e => set({ router: e.target.value })}>
            <option value="">Alle Router</option>
            {(page?.routers ?? []).map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
          <select className="status-bar__select" aria-label="Art der Meldung" value={query.group} onChange={e => set({ group: e.target.value })}>
            <option value="">Alle Arten</option>
            {LOG_GROUPS.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}
          </select>
          <select className="status-bar__select" aria-label="Stufe" value={query.severity} onChange={e => set({ severity: e.target.value as LogQuery['severity'] })}>
            <option value="info">Alle Stufen</option>
            <option value="warning">Ab Warnung</option>
            <option value="critical">Nur kritisch</option>
          </select>
        </FilterFold>
        {entries.length > 0 && <CsvButton onClick={() => saveCsv('protokoll', entryTable(entries, now))} />}
      </div>
      {error !== null && <ErrorNote error={plainError(error)} onRetry={reload} />}
      {page && counts.length > 1 && !query.group && (
        <div className="log-counts" role="group" aria-label="Anzahl je Art">
          {counts.map(c => <button key={c.id} type="button" className="filter-btn" onClick={() => set({ group: c.id })}>{c.label} <b>{c.count}</b></button>)}
        </div>
      )}
      <p className="log-hint" role="status">
        {!page ? (loading ? 'Wird geladen …' : '')
          : entries.length === 0 && page.nextCursor ? 'Bis hierher nichts gefunden, es ist noch nicht alles durchsucht.'
          : entries.length === 0 ? (words || active ? 'Nichts gefunden. Nimm einen längeren Zeitraum oder weniger Filter.' : page.damagedDays.length > 0 ? 'In dieser Zeit gibt es keine Meldung, die sich lesen lässt.' : 'In dieser Zeit gab es keine Meldung.')
            : `${countLabel(entries.length, 'Eintrag', 'Einträge')}${page.nextCursor ? ', es gibt noch ältere' : ''}`}
      </p>
      {page && page.damagedDays.length > 0 && (
        <p className="log-hint log-hint--off" role="note">{`Nicht vollständig: Ein Teil der gespeicherten Meldungen lässt sich nicht lesen. Liste und Zahlen enthalten nur den lesbaren Teil. Betroffene Tage (Weltzeit, UTC): ${dayList(page.damagedDays)}.`}</p>
      )}
      {missing && <p className="log-hint" role="note">{`Fehlt in der Liste: ${missing}.`}</p>}
      {dayGroups(entries, now).map(([day, rows]) => (
        <section key={day} aria-label={day}>
          <h3 className="log-day">{day}</h3>
          <ol className="log-list">{rows.map(e => <LogRow key={e.id} e={e} now={now} />)}</ol>
        </section>
      ))}
      {page?.nextCursor && (
        <button type="button" className="diag-btn log-more" disabled={more || loading} onClick={loadMore}>{more ? 'Wird geladen …' : entries.length === 0 ? 'Weiter suchen' : 'Ältere laden'}</button>
      )}
      <LogSettingsPanel api={api} onChanged={() => setStamp(n => n + 1)} />
    </div>
  );
}
