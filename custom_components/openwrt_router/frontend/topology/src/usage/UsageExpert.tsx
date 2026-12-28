/**
 * UsageExpert — the same answer as in "Einfach", with every figure behind it.
 * Sits on top of the Traffic Analytics tab, also while the analysis is off.
 */

import React from 'react';
import { formatBitRate, formatBytes, num } from '../utils/format';
import { Fact, Table } from '../weekly/WeeklyReportView';
import type { Comparison, UsageApi, UsageData } from './usageApi';
import { DayBars, EnableDevices } from './UsageParts';
import { useUsage } from './useUsage';
import { causeText, dayTitle, deviceNotes, measuredDays, today, unusualText, usageDeviceName, usageHead } from './usageModel';

const pair = (down: number | null | undefined, up: number | null | undefined, format: (v: number | null | undefined) => string): string =>
  `↓ ${format(down)}  ↑ ${format(up)}`;
const hours = (s: number): string => `${num(s / 3600, 1)} h`;

function compared(c: Comparison, needed: number): string {
  if (c.median === null) return `noch kein vollständiger Tag (nötig: ${needed})`;
  return `Median ${formatBytes(c.median)}, höchster Tag ${formatBytes(c.highest)}, Schwelle ${formatBytes(c.limit)}, ${c.days} Tage`
    + (c.days < needed ? ` (nötig: ${needed})` : '');
}

function Body({ data }: { data: UsageData }) {
  const head = usageHead(data);
  const day = today(data);
  const { rows, state } = data.devices;
  return (
    <>
      <div className={`weekly-verdict weekly-verdict--${head.tone}`}><strong>{head.title}.</strong> {head.sub}</div>
      <dl className="weekly-factrow">
        <Fact label="Internet jetzt" value={pair(data.now.down_bps, data.now.up_bps, formatBitRate)} sub={causeText(data) || undefined} />
        <Fact label="Heute" value={pair(day?.down, day?.up, formatBytes)} sub={day ? `gemessen: ${hours(day.measured_s)}` : undefined} />
        {data.day && <Fact label="Vergleich Download" value={LABEL[data.day.down.state]} sub={compared(data.day.down, data.day.days_needed)} />}
        {data.day && <Fact label="Vergleich Upload" value={LABEL[data.day.up.state]} sub={compared(data.day.up, data.day.days_needed)} />}
      </dl>
      <DayBars data={data} />
      {state !== 'off' && (
        <Table
          title="Geräte im WLAN mit Namen"
          head={['Gerät', 'Router', 'Jetzt', '1 Stunde', '24 Stunden', '7 Tage', 'Auffällig', 'MAC-Adresse']}
          empty={state === 'starting' ? 'Die Messung läuft an.' : 'Noch kein Gerät gemessen.'}
          rows={rows.map((d, i) => ({
            key: d.mac ?? `gone-${i}`,
            cells: [
              usageDeviceName(d), d.router ?? '—', pair(d.down_bps, d.up_bps, formatBitRate),
              ...(['1h', '24h', '7d'] as const).map(w => pair(d.windows[w].down, d.windows[w].up, formatBytes)),
              unusualText(d) || '—', d.mac ?? '—',
            ],
          }))}
        />
      )}
      {deviceNotes(data).map(n => <div key={n} className="settings-info">{n}</div>)}
      {data.day && (
        <Table
          title="Internet je Tag"
          head={['Tag', '↓', '↑', 'Gemessen', 'Im Vergleich']}
          empty="Noch keine Daten."
          rows={measuredDays(data.day.days).reverse().map((d, i) => ({
            key: d.date,
            cells: [
              dayTitle(d.date), formatBytes(d.down), formatBytes(d.up), hours(d.measured_s),
              i === 0 ? 'heute' : d.complete ? 'ja' : 'nein, zu wenig gemessen',
            ],
          }))}
        />
      )}
      <div className="settings-info">
        „Mehr als sonst“ heißt: über dem 1,5-fachen Median, über jedem Vergleichstag und mindestens 5 GB (Upload 2 GB) über
        dem Median, oder am WAN eine offene Auffälligkeit für diese Uhrzeit. Gerätewerte sind die Zähler am Access Point,
        also auch Verkehr im eigenen Netz; Geräte am Kabel haben keinen Zähler.
      </div>
    </>
  );
}

const LABEL = { usual: 'üblich', more: 'mehr als sonst', learning: 'lernt noch', unmeasured: 'nicht gemessen' } as const;

export function UsageExpert({ api, initial = null, onEnabled }: { api: UsageApi; initial?: UsageData | null; onEnabled?: () => void }) {
  const { data, error, reload, enable, saving } = useUsage(api, initial);
  return (
    <section className="usage usage--expert" aria-label="Einschätzung">
      {error && (
        <div className="weekly-gaps" role="status">
          <p>{error} {data && 'Angezeigt wird der letzte Stand.'}</p>
          <button type="button" className="weekly-button btn-go" onClick={() => void reload()}>Noch einmal versuchen</button>
        </div>
      )}
      {!data && !error && <div className="view-empty" role="status">Wird geladen …</div>}
      {data && <Body data={data} />}
      {data && (
        <EnableDevices data={data} isAdmin={api.isAdmin()} onEnable={() => void enable().then(onEnabled)} busy={saving} buttonClass="weekly-button" />
      )}
    </section>
  );
}
