/**
 * HappenedCard — "Was ist passiert?" in "Einfach": the last days in plain
 * sentences. Raw lines of a router never show here; they are in "Experte"
 * under "Protokoll".
 */

import React, { useMemo, useState } from 'react';
import { ErrorNote } from '../brand/Controls';
import { plainError } from '../brand/plainError';
import type { LogApi } from './logApi';
import { allDays, clock, cursorTime, dayGroups, dayList, entryNote, firstHits, foldPlain, plainTitle, PLAIN_SOURCES, Q_MAX, routerOf, type Entry } from './logModel';
import { useLogPage, useSettled } from './useLogPage';

const FIRST = 8;
const DAYS: ReadonlyArray<readonly [number, string]> = [[1, 'Heute'], [7, '7 Tage'], [30, '30 Tage']];
const SIGN = { info: '·', warning: '!', critical: '✕' } as const;
const TONE = { info: 'unknown', warning: 'warn', critical: 'bad' } as const;

/** Both questions of the card as one: the calm sources in full, of the routers only what went wrong. */
export function plainApi(api: LogApi): LogApi {
  return {
    ...api,
    page: async (q, now, limit) => {
      const [calm, routers] = await Promise.all([
        firstHits(c => api.page({ ...q, sources: PLAIN_SOURCES }, now, limit, c)),
        firstHits(c => api.page({ ...q, sources: ['router_log'], severity: 'warning' }, now, limit, c)),
      ]);
      // Behind the older end of a cut list something could be missing: leave that part out of the other one, too.
      const cut = Math.max(cursorTime(calm.nextCursor), cursorTime(routers.nextCursor));
      return {
        ...calm,
        entries: [...calm.entries, ...routers.entries].filter(e => e.ts >= cut).sort((a, b) => b.ts - a.ts),
        nextCursor: calm.nextCursor ?? routers.nextCursor,
        damagedDays: allDays([calm.damagedDays, routers.damagedDays]),
      };
    },
  };
}

export function HappenedBody({ entries, now }: { entries: readonly Entry[]; now: number }) {
  const [all, setAll] = useState(false);
  const rows = foldPlain(entries, now);
  const count = new Map(rows.map(r => [r.entry.id, r.count]));
  const shown = all ? rows : rows.slice(0, FIRST);
  return (
    <>
      {dayGroups(shown.map(r => r.entry), now).map(([day, list]) => (
        <div key={day}>
          <h3 className="change-day">{day}</h3>
          <ul className="simple-list">
            {list.map(e => {
              const times = count.get(e.id) ?? 1;
              const sub = [routerOf(e), e.source === 'internet_log' ? entryNote(e, now) : '', times > 1 ? `${times}-mal` : ''].filter(Boolean).join(' · ');
              return (
                <li key={e.id} className={`happened-row simple-tone--${TONE[e.severity]}`}>
                  <span className="simple-sign" aria-hidden="true">{SIGN[e.severity]}</span>
                  <div className="change-text">
                    <div className="change-title">{plainTitle(e)}</div>
                    <div className="change-sub">{clock(e.ts)} Uhr{sub && ` · ${sub}`}</div>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
      {rows.length > FIRST && (
        <button type="button" className="simple-link" aria-expanded={all} onClick={() => setAll(a => !a)}>
          {all ? 'Weniger anzeigen' : `Alle ${rows.length} anzeigen`}
        </button>
      )}
    </>
  );
}

export function HappenedCard({ api }: { api: LogApi }) {
  const [days, setDays] = useState(7);
  const [problems, setProblems] = useState(false);
  const [typed, setTyped] = useState('');
  const words = useSettled(typed.trim());
  const both = useMemo(() => plainApi(api), [api]);
  const question = useMemo(() => ({ days, words, group: '', router: '', severity: problems ? 'warning' as const : 'info' as const }), [days, words, problems]);
  const { page, entries, error, reload } = useLogPage(both, question, 200);
  const now = Date.now();
  return (
    <section className="simple-card happened">
      <h2>Was ist passiert?</h2>
      <div className="view-switch" role="group" aria-label="Zeitraum">
        {DAYS.map(([d, label]) => (
          <button key={d} type="button" className={`view-switch__btn${d === days ? ' active' : ''}`} aria-pressed={d === days} onClick={() => setDays(d)}>{label}</button>
        ))}
      </div>
      <label className="simple-search">
        <input type="search" aria-label="Suchen, was passiert ist" placeholder="Suchen, zum Beispiel Internet" maxLength={Q_MAX} value={typed} onChange={e => setTyped(e.target.value)} />
      </label>
      <label className="happened-only"><input type="checkbox" checked={problems} onChange={e => setProblems(e.target.checked)} /> Nur Probleme</label>
      {error !== null && <ErrorNote error={plainError(error)} onRetry={reload} />}
      {!page && error === null && <p className="simple-note" role="status">Wird geladen …</p>}
      {page && entries.length === 0 && (
        <p className="simple-note" role="status">{page.nextCursor ? 'Es ist noch nicht alles durchsucht. Wähle eine kürzere Zeit.' : words ? 'Nichts gefunden.' : page.damagedDays.length > 0 ? 'Was sich lesen lässt, zeigt nichts Besonderes.' : problems ? 'Keine Probleme in dieser Zeit.' : 'In dieser Zeit ist nichts Besonderes passiert.'}</p>
      )}
      {page && page.damagedDays.length > 0 && (
        <p className="simple-note" role="note">{`Hier kann etwas fehlen: Ein Teil der gespeicherten Meldungen lässt sich nicht lesen. Betroffene Tage: ${dayList(page.damagedDays)}.`}</p>
      )}
      {page && <HappenedBody key={`${days}-${problems}-${words}`} entries={entries} now={now} />}
      {page?.nextCursor && entries.length > 0 && <p className="simple-note">Es gab noch mehr. Wähle eine kürzere Zeit oder suche nach einem Wort.</p>}
      <details className="simple-help">
        <summary>Gut zu wissen</summary>
        <p>Hier stehen Änderungen am Netz, Ausfälle, Hinweise zur Sicherheit und Probleme, die deine Router gemeldet haben. Alles andere findest du in „Experte“ unter „Protokoll“.</p>
        {page && !page.recording && <p>Meldungen der Router fehlen noch, weil sie nicht aufgehoben werden. Einschalten kannst du das in „Experte“ unter „Protokoll“.</p>}
      </details>
    </section>
  );
}
