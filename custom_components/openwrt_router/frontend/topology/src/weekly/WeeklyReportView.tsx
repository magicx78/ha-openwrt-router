/** WeeklyReportView — the weekly report as an Enterprise tab: every figure and what it rests on. */

import React from 'react';
import { formatBytes, num } from '../utils/format';
import type { WeeklyApi, WeeklyData, WeeklyReport } from './weeklyApi';
import { NotifySwitch, WeekSelect } from './WeeklyParts';
import { useWeekly } from './useWeekly';
import {
  changeText, dayLabel, deviceName, downloadChange, expertTitle, gapNotes, measuredRouters, percent, plainDuration, timeLabel, weeklyHeadline,
} from './weeklyModel';

const SEVERITY = { critical: 'Kritisch', warning: 'Warnung', info: 'Hinweis' } as const;

export function Table({ title, head, rows, empty }: {
  title: string; head: string[]; rows: Array<{ key: string; cells: React.ReactNode[] }>; empty: string;
}) {
  return (
    <section className="settings-card">
      <h3 className="settings-card__heading">{title}</h3>
      {rows.length === 0 ? <div className="settings-info">{empty}</div> : (
        <div className="weekly-scroll" role="region" aria-label={title} tabIndex={0}>
          <table className="weekly-table">
            <thead><tr>{head.map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
            <tbody>
              {rows.map(r => <tr key={r.key}>{r.cells.map((c, i) => (i === 0 ? <th key={i} scope="row">{c}</th> : <td key={i}>{c}</td>))}</tr>)}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function Fact({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return <div className="weekly-fact"><dt>{label}</dt><dd>{value}{sub && <small>{sub}</small>}</dd></div>;
}

const spent = (seconds: number): string => (seconds > 0 ? plainDuration(seconds) : '0');

function Report({ report, weeks, timeZone }: { report: WeeklyReport; weeks: WeeklyReport[]; timeZone: string | null }) {
  const head = weeklyHeadline(report);
  const inc = report.incidents;
  const measured = measuredRouters(report);
  const gaps = gapNotes(report, timeZone);
  const items = inc?.items ?? [];
  const cut = inc ? inc.items_total - items.length : 0;
  const newCut = report.new_devices.count - report.new_devices.items.length;
  return (
    <>
      <div className={`weekly-verdict weekly-verdict--${head.tone}`}><strong>{head.title}</strong> {head.sub}</div>
      {gaps.length > 0 && <div className="weekly-gaps">{gaps.map(g => <p key={g}>{g}</p>)}</div>}
      <dl className="weekly-factrow">
        <Fact label="Beobachtet" value={percent(report.coverage.ratio)} sub={`Problemsuche ${percent(report.coverage.incidents)}`} />
        <Fact
          label="Vorfälle"
          value={inc ? num(inc.critical + inc.warning + inc.info) : 'unbekannt'}
          sub={inc ? `kritisch ${inc.critical}, Warnung ${inc.warning}, Hinweis ${inc.info}` : undefined}
        />
        {report.internet && (
          <Fact
            label="Internet verfügbar"
            value={report.internet.availability_pct === null ? 'nicht gemessen' : `${num(report.internet.availability_pct, 2)} %`}
            sub={`gemessen in ${percent(report.internet.ratio)} der Zeit`}
          />
        )}
        {measured.length === 0 && <Fact label="WAN" value="nicht gemessen" />}
        {measured.map(x => (
          <Fact
            key={x.id}
            label={`WAN ${x.name}`}
            value={`↓ ${formatBytes(x.rx)}  ↑ ${formatBytes(x.tx)}`}
            sub={changeText(downloadChange(report, x, weeks)) || undefined}
          />
        ))}
        <Fact label="Neue WLAN-Geräte" value={num(report.new_devices.count)} />
        <Fact label="WLAN-Geräte gleichzeitig" value={report.devices_peak === null ? 'nicht gemessen' : `max. ${report.devices_peak}`} />
      </dl>
      <Table
        title="Vorfälle"
        head={['Beginn', 'Vorfall', 'Schwere', 'Router', 'Dauer', 'Ende']}
        empty={inc ? 'Keine Vorfälle in der beobachteten Zeit.' : 'Nicht bekannt: Die Problemsuche lief nicht.'}
        rows={items.map((i, n) => ({
          key: `${i.type}-${i.start}-${n}`,
          cells: [
            timeLabel(i.start, timeZone), expertTitle(i.type), SEVERITY[i.severity], i.routers.join(', ') || '—',
            spent(i.duration_s), i.end === null ? (report.final ? 'nach dieser Woche' : 'dauert an') : timeLabel(i.end, timeZone),
          ],
        }))}
      />
      {cut > 0 && <div className="settings-info">{cut} ältere Vorfälle dieser Woche sind nicht aufgeführt, zählen aber mit.</div>}
      <Table
        title="Neue WLAN-Geräte"
        head={['Zuerst gesehen', 'Name', 'MAC-Adresse', 'Router']}
        empty="Keine neuen Geräte bemerkt."
        rows={report.new_devices.items.map(d => ({
          key: d.mac,
          cells: [timeLabel(d.ts, timeZone), deviceName(d), d.private ? `${d.mac} (privat, kann wechseln)` : d.mac, d.router ?? '—'],
        }))}
      />
      {newCut > 0 && <div className="settings-info">{newCut} weitere neue Geräte sind nicht aufgeführt.</div>}
      <Table
        title="Router"
        head={['Router', 'Beobachtet', 'Erreichbar', 'Ohne Antwort', 'WAN gemessen', '↓', '↑']}
        empty="Kein Router eingerichtet."
        rows={report.routers.map(r => ({
          key: r.id,
          cells: [
            r.name, percent(r.ratio), r.up_s + r.down_s > 0 ? percent(r.up_s / (r.up_s + r.down_s)) : 'unbekannt',
            r.up_s + r.down_s > 0 ? spent(r.down_s) : 'unbekannt', r.rx === null ? '—' : spent(r.wan_s), formatBytes(r.rx), formatBytes(r.tx),
          ],
        }))}
      />
      <Table
        title="Tage"
        head={['Tag', 'Beobachtet', 'Router ohne Antwort (Summe)', 'WLAN-Geräte max.', '↓ alle WAN', '↑ alle WAN']}
        empty="Noch keine Daten."
        rows={report.days.map(d => ({
          key: d.date,
          cells: [
            dayLabel(d.date), percent(d.ratio), d.ratio > 0 ? spent(d.down_s) : 'unbekannt', d.peak ?? '—', formatBytes(d.rx), formatBytes(d.tx),
          ],
        }))}
      />
      <div className="settings-info">
        Grundlage sind Daten, die die Integration ohnehin abfragt; der Bericht löst keine eigene Router-Abfrage aus und
        bleibt in Home Assistant. WAN-Mengen sind Mindestwerte: Nach einem Neustart wird neu angesetzt, und bei
        Hardware-Offloading zählt der Router nicht alles. „Neu“ meldet nur Geräte im WLAN.
      </div>
    </>
  );
}

export function WeeklyReportView({ api, initial = null }: { api: WeeklyApi; initial?: WeeklyData | null }) {
  const { data, error, weeks, report, choose, reload, setNotify, saving } = useWeekly(api, initial);
  return (
    <div className="weekly weekly--expert">
      {error && (
        <div className="weekly-gaps" role="status">
          <p>{error} {data && 'Angezeigt wird der letzte Stand.'}</p>
          <button type="button" className="weekly-button btn-go" onClick={() => void reload()}>Noch einmal versuchen</button>
        </div>
      )}
      {!data && !error && <div className="view-empty" role="status">Wird geladen …</div>}
      {data && report && (
        <>
          <WeekSelect weeks={weeks} report={report} onChoose={choose} />
          <Report report={report} weeks={weeks} timeZone={data.time_zone} />
          {api.isAdmin() && (
            <section className="settings-card">
              <h3 className="settings-card__heading">Benachrichtigung</h3>
              <NotifySwitch on={data.settings.notify} busy={saving} onChange={on => void setNotify(on)} />
            </section>
          )}
        </>
      )}
    </div>
  );
}
