/**
 * WhatIf — "what stops working without this router", in both views: the
 * router rows of "Einfach", a section in the detail panel and the Enterprise
 * tab of "Experte". Display only; nothing here reaches a router.
 */

import React, { useEffect, useId, useState } from 'react';
import configCSS from '../enterprise/config/config.css?inline';
import { SectionBox } from '../enterprise/wifi/wifiUi';
import { countLabel } from '../utils/format';
import type { RouterInfo } from '../simple/simpleModel';
import {
  deviceName, deviceText, dhcpText, evidence, FATES, fateLabel, fateSure, gapTexts, groupText, groupTitle, haText, internetLabel,
  onlyHereText, orderNames, orderText, outageHead, routerText, sureLabel,
  type Fate, type Outage, type WhatIfApi, type WhatIfData,
} from './whatifModel';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
const REFRESH_MS = 60_000;
/** Longer groups start closed. */
const OPEN_UP_TO = 5;
const LOAD_FAILED = 'Die Angaben konnten gerade nicht geladen werden.';

/** Loads while `api` is given; keeps the last answer when a load fails. */
function useWhatIf(api: WhatIfApi | null | undefined, initial: WhatIfData | null = null) {
  const [data, setData] = useState<WhatIfData | null>(initial);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!api) return undefined;
    let alive = true;
    const load = async () => {
      try {
        const next = await api.load();
        if (!alive) return;
        setData(next);
        setFailed(false);
      } catch {
        if (alive) setFailed(true);
      }
    };
    void load();
    const timer = setInterval(() => void load(), REFRESH_MS);
    return () => { alive = false; clearInterval(timer); };
  }, [api]);
  return { data, failed };
}

function Sure({ text }: { text: string }) {
  return <span className={`whatif-sure${text === sureLabel(true) ? ' whatif-sure--yes' : ''}`}>{text}</span>;
}

function Group({ fate, outage }: { fate: Fate; outage: Outage }) {
  const list = outage.devices.filter(d => d.fate === fate);
  if (list.length === 0) return null;
  return (
    <details className="whatif-group" open={list.length <= OPEN_UP_TO}>
      <summary>{groupTitle(fate, list.length)}</summary>
      <p className="simple-note">{groupText(fate, outage)}</p>
      <ul>
        {list.map(d => (
          <li key={`${d.id}-${d.router}-${d.name}`}>
            <span className="simple-device__text">
              <span className="whatif-name">{deviceName(d)}</span>
              <span className="simple-device__sub">{deviceText(d)}</span>
            </span>
            <Sure text={fateSure(d)} />
          </li>
        ))}
      </ul>
    </details>
  );
}

/** The answer for one router in plain words. */
export function OutageAnswer({ outage, data }: { outage: Outage; data: WhatIfData }) {
  const head = outageHead(outage);
  const facts = [haText(outage), dhcpText(outage), onlyHereText(outage)].filter((t): t is string => t !== null);
  const gaps = gapTexts(outage, data);
  return (
    <div className="whatif">
      <div className={`whatif-head simple-tone--${head.tone}`} role="status">
        <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
        <div>
          <div className="simple-problem__title">{head.title}</div>
          <div className="whatif-text">{head.text}</div>
        </div>
      </div>
      {facts.length > 0 && <ul className="whatif-facts">{facts.map(t => <li key={t}>{t}</li>)}</ul>}
      {outage.routers.length > 0 && (
        <details className="whatif-group" open={outage.routers.length <= OPEN_UP_TO}>
          <summary>{outage.routers.length === 1 ? 'Ein Router hängt daran' : `${outage.routers.length} Router hängen daran`}</summary>
          <ul>
            {outage.routers.map(r => (
              <li key={r.id}>
                <span className="simple-device__text">
                  <span className="whatif-name">{r.name}</span>
                  <span className="simple-device__sub">{routerText(r)} · {countLabel(r.devices, 'Gerät', 'Geräte')}</span>
                </span>
                <Sure text={sureLabel(r.sure)} />
              </li>
            ))}
          </ul>
        </details>
      )}
      {FATES.map(f => <Group key={f} fate={f} outage={outage} />)}
      {gaps.length > 0 && <ul className="whatif-gaps">{gaps.map(t => <li key={t}>{t}</li>)}</ul>}
    </div>
  );
}

