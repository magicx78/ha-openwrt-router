/** UsageCard — internet usage in the view "Einfach": is it usual, who is it, must I do anything? */

import React, { useState } from 'react';
import { formatBytes } from '../utils/format';
import type { UsageApi, UsageData } from './usageApi';
import { DayBars, EnableDevices } from './UsageParts';
import { useUsage } from './useUsage';
import { amount24h, causeText, deviceNotes, notable, nowText, unusualText, usageDeviceName, usageHead } from './usageModel';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
const FIRST = 5;

function Devices({ data }: { data: UsageData }) {
  const [all, setAll] = useState(false);
  const rows = notable(data);
  if (data.devices.state === 'starting') {
    return <div className="simple-note" role="status">Die Messung je Gerät läuft an. In ein paar Minuten stehen hier die ersten Geräte.</div>;
  }
  if (rows.length === 0) return <div className="simple-note">Bisher hat kein Gerät im WLAN nennenswert Daten verbraucht.</div>;
  const top = Math.max(...rows.map(amount24h));
  // unusual devices are never hidden behind "Alle anzeigen"
  const shown = all ? rows : rows.filter((d, i) => i < FIRST || d.unusual.length > 0);
  return (
    <>
      <ul className="simple-list usage-devices">
        {shown.map((d, i) => (
          <li key={d.mac ?? `gone-${i}`} className="usage-device">
            <span className="usage-device__line">
              <span className="simple-device__name">{usageDeviceName(d)}</span>
              <span className="usage-device__amount">{formatBytes(amount24h(d))}</span>
            </span>
            <span className="usage-track" aria-hidden="true"><span style={{ width: `${Math.max(1, (amount24h(d) / top) * 100)}%` }} /></span>
            {d.unusual.length > 0 && <span className="usage-device__more">! {unusualText(d)}</span>}
          </li>
        ))}
      </ul>
      {rows.length > FIRST && (
        <button type="button" className="simple-link" aria-expanded={all} onClick={() => setAll(a => !a)}>
          {all ? 'Weniger anzeigen' : `Alle ${rows.length} Geräte anzeigen`}
        </button>
      )}
    </>
  );
}

function Content({ data, api, enable, saving }: { data: UsageData; api: UsageApi; enable: () => void; saving: boolean }) {
  const head = usageHead(data);
  const cause = causeText(data);
  return (
    <>
      <div className={`simple-problem simple-tone--${head.tone}`}>
        <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
        <div>
          <div className="simple-problem__title">{head.title}</div>
          {head.sub && <div className="simple-problem__names">{head.sub}</div>}
          <div className="simple-problem__advice">{head.advice}</div>
        </div>
      </div>
      <h3 className="usage-h3">Gerade jetzt</h3>
      <p className="usage-text">{nowText(data)}{cause && ` ${cause}`}</p>
      <DayBars data={data} />
      <h3 className="usage-h3">Wer verbraucht am meisten?</h3>
      {data.devices.state !== 'off' && (
        <>
          <div className="simple-note">Geräte im WLAN, letzte 24 Stunden. {deviceNotes(data).join(' ')}</div>
          <Devices data={data} />
        </>
      )}
      <EnableDevices data={data} isAdmin={api.isAdmin()} onEnable={enable} busy={saving} buttonClass="simple-link" />
      {data.devices.state === 'ready' && (
        <div className="simple-note">
          Mitgezählt werden auch Daten im eigenen Netz, etwa eine Sicherung auf einen Speicher zu Hause. Geräte am Kabel
          lassen sich nicht einzeln messen.
        </div>
      )}
    </>
  );
}

export function UsageCard({ api, initial = null }: { api: UsageApi; initial?: UsageData | null }) {
  const { data, error, reload, enable, saving } = useUsage(api, initial);
  return (
    <section className="simple-card usage">
      <h2>Internet-Nutzung</h2>
      {error && (
        <div className="simple-note" role="status">
          {error} {data && 'Angezeigt wird der letzte Stand.'}
          {!data && <button type="button" className="simple-link btn-go" onClick={() => void reload()}>Noch einmal versuchen</button>}
        </div>
      )}
      {!data && !error && <div className="simple-note" role="status">Wird geladen …</div>}
      {data && <Content data={data} api={api} enable={() => void enable()} saving={saving} />}
    </section>
  );
}
