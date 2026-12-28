/** FirewallCard — view "Einfach": who may go where, is that safe, and a switch in every row. */

import React, { useState } from 'react';
import { BigSwitch, StatePill } from '../brand/Controls';
import { ROUTER, type FirewallApi, type FirewallData } from './firewallApi';
import {
  destText, deviceRule, everyday, findingText, firewallHead, fleetFindings, fleetNetworks, inNetwork, LEVEL_TONE, networkName, networkSentence, readAtText,
  rolesOf, routerStateText, ruleDetail, ruleName, SIGN, simpleRows, sourceText, type FleetFinding, type FleetNetwork, type FleetRow, type Roles,
} from './firewallModel';
import { AllowNote, ChangePanel, RoleSelect } from './parts';
import { useFirewall, type Firewall } from './useFirewall';

interface Common { fw: Firewall; data: FirewallData; roles: Roles; locked: boolean }

export function FindingItem({ finding, fw, roles, locked, several }: { finding: FleetFinding; fw: Firewall; roles: Roles; locked: boolean; several: boolean }) {
  const tone = LEVEL_TONE[finding.level];
  const text = findingText(finding, roles);
  return (
    <li className={`simple-problem simple-tone--${tone}`}>
      <span className="simple-sign" aria-hidden="true">{SIGN[tone]}</span>
      <div>
        <div className="simple-problem__title">{text.title}</div>
        {several && <div className="simple-problem__names">{finding.routers.map(r => r.name).join(', ')}</div>}
        <div className="simple-problem__advice">{text.why} {text.fix}</div>
        {finding.ops.length > 0 && (
          <button
            type="button" className="simple-link btn-go" disabled={locked}
            onClick={() => fw.ask({ title: `Beheben: ${text.title}`, done: `„${text.title}“ behoben`, routers: finding.routers.map(r => r.id), ops: finding.ops })}
          >
            Beheben
          </button>
        )}
      </div>
    </li>
  );
}

