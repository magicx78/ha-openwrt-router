/**
 * InternetLogCard — how often and how long the internet was gone, with a file
 * for the provider. In "Einfach" as a card of the page, in "Experte" on the
 * tab "Alarme" with more numbers.
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { saveBlob } from '../utils/saveBlob';
import type { InternetReport, LoadInternetLog } from './ilTypes';
import {
  CAUSE_TEXT, PERIODS, dateTime, durationText, fileName, notCountedText, otherText, outageLength, outageWhen,
  percentText, rangeText, reportCsv, reportHtml, responseRow, responseSummary, startsLater, summaryText,
} from './ilLogic';

const FIRST = 5;

interface BodyProps { report: InternetReport; days: number; expert: boolean }

/** The loaded report; split off so tests can render it without a request. */
export function InternetLogBody({ report, days, expert }: BodyProps) {
  const [all, setAll] = useState(false);
  const [saved, setSaved] = useState(false);
  const outages = [...report.outages].reverse();
  const others = [...report.others].reverse();
  const notCounted = notCountedText(report);
  const save = (kind: 'html' | 'csv') => {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    const text = kind === 'csv' ? reportCsv(report, tz) : reportHtml(report, tz);
    saveBlob(new Blob([text], { type: `text/${kind};charset=utf-8` }), fileName(report, tz, kind));
    setSaved(true);
  };
  return (
    <>
      <p className="ilog__summary">{summaryText(report)}</p>
      {report.recording_since != null && startsLater(report, days, Date.now()) && (
        <p className="ilog__note">Aufgezeichnet wird erst seit {dateTime(report.recording_since)}.</p>
      )}
      {notCounted && <p className="ilog__note">{notCounted}</p>}
      {responseSummary(report.response) && <p className="ilog__note">{responseSummary(report.response)}</p>}
      {expert && (
        <dl className="ilog__facts">
          <div><dt>Verfügbar (gemessene Zeit)</dt><dd>{percentText(report)}</dd></div>
          <div><dt>Längster Ausfall</dt><dd>{report.outage_count ? durationText(report.longest_s) : '—'}</dd></div>
          <div><dt>Gemessen</dt><dd>{report.online_s + report.offline_s > 0 ? durationText(report.online_s + report.offline_s) : '—'}</dd></div>
        </dl>
      )}
      {outages.length > 0 && (
        <ul className="ilog__list">
          {(all ? outages : outages.slice(0, FIRST)).map(o => (
            <li key={o.start}>
              <span className="ilog__when">{outageWhen(o)}</span>
              <span className="ilog__length">{outageLength(o)}</span>
              <span className="ilog__cause">{CAUSE_TEXT[o.cause]}</span>
            </li>
          ))}
        </ul>
      )}
      {outages.length > FIRST && (
        <button type="button" className="ilog__btn" aria-expanded={all} onClick={() => setAll(a => !a)}>
          {all ? 'Weniger anzeigen' : `Alle ${outages.length} Ausfälle anzeigen`}
        </button>
      )}
      {expert && others.length > 0 && (
        <details className="ilog__others">
          <summary>Nicht gezählte Zeiten ({others.length})</summary>
          <ul className="ilog__list">
            {others.map(o => (
              <li key={`${o.start}-${o.code}`}>
                <span className="ilog__when">{rangeText(o.start, o.end)}</span>
                <span className="ilog__length">{durationText(o.end - o.start)}</span>
                <span className="ilog__cause">{otherText(o)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {expert && report.response && report.response.days.length > 0 && (
        <details className="ilog__others">
          <summary>Antwortzeit je Tag ({report.response.days.length})</summary>
          <div className="ilog__scroll">
            <table className="ilog__table">
              <thead><tr><th>Tag</th><th>Schnitt</th><th>Spanne</th><th>Ohne Antwort</th></tr></thead>
              <tbody>
                {[...report.response.days].reverse().map(responseRow).map(d => (
                  <tr key={d.day}><td>{d.day}</td><td>{d.avg}</td><td>{d.range}</td><td>{d.missed}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
      {report.until > report.from && (
        <div className="ilog__files">
          <button type="button" className="ilog__btn btn-go" onClick={() => save('html')}>Datei für den Anbieter speichern</button>
          {expert && <button type="button" className="ilog__btn" onClick={() => save('csv')}>Als Tabelle (CSV)</button>}
        </div>
      )}
      <p className="ilog__note" role="status">
        {saved
          ? 'Datei erstellt. Du findest sie bei deinen Downloads. Zum Ausdrucken oder als PDF: Datei öffnen und drucken.'
          : 'Die Datei entsteht auf diesem Gerät. Darin stehen nur Zeiten und Gründe, keine Namen, Adressen oder Geräte.'}
      </p>
    </>
  );
}

interface Props {
  load: LoadInternetLog;
  /** Time of the shown snapshot: a new one reloads the log, at most once a minute. */
  refreshKey: string;
  expert?: boolean;
}

export function InternetLogCard({ load, refreshKey, expert = false }: Props) {
  const [days, setDays] = useState(30);
  const [loaded, setLoaded] = useState<{ days: number; report: InternetReport } | null>(null);
  const [failed, setFailed] = useState(false);
  const run = useRef(0);
  const minute = Math.floor((Date.parse(refreshKey) || 0) / 60_000);

  const fetchReport = useCallback(() => {
    const mine = ++run.current;
    load(days).then(
      report => { if (mine === run.current) { setLoaded({ days, report }); setFailed(false); } },
      () => { if (mine === run.current) setFailed(true); },
    );
  }, [load, days]);
  useEffect(() => {
    fetchReport();
    return () => { run.current += 1; };
  }, [fetchReport, minute]);

  const report = loaded?.days === days ? loaded.report : null;
  return (
    <section className={`ilog ${expert ? 'ilog--expert' : 'simple-card'}`}>
      <h2>Internet-Protokoll</h2>
      <div className="view-switch ilog__periods" role="group" aria-label="Zeitraum">
        {PERIODS.map(([d, label]) => (
          <button
            key={d}
            type="button"
            className={`view-switch__btn${d === days ? ' active' : ''}`}
            aria-pressed={d === days}
            onClick={() => setDays(d)}
          >
            {label}
          </button>
        ))}
      </div>
      {failed && (
        <p className="ilog__note" role="status">
          {report ? 'Nicht aktualisiert, du siehst den letzten Stand. ' : 'Das Protokoll konnte nicht geladen werden. '}
          <button type="button" className="ilog__btn btn-go" onClick={fetchReport}>Erneut versuchen</button>
        </p>
      )}
      {report && <InternetLogBody key={days} report={report} days={days} expert={expert} />}
      {!report && !failed && <p className="ilog__note" role="status">Wird geladen …</p>}
    </section>
  );
}
