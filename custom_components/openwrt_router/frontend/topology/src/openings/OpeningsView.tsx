/** OpeningsView — the Enterprise tab "Portfreigaben": every opening with all details, and what was not evaluated. */

import React from 'react';
import { TermLabel, TermList } from '../glossary/Glossary';
import { num } from '../utils/format';
import type { Opening, OpeningsApi, OpeningsData, OpeningsRouter } from './openingsApi';
import {
  FAMILY_LABEL, openingsHead, openingsNotes, ORIGIN_LABEL, portText, protocolText, readAtText, reasonText, RISK_LABEL, stateText,
  targetName, UPSTREAM_LABEL, upnpText,
} from './openingsModel';
import { PortSwitches } from './PortSwitches';
import { useOpenings } from './useOpenings';

const HEAD = [
  'Risiko', 'Name', 'Art', 'Ziel', 'Ziel-IP', 'Protokoll', 'Port außen', 'Port innen', 'Dienst (vermutet)', 'Absender', 'IP-Version', 'Bewertung', 'Abschnitt',
];

function cells(o: Opening): React.ReactNode[] {
  return [
    o.name || '—', ORIGIN_LABEL[o.origin], targetName(o), o.ip ?? '—', protocolText(o), portText(o.outside_ports, o), portText(o.inside_ports, o),
    o.service?.name ?? '—', o.sources.join(', ') || 'alle', FAMILY_LABEL[o.family], reasonText(o), o.section,
  ];
}

function Fact({ label, value }: { label: string; value: React.ReactNode }) {
  return <div className="weekly-fact"><dt><TermLabel text={label} /></dt><dd>{value}</dd></div>;
}

function RouterBlock({ router, api, onDone }: { router: OpeningsRouter; api: OpeningsApi; onDone: () => void }) {
  const state = stateText(router);
  const list = (items: string[] | undefined) => (items && items.length > 0 ? items.join(', ') : 'keine');
  return (
    <section className="settings-card">
      <h3 className="settings-card__heading">{router.name}</h3>
      {state && (
        <div className="weekly-gaps">
          <p>{state}</p>
          {router.state === 'unreadable' && (
            <p>
              Gebraucht wird eines von beiden: ein Benutzer mit dem Leserecht „uci firewall“ (bringt das Paket
              luci-app-firewall mit) oder ein funktionierender SSH-Zugang mit denselben Zugangsdaten.
            </p>
          )}
        </div>
      )}
      {router.state === 'ok' && (
        <>
          {router.openings.length === 0 ? <div className="settings-info">Keine Freigabe gefunden.</div> : (
            <div className="weekly-scroll" role="region" aria-label={`Freigaben auf ${router.name}`} tabIndex={0}>
              <table className="weekly-table">
                <thead><tr>{HEAD.map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
                <tbody>
                  {router.openings.map((o, i) => (
                    <tr key={`${o.id}-${i}`}>
                      <th scope="row"><span className={`openings-badge openings-badge--${o.risk}`}>{RISK_LABEL[o.risk]}</span></th>
                      {cells(o).map((c, n) => <td key={HEAD[n + 1]}>{c}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {(router.not_shown ?? 0) > 0 && <div className="settings-info">{router.not_shown} weitere Freigaben sind nicht aufgeführt.</div>}
          <dl className="weekly-factrow openings-facts">
            <Fact label="Internet-Zone" value={list(router.zones)} />
            <Fact label="WAN-Adresse" value={UPSTREAM_LABEL[router.upstream ?? 'unknown']} />
            <Fact label="IPv6 am Anschluss" value={router.ipv6 ? 'ja' : 'nein'} />
            <Fact label="UPnP" value={upnpText(router)} />
            <Fact label="Ausgeschaltete Freigaben" value={num(router.disabled ?? 0)} />
            <Fact label="Sperrregeln für das Internet" value={num(router.blocking ?? 0)} />
          </dl>
          <div className="settings-info">Standardregeln von OpenWrt, nicht mitgezählt: {list(router.standard)}.</div>
          {(router.blocking ?? 0) > 0 && (
            <div className="settings-info">Sperrregeln werden nur gezählt. Steht eine davor, kann ein Eintrag oben strenger sein als angezeigt.</div>
          )}
          {(router.includes?.length ?? 0) > 0 && (
            <div className="settings-info">Eigene Regeldateien, nicht ausgewertet: {list(router.includes)}.</div>
          )}
        </>
      )}
      {router.state === 'ok' && (
        <>
          <h4 className="openings-switches">Ein- und ausschalten</h4>
          <PortSwitches router={router} api={api} onDone={onDone} />
        </>
      )}
      <div className="settings-info">Gelesen am {readAtText(router.read_at)} Uhr.</div>
    </section>
  );
}

export function OpeningsView({ api, initial = null }: { api: OpeningsApi; initial?: OpeningsData | null }) {
  const { data, error, busy, refresh, reload } = useOpenings(api, initial);
  const head = data && openingsHead(data);
  const notes = data ? openingsNotes(data) : [];
  return (
    <div className="weekly--expert openings--expert">
      {error && <div className="weekly-gaps" role="status"><p>{error} {data && 'Angezeigt wird der letzte Stand.'}</p></div>}
      {!data && !error && <div className="view-empty" role="status">Wird geprüft …</div>}
      {head && <div className={`weekly-verdict weekly-verdict--${head.tone}`}><strong>{head.title}.</strong> {head.sub}</div>}
      {notes.length > 0 && <div className="weekly-gaps">{notes.map(n => <p key={n}>{n}</p>)}</div>}
      {data?.routers.map(r => <RouterBlock key={r.id} router={r} api={api} onDone={reload} />)}
      {(data || error) && (
        <div><button type="button" className="weekly-button" disabled={busy} onClick={refresh}>{busy ? 'Wird geprüft …' : 'Neu prüfen'}</button></div>
      )}
      <div className="settings-info">Begriffe: <TermList ids={['port-forward', 'upnp', 'wan-ip']} /></div>
      <div className="settings-info">
        Gelesen werden die Firewall-Einstellungen des Internet-Routers und die Liste der UPnP-Freigaben, nur beim Öffnen
        dieser Ansicht und höchstens alle zehn Minuten. Von außen getestet wird nichts. Am Router ändert sich nur
        etwas, wenn du eine Freigabe ein- oder ausschaltest. Der Dienst ist aus der Portnummer geschlossen.
      </div>
    </div>
  );
}
