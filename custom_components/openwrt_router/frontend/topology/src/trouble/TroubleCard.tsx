/** TroubleCard and TroubleSection — devices that keep dropping out, in both views. */

import React, { useEffect, useState } from 'react';
import { TopologyFetchError } from '../api';
import {
  certaintyLabel, countText, limitsText, reasonLabel, reasonText, troubleAdvice, troubleHead, troubleName, weakText,
  type TroubleApi, type TroubleData, type TroubleDevice,
} from './troubleModel';
import { bandLabel, num, pct } from '../utils/stability';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
/** A week changes slowly; the answer reads a week of history. */
const REFRESH_MS = 300_000;
const SHOWN = 5;
const LOAD_FAILED = 'Die Angaben konnten gerade nicht geladen werden.';

function useTrouble(api: TroubleApi, initial: TroubleData | null) {
  const [data, setData] = useState<TroubleData | null>(initial);
  const [status, setStatus] = useState<number | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const next = await api.trouble();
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

function Item({ d, days }: { d: TroubleDevice; days: number }) {
  return (
    <li className="simple-problem simple-tone--warn">
      <span className="simple-sign" aria-hidden="true">!</span>
      <div>
        <div className="simple-problem__title">{troubleName(d)}</div>
        <div className="links-text">{countText(d, days)}</div>
        <div className="simple-problem__advice"><strong>{certaintyLabel(d)}</strong> {reasonText(d)}</div>
        <div className="simple-problem__advice"><strong>Was du tun kannst:</strong> {troubleAdvice(d)}</div>
      </div>
    </li>
  );
}

/** View "Einfach". */
export function TroubleCard({ api, initial = null }: { api: TroubleApi; initial?: TroubleData | null }) {
  const { data, status, failed } = useTrouble(api, initial);
  const [all, setAll] = useState(false);
  // Not for this user, not there, or switched off: no card.
  if (data === null && status !== null && [403, 404, 410, 503].includes(status)) return null;
  if (data?.state === 'off') return null;
  const head = data && troubleHead(data);
  const list = data ? (all ? data.devices : data.devices.slice(0, SHOWN)) : [];
  return (
    <section className="simple-card links">
      <h2>Sorgenkinder</h2>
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
          {list.length > 0 && <ul className="simple-list">{list.map(d => <Item key={d.mac} d={d} days={data.counted_days} />)}</ul>}
          {data.devices.length > SHOWN && (
            <button type="button" className="simple-link" aria-expanded={all} onClick={() => setAll(!all)}>{all ? 'Weniger anzeigen' : 'Alle anzeigen'}</button>
          )}
          {data.weak.length > 0 && (
            <div className="trouble-weak">
              <div className="simple-problem__title">Fast immer schwacher Empfang, aber ohne ständige Abbrüche</div>
              <div className="links-text">{weakText(data)}</div>
              <div className="simple-problem__advice"><strong>Was du tun kannst:</strong> Nur wenn dort etwas ruckelt: Gerät oder Router etwas umstellen.</div>
            </div>
          )}
          {data.watched > 0 && <p className="simple-note">{limitsText(data)}</p>}
        </>
      )}
    </section>
  );
}

/** View "Experte": above the client table of the tab "Stabilität". */
export function TroubleSection({ api, onOpen, initial = null }: { api: TroubleApi; onOpen: (mac: string) => void; initial?: TroubleData | null }) {
  const { data, failed } = useTrouble(api, initial);
  if (data?.state === 'off') return null;
  return (
    <section className="settings-card trouble-expert">
      <div className="settings-card__heading">Sorgenkinder, 7 Tage</div>
      {data === null
        ? <div className="settings-info">{failed ? LOAD_FAILED : 'Wird geladen …'}</div>
        : <div className="settings-info">{troubleHead(data).title}. {limitsText(data)}</div>}
      {data && data.devices.length > 0 && (
        <div className="trouble-rows">
          {data.devices.map(d => (
            <button key={d.mac} type="button" className="trouble-row" onClick={() => onOpen(d.mac)}>
              <span>
                <span className="diag-table__name">{troubleName(d)}</span>
                <span className="diag-mono diag-table__meta trouble-row__sub">{d.mac}</span>
              </span>
              <span className="diag-table__meta">{d.router_name ?? '–'} · {bandLabel(d.band)}</span>
              <span>{num(d.drops)} Abbrüche an {num(d.days)} von 7 Tagen</span>
              <span className="diag-table__meta">
                Ø {num(d.rssi_mean)} dBm · {pct(d.weak_share)} schwach · Anmeldefehler {num(d.fails.login)} · DHCP {num(d.fails.no_address)} · abgelehnt {num(d.fails.refused)} · Infrastruktur {num(d.outages)}
              </span>
              <span>{certaintyLabel(d)} {reasonLabel(d.reason)}{d.about ? ` (${d.about})` : ''}{d.hour !== null ? ` (${d.hour} Uhr)` : ''}</span>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