function Row({ row, fw, data, roles, locked }: Common & { row: FleetRow }) {
  const from = sourceText(row.src, roles);
  const to = destText(row.dest, roles);
  const ask = (allow: boolean) => fw.ask({
    title: allow ? `${from} dürfen ${to}?` : `${from} dürfen nicht mehr ${to}?`,
    routers: row.routers.map(r => r.id), ops: [{ op: 'access', src: row.src, dest: row.dest, allow }],
  });
  const label = row.dest === ROUTER ? 'Einstellungen des Routers' : networkName(row.dest, roles);
  return (
    <li className="wall-row">
      <div className="wall-line">
        <div className="wall-line__text">
          <div className="wall-line__name">{label}</div>
          <div className="wall-line__sub">
            {row.allowed === null
              ? `Nicht überall gleich. Erlaubt auf: ${row.routers.filter(r => r.allowed).map(r => r.name).join(', ')}. Gesperrt auf: ${row.routers.filter(r => !r.allowed).map(r => r.name).join(', ')}.`
              : <StatePill tone={row.allowed ? 'on' : 'off'}>{row.allowed ? 'Erlaubt' : row.exceptions.some(e => e.rule.enabled) ? 'Gesperrt, mit Ausnahmen' : 'Gesperrt'}</StatePill>}
            {row.basics && row.allowed === false && <div className="wall-basics">Adressen und Namen bekommt das Netz trotzdem.</div>}
          </div>
        </div>
        <BigSwitch on={row.allowed} label={`${from} dürfen ${to}`} disabled={locked} onChange={ask} />
      </div>
      {row.exceptions.length > 0 && (
        <ul className="wall-exceptions">
          {row.exceptions.map(({ rule, routers }) => (
            <li key={rule.key} className="wall-line">
              <div className="wall-line__text">
                <div className="wall-line__name">{ruleName(rule)}</div>
                <div className="wall-line__sub">{rule.target === 'ACCEPT' ? 'Ausnahme, erlaubt:' : 'Ausnahme, gesperrt:'} {ruleDetail(rule, data.devices)}</div>
              </div>
              <BigSwitch
                on={rule.enabled} label={`Ausnahme ${ruleName(rule)}`} disabled={locked}
                onChange={on => fw.ask({ title: on ? `„${ruleName(rule)}“ einschalten?` : `„${ruleName(rule)}“ ausschalten?`, routers, ops: [{ op: 'enable', key: rule.key, on }] })}
              />
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

/** "Guests may use the printer": one device of the home network, without ports and addresses. */
function ShareDevice({ net, fw, data, roles, locked, home }: Common & { net: FleetNetwork; home: FleetNetwork }) {
  const [ip, setIp] = useState('');
  const devices = data.devices.filter(d => d.name !== null && inNetwork(d.ip, home.addresses));
  const device = devices.find(d => d.ip === ip);
  const routers = net.rows.find(r => r.dest === home.zone)?.routers.map(r => r.id) ?? [];
  if (devices.length === 0 || routers.length === 0) return null;
  const from = sourceText(net.zone, roles);
  return (
    <details className="simple-help wall-share">
      <summary>Ein einzelnes Gerät freigeben</summary>
      <div className="wall-share__form">
        <label>
          Welches Gerät aus dem Heimnetz soll erreichbar sein?
          <select className="weekly-select" value={ip} onChange={e => setIp(e.target.value)}>
            <option value="">Gerät auswählen</option>
            {devices.map(d => <option key={d.ip} value={d.ip}>{d.name}</option>)}
          </select>
        </label>
        <button
          type="button" className="simple-link btn-go" disabled={locked || !device}
          onClick={() => device && fw.ask({ title: `${from} dürfen zu „${device.name}“?`, routers, ops: [deviceRule(net.zone, home.zone, device, roles)] })}
        >
          Freigeben
        </button>
        <div className="simple-note">Die Ausnahme gilt für die jetzige Adresse des Geräts. Gib ihm im Router eine feste Adresse, damit sie auch später passt.</div>
      </div>
    </details>
  );
}

function NetworkBlock({ net, home, ...common }: Common & { net: FleetNetwork; home: FleetNetwork | undefined }) {
  const { roles } = common;
  const rows = simpleRows(net, roles);
  const apart = home && net !== home && net.role !== 'vpn' && net.rows.find(r => r.dest === home.zone)?.allowed === false;
  return (
    <section className="wall-network">
      <h3>{networkName(net.zone, roles)}</h3>
      <p className="simple-note">{networkSentence(net, roles)}</p>
      <ul className="simple-list">{rows.map(row => <Row key={row.dest} row={row} {...common} />)}</ul>
      {apart && home && <ShareDevice net={net} home={home} {...common} />}
    </section>
  );
}

function Content({ fw, data }: { fw: Firewall; data: FirewallData }) {
  const roles = rolesOf(data.routers);
  const locked = fw.busy || data.run?.state === 'running';
  const common: Common = { fw, data, roles, locked };
  const head = firewallHead(data);
  const findings = fleetFindings(data);
  const networks = fleetNetworks(data);
  const home = networks.find(n => n.role === 'home');
  const notes = data.routers.map(routerStateText).filter((t): t is string => t !== null);
  const forwards = data.routers.reduce((n, r) => n + (r.port_forwards ?? 0) + (r.rules ?? []).filter(x => x.owner === 'ports' && x.enabled && !everyday(x)).length, 0);
  return (
    <>
      <div className={`simple-problem simple-tone--${head.tone}`}>
        <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
        <div>
          <div className="simple-problem__title">{head.title}</div>
          <div className="simple-problem__advice">{head.sub}</div>
        </div>
      </div>
      <ChangePanel fw={fw} roles={roles} />
      {findings.length > 0 && (
        <ul className="simple-list wall-findings">
          {findings.map(f => <FindingItem key={f.id} finding={f} fw={fw} roles={roles} locked={locked} several={data.routers.length > 1} />)}
        </ul>
      )}
      {notes.map(n => <div key={n} className="simple-note">{n}</div>)}
      {networks.length > 0 && <h3 className="wall-title">Wer darf wohin?</h3>}
      {networks.map(net => <NetworkBlock key={net.zone} net={net} home={home} {...common} />)}
      {networks.length > 0 && data.routers.some(r => r.internet_live) && (
        <section className="wall-network">
          <h3>Aus dem Internet</h3>
          <p className="simple-note">
            {forwards === 0
              ? 'Von außen kommt nichts herein, was nicht jemand von innen angefordert hat.'
              : 'Von außen kommt nur herein, was als Portfreigabe eingetragen ist.'}
            {' '}Freigaben stehen in der Karte „Aus dem Internet erreichbar“.
          </p>
        </section>
      )}
      {networks.length > 0 && (
        <details className="simple-help" open={findings.some(f => f.kind === 'role_unknown') || undefined}>
          <summary>Wofür ist welches Netz?</summary>
          <p>Home Assistant schließt das aus dem Namen. Stimmt etwas nicht, sag es hier. Am Router ändert sich dadurch nichts.</p>
          <ul className="wall-roles">
            {networks.map(net => (
              <li key={net.zone}>
                <span>Netz „{net.zone}“</span>
                <RoleSelect zone={net.zone} role={net.role} chosen={net.chosen} disabled={locked} onChange={role => fw.setRole(net.zone, role)} />
              </li>
            ))}
          </ul>
        </details>
      )}
      <AllowNote fw={fw} />
    </>
  );
}

export function FirewallCard({ api, initial = null }: { api: FirewallApi; initial?: FirewallData | null }) {
  // Before the hook: nobody else may cause a request that is refused anyway.
  return api.isAdmin() ? <AdminCard api={api} initial={initial} /> : null;
}

function AdminCard({ api, initial }: { api: FirewallApi; initial: FirewallData | null }) {
  const fw = useFirewall(api, initial);
  const { data, error, busy } = fw;
  const readAt = data && data.routers.length > 0 ? Math.min(...data.routers.map(r => r.read_at)) : null;
  const shown = fw.request !== null || data?.run != null;
  return (
    <section className="simple-card wall">
      <h2>Netze trennen (Firewall)</h2>
      {error && !shown && <div className="simple-note" role="status">{error} {data && 'Angezeigt wird der letzte Stand.'}</div>}
      {!data && !error && <div className="simple-note" role="status">Wird geprüft …</div>}
      {data && <Content fw={fw} data={data} />}
      {(data || error) && (
        <button type="button" className="simple-link" disabled={busy || data?.run?.state === 'running'} onClick={fw.refresh}>
          {busy ? 'Einen Moment …' : 'Neu prüfen'}
        </button>
      )}
      {readAt !== null && <div className="simple-note">Gelesen am {readAtText(readAt)} Uhr. Nur Administratoren sehen diese Karte.</div>}
    </section>
  );
}
