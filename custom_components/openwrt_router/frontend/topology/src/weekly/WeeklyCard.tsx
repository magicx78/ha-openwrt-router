/** WeeklyCard — the weekly report in the view "Einfach": plain words, one card. */

import React from 'react';
import { countLabel } from '../utils/format';
import type { WeeklyApi, WeeklyData, WeeklyReport } from './weeklyApi';
import { NotifySwitch, WeekSelect } from './WeeklyParts';
import { useWeekly } from './useWeekly';
import {
  changeText, deviceName, downloadChange, gapNotes, groupDetail, measuredRouters, plainTitle, volumeText, weeklyHeadline,
} from './weeklyModel';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
const FIRST = 5;

function Problems({ report }: { report: WeeklyReport }) {
  const groups = report.incidents?.groups.filter(g => g.severity !== 'info') ?? [];
  if (groups.length === 0) return null;
  const rest = groups.length - FIRST;
  return (
    <ul className="simple-list">
      {groups.slice(0, FIRST).map(g => (
        <li key={g.type} className={`simple-problem simple-tone--${g.severity === 'critical' ? 'bad' : 'warn'}`}>
          <span className="simple-sign" aria-hidden="true">{g.severity === 'critical' ? '✕' : '!'}</span>
          <div>
            <div className="simple-problem__title">{plainTitle(g.type)}</div>
            <div className="simple-problem__names">{groupDetail(g, report.final)}</div>
          </div>
        </li>
      ))}
      {rest > 0 && <li className="simple-note">und {countLabel(rest, 'weitere Art', 'weitere Arten')} von Problemen (in der Ansicht „Experte“)</li>}
    </ul>
  );
}

function NewDevices({ report }: { report: WeeklyReport }) {
  const { count, items } = report.new_devices;
  if (count === 0) return <>Keine neuen Geräte bemerkt.</>;
  const names = items.slice(0, FIRST).map(d => deviceName(d)).join(', ');
  const rest = count - Math.min(items.length, FIRST);
  return (
    <>
      {countLabel(count, 'neues Gerät', 'neue Geräte')}: {names}{rest > 0 && ` und ${rest} weitere`}
      {items.some(d => d.private) && (
        <span className="weekly-hint">Handys wechseln manchmal ihre Kennung. Ein „neues“ Gerät kann also ein bekanntes sein.</span>
      )}
    </>
  );
}

function Volume({ report, weeks }: { report: WeeklyReport; weeks: WeeklyReport[] }) {
  const measured = measuredRouters(report);
  if (measured.length === 0) return <>Nicht gemessen.</>;
  return (
    <>
      {measured.map(x => (
        <span key={x.id} className="weekly-line">
          {measured.length > 1 && `${x.name}: `}{volumeText(x)}
          {changeText(downloadChange(report, x, weeks)) && ` (${changeText(downloadChange(report, x, weeks))})`}
        </span>
      ))}
    </>
  );
}

export function WeeklyCard({ api, initial = null }: { api: WeeklyApi; initial?: WeeklyData | null }) {
  const { data, error, weeks, report, choose, reload, setNotify, saving } = useWeekly(api, initial);
  const head = report && weeklyHeadline(report);
  const gaps = report && data ? gapNotes(report, data.time_zone) : [];
  return (
    <section className="simple-card weekly">
      <h2>Wochenbericht</h2>
      {error && (
        <div className="simple-note" role="status">
          {error} {data && 'Angezeigt wird der letzte Stand.'}
          {!data && <button type="button" className="simple-link btn-go" onClick={() => void reload()}>Noch einmal versuchen</button>}
        </div>
      )}
      {!data && !error && <div className="simple-note" role="status">Wird geladen …</div>}
      {data && report && head && (
        <>
          <WeekSelect weeks={weeks} report={report} onChoose={choose} />
          <div className={`weekly-head simple-tone--${head.tone}`}>
            <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
            <div>
              <div className="simple-problem__title">{head.title}</div>
              <div className="simple-problem__names">{head.sub}</div>
            </div>
          </div>
          {gaps.length > 0 && <div className="weekly-gaps">{gaps.map(g => <p key={g}>{g}</p>)}</div>}
          <Problems report={report} />
          <dl className="simple-facts weekly-facts">
            <div><dt>Neu im WLAN</dt><dd><NewDevices report={report} /></dd></div>
            <div><dt>Internet</dt><dd><Volume report={report} weeks={weeks} /></dd></div>
            <div>
              <dt>Geräte im WLAN</dt>
              <dd>{report.devices_peak === null ? 'Nicht gemessen.' : `Höchstens ${report.devices_peak} gleichzeitig`}</dd>
            </div>
          </dl>
          {api.isAdmin() && <NotifySwitch on={data.settings.notify} busy={saving} onChange={on => void setNotify(on)} />}
        </>
      )}
    </section>
  );
}