function Order({ data }: { data: WhatIfData }) {
  const names = orderNames(data);
  if (names.length < 2) return null;
  return (
    <details className="whatif-order">
      <summary>Beste Reihenfolge für Neustart oder Update</summary>
      <p className="simple-note">{orderText(data)}</p>
      <ol>{names.map((n, i) => <li key={`${i}-${n}`}>{n}</li>)}</ol>
    </details>
  );
}

/** "Einfach": the router rows; a tap shows what happens without that router. */
export function RouterRows({ routers, api, initial = null, initialOpen = null }: {
  routers: RouterInfo[]; api?: WhatIfApi; initial?: WhatIfData | null; initialOpen?: string | null;
}) {
  const { data, failed } = useWhatIf(api, initial);
  const [open, setOpen] = useState<string | null>(initialOpen);
  const base = useId();
  return (
    <>
      {api && <p className="simple-note whatif-hint">Tippe auf einen Router und sieh, was ohne ihn ausfällt. Dabei wird nichts abgeschaltet.</p>}
      <ul className={`simple-list simple-routers${api ? ' whatif-rows' : ''}`}>
        {routers.map((r, i) => {
          const row = (
            <>
              <span className="simple-sign" aria-hidden="true">{SIGN[r.tone]}</span>
              <span className="simple-device__text">
                <span className="simple-device__name">{r.name}</span>
                <span className="simple-device__sub">
                  {r.main ? 'Hauptrouter, ' : ''}{r.label} · {countLabel(r.devices, 'Gerät', 'Geräte')}{r.lastSeen > 0 && <> · {countLabel(r.lastSeen, 'Gerät', 'Geräte')} zuletzt gesehen</>}
                </span>
              </span>
            </>
          );
          if (!api) return <li key={r.id} className={`simple-router simple-tone--${r.tone}`}>{row}</li>;
          const shown = open === r.id;
          const outage = data?.routers.find(o => o.id === r.id);
          return (
            <li key={r.id} className={shown ? 'whatif-row whatif-row--open' : 'whatif-row'}>
              <button
                type="button"
                className={`simple-router whatif-button simple-tone--${r.tone}`}
                aria-expanded={shown}
                aria-controls={`${base}-${i}`}
                onClick={() => setOpen(shown ? null : r.id)}
              >
                {row}
                <span className="whatif-more">{shown ? 'Schließen' : 'Was wäre ohne ihn?'}</span>
              </button>
              <div id={`${base}-${i}`} hidden={!shown}>
                {shown && data && outage && <OutageAnswer outage={outage} data={data} />}
                {shown && !outage && (
                  <p className="simple-note" role="status">
                    {data ? 'Zu diesem Router gibt es gerade keine Daten.' : failed ? LOAD_FAILED : 'Wird geladen …'}
                  </p>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      {data && <Order data={data} />}
    </>
  );
}

/** "Experte": section in the detail panel of a router, loaded on a tap. */
export function OutageSection({ api, routerId, initial = null }: { api: WhatIfApi; routerId: string; initial?: WhatIfData | null }) {
  const [open, setOpen] = useState(initial !== null);
  const { data, failed } = useWhatIf(open ? api : null, initial);
  const outage = data?.routers.find(o => o.id === routerId);
  return (
    <div className="detail-section">
      <div className="detail-section__heading">Wenn dieser Router ausfällt</div>
      <button type="button" className="whatif-toggle" aria-expanded={open} onClick={() => setOpen(o => !o)}>
        {open ? 'Ausblenden' : 'Folgen zeigen'}
      </button>
      {open && data && outage && <OutageAnswer outage={outage} data={data} />}
      {open && !outage && (
        <div className="simple-note" role="status">
          {data ? 'Zu diesem Router gibt es gerade keine Daten.' : failed ? LOAD_FAILED : 'Wird geladen …'}
        </div>
      )}
    </div>
  );
}

function DeviceTable({ outage }: { outage: Outage }) {
  if (outage.devices.length === 0) return null;
  return (
    <div className="whatif-scroll">
      <table className="whatif-table">
        <thead><tr><th>Gerät</th><th>Hängt an</th><th>Folge</th><th>Sicherheit</th><th>Grundlage</th></tr></thead>
        <tbody>
          {outage.devices.map(d => (
            <tr key={`${d.id}-${d.router}-${d.name}`}>
              <td>{d.name === null ? deviceName(d) : `${d.name} (…${d.id})`}</td>
              <td>{d.router}, {d.wifi ? 'WLAN' : 'Kabel'}</td>
              <td>{fateLabel(d)}</td>
              <td><Sure text={fateSure(d)} /></td>
              <td>{evidence(d)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** "Experte": Enterprise tab with all routers side by side. */
export function WhatIfTab({ api, initial = null, initialOpen = null }: { api: WhatIfApi; initial?: WhatIfData | null; initialOpen?: string | null }) {
  const { data, failed } = useWhatIf(api, initial);
  const [open, setOpen] = useState<string | null>(initialOpen);
  if (data === null) return <div className="whatif-tab"><div className="cfg-hint" role="status">{failed ? LOAD_FAILED : 'Wird geladen …'}</div></div>;
  const outage = data.routers.find(o => o.id === open);
  const names = orderNames(data);
  const gaps = outage ? gapTexts(outage, data) : [];
  const facts = outage ? [haText(outage), dhcpText(outage), onlyHereText(outage)].filter((t): t is string => t !== null) : [];
  return (
    <div className="whatif-tab">
      <style>{configCSS}</style>
      <SectionBox title="Was wäre, wenn ein Router ausfällt?" hint="Berechnet aus den letzten Abfragen. Es wird nichts abgeschaltet und kein Router gefragt.">
        {failed && <div className="cfg-hint" role="status">{LOAD_FAILED}</div>}
        <div className="whatif-scroll">
          <table className="whatif-table">
            <thead><tr><th>Router</th><th>Internet</th><th>Router dahinter</th><th>Ohne Verbindung</th><th>Ohne Internet</th><th>Vielleicht</th><th>Wechseln</th></tr></thead>
            <tbody>
              {data.routers.map(o => (
                <tr key={o.id} className={o.id === open ? 'whatif-table__open' : undefined}>
                  <td>
                    <button type="button" className="whatif-toggle" aria-expanded={o.id === open} onClick={() => setOpen(o.id === open ? null : o.id)}>{o.name}</button>
                  </td>
                  <td>{internetLabel(o)}</td>
                  <td>{o.routers.length}</td>
                  <td>{o.counts.lost}</td>
                  <td>{o.counts.cut}</td>
                  <td>{o.counts.maybe}</td>
                  <td>{o.counts.moves}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!outage && <div className="cfg-hint">Tippe auf einen Router, um Geräte und Grundlage zu sehen.</div>}
      </SectionBox>
      {outage && (
        <SectionBox title={`Ohne „${outage.name}“`} hint={`${outageHead(outage).title}. ${outageHead(outage).text}`}>
          {facts.length > 0 && <ul className="whatif-facts">{facts.map(t => <li key={t}>{t}</li>)}</ul>}
          {outage.routers.length > 0 && (
            <ul className="whatif-facts">
              {outage.routers.map(r => <li key={r.id}><strong>{r.name}</strong>: {routerText(r)} <Sure text={sureLabel(r.sure)} /></li>)}
            </ul>
          )}
          <DeviceTable outage={outage} />
          {gaps.length > 0 && <ul className="whatif-gaps">{gaps.map(t => <li key={t}>{t}</li>)}</ul>}
        </SectionBox>
      )}
      {names.length > 1 && (
        <SectionBox title="Beste Reihenfolge für Neustart oder Update" hint={orderText(data)}>
          <ol className="whatif-facts">{names.map((n, i) => <li key={`${i}-${n}`}>{n}</li>)}</ol>
        </SectionBox>
      )}
      <SectionBox title="Was hier nicht zu sehen ist">
        <ul className="whatif-gaps">
          <li>Kabelgeräte, die lange nichts gesendet haben, fehlen in der Port-Tabelle.</li>
          <li>Ein Wechsel setzt voraus, dass das Gerät das WLAN-Passwort des anderen Routers kennt. Gleicher Netzname heißt nicht gleiches Passwort.</li>
          <li>Ob ein Mesh wirklich einen neuen Weg findet, zeigt erst der Ausfall.</li>
          <li>Modem und Anschluss des Anbieters gehören nicht zur Rechnung.</li>
        </ul>
      </SectionBox>
    </div>
  );
}
