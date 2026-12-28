/** ChoiceCard and ChoiceSection — devices that are not on their best router, in both views. */

import React, { useEffect, useState } from 'react';
import { TopologyFetchError } from '../api';
import { SectionBox } from '../enterprise/wifi/wifiUi';
import {
  bandName, causeLabel, choiceHead, comparedText, deviceAdvice, deviceName, deviceText, gapTexts, kindLabel,
  type ChoiceApi, type ChoiceData, type ChoiceDevice,
} from './choiceModel';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
const REFRESH_MS = 60_000;
const SHOWN = 5;

function useChoice(api: ChoiceApi, initial: ChoiceData | null) {
  const [data, setData] = useState<ChoiceData | null>(initial);
  const [status, setStatus] = useState<number | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const next = await api.load();
        if (!alive) return;
        setData(next);
        setFailed(false);
        setStatus(null);
      } catch (err) {
        if (!alive) return;
        setFailed(true);
        setStatus(err instanceof TopologyFetchError ? err.status : null);
      }
    };
    void load();
    const timer = setInterval(() => void load(), REFRESH_MS);
    return () => { alive = false; clearInterval(timer); };
  }, [api]);
  return { data, status, failed };
}

const LOAD_FAILED = 'Die Angaben konnten gerade nicht geladen werden.';

function Item({ d }: { d: ChoiceDevice }) {
  const tone = d.kind === 'weak' ? 'unknown' : 'warn';
  return (
    <li className={`simple-problem simple-tone--${tone}`}>
      <span className="simple-sign" aria-hidden="true">!</span>
      <div>
        <div className="simple-problem__title">{deviceName(d)}</div>
        <div className="links-text">{deviceText(d)}</div>
        <div className="simple-problem__advice"><strong>Was du tun kannst:</strong> {deviceAdvice(d)}</div>
      </div>
    </li>
  );
}

/** View "Einfach". */
export function ChoiceCard({ api, initial = null }: { api: ChoiceApi; initial?: ChoiceData | null }) {
  const { data, status, failed } = useChoice(api, initial);
  const [all, setAll] = useState(false);
  // Not for this user, not there, or only one router: no card.
  if (data === null && status !== null && [403, 404, 410, 503].includes(status)) return null;
  if (data?.state === 'single') return null;
  const head = data && choiceHead(data);
  const list = data ? (all ? data.devices : data.devices.slice(0, SHOWN)) : [];
  return (
    <section className="simple-card links">
      <h2>Geräte am besten Router</h2>
      {data === null && <div className="simple-note" role="status">{failed ? LOAD_FAILED : 'Wird geladen …'}</div>}
      {data !== null && failed && <div className="simple-note" role="status">{LOAD_FAILED}</div>}
      {data && head && (
        <>
          <div className={`links-head simple-tone--${head.tone}`} role="status">
            <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
            <div>
              <div className="simple-problem__title">{head.title}</div>
              {head.text && <div className="links-text">{head.text}</div>}
            </div>
          </div>
          {list.length > 0 && <ul className="simple-list">{list.map(d => <Item key={`${d.id}-${d.router}-${d.signal_dbm}`} d={d} />)}</ul>}
          {data.devices.length > SHOWN && (
            <button type="button" className="simple-link" onClick={() => setAll(!all)}>{all ? 'Weniger anzeigen' : 'Alle anzeigen'}</button>
          )}
          {data.total > 0 && <p className="simple-note">{comparedText(data)}</p>}
        </>
      )}
    </section>
  );
}

/** View "Experte": below the Wi-Fi tuning. */
export function ChoiceSection({ api, initial = null }: { api: ChoiceApi; initial?: ChoiceData | null }) {
  const { data, failed } = useChoice(api, initial);
  if (data?.state === 'single') return null;
  const gaps = data ? gapTexts(data.gaps) : [];
  return (
    <SectionBox title="Geräte am besten Router" hint={data ? comparedText(data) : failed ? LOAD_FAILED : 'Wird geladen …'}>
      {gaps.length > 0 && <ul className="choice-gaps">{gaps.map(t => <li key={t}>{t}</li>)}</ul>}
      {data && data.devices.length === 0 && <div className="cfg-hint">{choiceHead(data).title}</div>}
      {data && data.devices.length > 0 && (
        <div className="choice-scroll">
          <table className="choice-table">
            <thead><tr><th>Gerät</th><th>Befund</th><th>Jetzt</th><th>Besser</th><th>Anmeldungen 24 h</th><th>Mögliche Ursache</th></tr></thead>
            <tbody>
              {data.devices.map(d => (
                <tr key={`${d.id}-${d.router}-${d.signal_dbm}`}>
                  <td>{deviceName(d)}</td>
                  <td>{kindLabel(d.kind)}</td>
                  <td>{d.router}, {bandName(d.band)}, {d.signal_dbm} dBm</td>
                  <td>{d.better_router !== null ? `${d.better_router}, ${d.better_dbm} dBm` : d.compared ? 'keiner bestätigt' : 'nicht gemessen'}</td>
                  <td>{d.sign_ins_24h}</td>
                  <td>{causeLabel(d)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </SectionBox>
  );
}
