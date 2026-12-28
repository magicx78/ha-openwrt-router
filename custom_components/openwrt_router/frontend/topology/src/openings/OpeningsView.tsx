/** OpeningsView — the Enterprise tab "Portfreigaben": every opening with all details, and what was not evaluated. */

import React, { useState } from 'react';
import { TermLabel, TermList } from '../glossary/Glossary';
import type { EditInfo } from '../portassist/assistApi';
import { NewAccess, ToolButtons, ToolDialog, useEditInfo, type Tool } from '../portassist/PortTools';
import { num } from '../utils/format';
import { SwitchTable, type SwitchColumn } from '../remote/SwitchTable';
import type { OpeningsApi, OpeningsData, OpeningsRouter } from './openingsApi';
import {
  addressFact, FAMILY_LABEL, ipv6Fact, openingsHead, openingsNotes, ORIGIN_LABEL, portLines, portText, protocolText, readAtText, reasonText, RISK_LABEL, stateText,
  targetName, type PortLine, upnpFact,
} from './openingsModel';
import { portControl, PortSwitchHint, SILENT } from './PortSwitches';
import { useOpenings } from './useOpenings';

const COLUMNS: SwitchColumn[] = [
  { label: 'Name' }, { label: 'Ziel' }, { label: 'Port außen' }, { label: 'Dienst (vermutet)' }, { label: 'Absender' }, { label: 'Risiko' },
  { label: 'Port innen', rare: true }, { label: 'Art', rare: true }, { label: 'IP-Version', rare: true }, { label: 'Abschnitt', rare: true },
];

const Sub = ({ children }: { children: React.ReactNode }) => <span className="switch-sub">{children}</span>;

function cells({ name, opening: o, on, control }: PortLine): React.ReactNode[] {
  const first = <>{name || '—'}{on && control?.silent && <Sub>{SILENT}</Sub>}</>;
  if (!o) return [first, ...COLUMNS.slice(1).map((c, i) => (i === 4 && !on ? 'Ausgeschaltet' : '—'))];
  const reason = reasonText(o);
  return [
    first,
    <>{targetName(o)}{o.ip && o.device && <Sub>{o.ip}</Sub>}</>,
    <>{portText(o.outside_ports, o)}<Sub>{protocolText(o)}</Sub></>,
    o.service?.name ?? '—',
    o.sources.join(', ') || 'alle',
    <>
      {on ? <span className={`openings-badge openings-badge--${o.risk}`}>{RISK_LABEL[o.risk]}</span> : 'Ausgeschaltet'}
      {on && reason !== '—' && <Sub>{reason}</Sub>}
    </>,
    portText(o.inside_ports, o), ORIGIN_LABEL[o.origin], FAMILY_LABEL[o.family], o.section,
  ];
}

function Fact({ label, value, note, good }: { label: string; value: React.ReactNode; note?: string; good?: boolean }) {
  return (
    <div className="weekly-fact">
      <dt><TermLabel text={label} /></dt>
      <dd>{good ? <span className="openings-badge--low">✓ {value}</span> : value}{note && <small>{note}</small>}</dd>
    </div>
  );
}

const TOOLS: SwitchColumn = { label: 'Bearbeiten' };

function RouterBlock({ router, api, info, onDone }: { router: OpeningsRouter; api: OpeningsApi; info: EditInfo | null; onDone: () => void }) {
  const [tool, setTool] = useState<{ key: string; tool: Tool } | null>(null);
  const edit = api.edit;
  // One internet router per block: its own permission and its own removed ones.
  const own = info && { ...info, routers: info.routers.filter(r => r.id === router.id) };
  const canEdit = !!edit && !!own && !!router.switches?.length;
  const state = stateText(router);
  const lines = portLines(router);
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
          {edit && own && <NewAccess api={edit} info={own} expert onChanged={onDone} />}
          {lines.length === 0 ? <div className="settings-info">Keine Freigabe gefunden.</div> : (
            <SwitchTable
              label={`Freigaben auf ${router.name}`} columns={canEdit ? [...COLUMNS, TOOLS] : COLUMNS}
              lines={lines.map((l, i) => {
                const { control: c } = l;
                const open = c !== null && tool?.key === c.key;
                return {
                  key: `${l.id}-${i}`, off: !l.on, control: portControl(c, api, onDone),
                  cells: [...cells(l), c ? <ToolButtons line={c} open={open} onOpen={t => setTool({ key: c.key, tool: t })} change /> : '—'],
                  below: open && edit && own
                    ? <ToolDialog key={tool.tool} tool={tool.tool} api={edit} info={own} router={router.id} line={c} all={router.switches ?? []} onChanged={onDone} onClose={() => setTool(null)} /> : undefined,
                };
              })}
            />
          )}
          <PortSwitchHint router={router} assistant={!!edit && !!own} />
          {(router.not_shown ?? 0) > 0 && <div className="settings-info">{router.not_shown} weitere Freigaben sind nicht aufgeführt.</div>}
          <dl className="weekly-factrow openings-facts">
            <Fact label="Internet-Zone" value={list(router.zones)} />
            <Fact label="Internet-Adresse" {...addressFact(router)} />
            <Fact label="IPv6 am Anschluss" {...ipv6Fact(router)} />
            <Fact label="UPnP" {...upnpFact(router)} />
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
      <div className="settings-info">Gelesen am {readAtText(router.read_at)} Uhr.</div>
    </section>
  );
}

export function OpeningsView({ api, initial = null }: { api: OpeningsApi; initial?: OpeningsData | null }) {
  const { data, error, busy, refresh, reload } = useOpenings(api, initial);
  const { info, reload: reloadInfo } = useEditInfo(api.edit);
  const changed = () => { reload(); reloadInfo(); };
  const head = data && openingsHead(data);
  const notes = data ? openingsNotes(data) : [];
  return (
    <div className="weekly--expert openings--expert">
      {error && <div className="weekly-gaps" role="status"><p>{error} {data && 'Angezeigt wird der letzte Stand.'}</p></div>}
      {!data && !error && <div className="view-empty" role="status">Wird geprüft …</div>}
      {head && <div className={`weekly-verdict weekly-verdict--${head.tone}`}><strong>{head.title}.</strong> {head.sub}</div>}
      {notes.length > 0 && <div className="weekly-gaps">{notes.map(n => <p key={n}>{n}</p>)}</div>}
      {data?.routers.map(r => <RouterBlock key={r.id} router={r} api={api} info={info} onDone={changed} />)}
      {(data || error) && (
        <div><button type="button" className="weekly-button" disabled={busy} onClick={refresh}>{busy ? 'Wird geprüft …' : 'Neu prüfen'}</button></div>
      )}
      <div className="settings-info">Begriffe: <TermList ids={['port-forward', 'upnp', 'wan-ip']} /></div>
      <div className="settings-info">
        Gelesen werden die Firewall-Einstellungen des Internet-Routers und die Liste der UPnP-Freigaben, nur beim Öffnen
        dieser Ansicht und höchstens alle zehn Minuten. Von außen getestet wird nichts. Am Router ändert sich nur
        etwas, wenn du eine Freigabe anlegst, änderst, löschst oder schaltest. Der Dienst ist aus der Portnummer geschlossen.
      </div>
    </div>
  );
}
