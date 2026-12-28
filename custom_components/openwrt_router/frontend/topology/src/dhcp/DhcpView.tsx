/**
 * DhcpView — "Adressen (DHCP)" in "Experte": every network with its routers,
 * ranges, options, IPv6 and all reserved addresses.
 */

import React, { useState } from 'react';
import { BigSwitch, StatePill } from '../brand/Controls';
import type { DhcpApi, DhcpDevice, DhcpNet, DhcpNetwork, DhcpState } from './dhcpApi';
import { IPV6_MODES, deviceName, headline, leaseText, networkName, poolChange, poolForm, reasonText, routerNote, runShownBelow, timeText } from './dhcpModel';
import { Ask, DeviceLine, Findings, Head, Permission, RunPanel, SearchButton } from './DhcpParts';
import { countLabel } from '../utils/format';
import { useDhcp, type Dhcp } from './useDhcp';

function Field({ label, hint, wide, children }: { label: string; hint?: string; wide?: boolean; children: React.ReactNode }) {
  return (
    <label className={wide ? 'dhcp-field dhcp-field--wide' : 'dhcp-field'}>
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}

export function PoolForm({ net, dhcp, at, onClose }: { net: DhcpNet; dhcp: Dhcp; at: string; onClose: () => void }) {
  const [form, setForm] = useState(() => poolForm(net));
  const set = (field: keyof typeof form) => (e: { target: { value: string } }) => setForm(old => ({ ...old, [field]: e.target.value }));
  const change = poolChange(net, form);
  const input = (field: 'first' | 'last' | 'lease_time' | 'dns' | 'gateway') => (
    <input type="text" value={form[field]} onChange={set(field)} autoComplete="off" autoCapitalize="none" spellCheck={false} />
  );
  const mode = (field: 'ra' | 'dhcpv6') => (
    <select value={form[field]} onChange={set(field)}>
      {IPV6_MODES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
    </select>
  );
  return (
    <form className="dhcp-form" onSubmit={e => { e.preventDefault(); if (change) void dhcp.propose(at, change); }}>
      <Field label="Erste Adresse">{input('first')}</Field>
      <Field label="Letzte Adresse">{input('last')}</Field>
      <Field label="Gültigkeit" hint="Zum Beispiel 30m, 12h, 7d oder infinite">{input('lease_time')}</Field>
      <Field label="DNS-Server" hint="Leer: der Router selbst. Mehrere mit Komma trennen">{input('dns')}</Field>
      <Field label="Gateway" hint="Leer: der Router selbst">{input('gateway')}</Field>
      <Field label="IPv6 bekannt machen (RA)">{mode('ra')}</Field>
      <Field label="IPv6-Adressen (DHCPv6)">{mode('dhcpv6')}</Field>
      <Field label="Weitere DHCP-Optionen" hint="Je Zeile eine: Nummer, Komma, Wert. Beispiel für einen Zeitserver: 42,192.168.1.10" wide>
        <textarea rows={3} value={form.options} onChange={set('options')} spellCheck={false} />
      </Field>
      <div className="dhcp-actions">
        <button type="submit" className="simple-link btn-go" disabled={dhcp.busy || !change}>Änderung ansehen</button>
        <button type="button" className="simple-link" onClick={() => { dhcp.cancel(); onClose(); }}>Abbrechen</button>
      </div>
    </form>
  );
}

function stateText(net: DhcpNet): string {
  if (net.serves) return 'Verteilt Adressen';
  if (net.paused) return 'Hält sich zurück, weil ein anderer verteilt';
  if (net.active) return 'Soll verteilen, tut es aber nicht';
  return net.proto === 'dhcp' ? 'Bekommt seine Adresse selbst von einem anderen' : 'Verteilt keine Adressen';
}

/** The last change was about this range. */
const runOn = (net: DhcpNet, dhcp: Dhcp): boolean => dhcp.state?.run?.entry_id === net.router && dhcp.state.run.key === net.interface;

export function RouterRow({ net, dhcp, at }: { net: DhcpNet; dhcp: Dhcp; at: string }) {
  const [open, setOpen] = useState(false);
  const pct = net.size > 0 ? Math.min(100, Math.round((100 * net.used) / net.size)) : 100;
  const running = dhcp.state?.run?.state === 'running';
  const facts: Array<[string, string]> = [
    ['Bereich', `${net.first} – ${net.last}`],
    ['Gültigkeit', leaseText(net.lease_time)],
    ['DNS-Server', net.dns.join(', ') || 'Router selbst'],
    ['Gateway', net.gateway_option ?? 'Router selbst'],
    ...(net.options.length ? [['Weitere Optionen', net.options.join(' | ')] as [string, string]] : []),
    ['IPv6', net.prefixes.length ? `${net.prefixes.join(', ')}, ${countLabel(net.leases6, 'Adresse', 'Adressen')} vergeben` : 'kein IPv6-Netz'],
  ];
  return (
    <li className="dhcp-device">
      <div className="dhcp-row">
        <div className="dhcp-row__text">
          <span className="dhcp-row__name">{net.title}{net.gateway ? ' (Hauptrouter)' : ''}</span>
          <span className="dhcp-row__ip">{net.address} · {net.interface}</span>
          <span className="dhcp-row__sub"><StatePill tone={net.serves ? 'on' : net.active || net.paused ? 'warn' : 'off'}>{stateText(net)}</StatePill></span>
        </div>
        {net.proto === 'static' && net.changeable && (
          <BigSwitch
            on={net.active} label={`${net.title} verteilt Adressen in ${networkName(net)}`} disabled={dhcp.busy || running}
            onChange={on => void dhcp.propose(at, { kind: 'server', router: net.router, interface: net.interface, on })}
          />
        )}
      </div>
      {net.active && (
        <>
          <div className="dhcp-meter" role="img" aria-label={`${net.used} von ${net.size} Adressen belegt`}>
            <span className={pct >= 85 ? 'dhcp-meter__bar dhcp-meter__bar--high' : 'dhcp-meter__bar'} style={{ width: `${pct}%` }} />
          </div>
          <p className="simple-note">{net.used} von {net.size} Adressen belegt</p>
          <dl className="simple-facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
          {!net.changeable && <p className="simple-note">{reasonText('needs_ssh')}</p>}
          {net.changeable && !open && <button type="button" className="simple-link btn-go" onClick={() => setOpen(true)}>Bereich und Optionen ändern</button>}
          {open && <PoolForm key={`${net.first}-${net.last}-${net.lease_time}-${net.dns.join()}-${net.options.join()}-${net.ra}-${net.dhcpv6}`} net={net} dhcp={dhcp} at={at} onClose={() => setOpen(false)} />}
        </>
      )}
      <Ask at={at} dhcp={dhcp} />
      {runOn(net, dhcp) && <RunPanel dhcp={dhcp} />}
    </li>
  );
}

/** Address, name and IPv6 ending of one device; without ``device`` for one that is not here yet. */
export function HostForm({ device, net, dhcp, at, onClose }: { device?: DhcpDevice; net: DhcpNet; dhcp: Dhcp; at: string; onClose: () => void }) {
  const [mac, setMac] = useState('');
  const [ip, setIp] = useState(device?.reserved ?? device?.ip ?? '');
  const [name, setName] = useState(device?.host_name ?? '');
  const [hostid, setHostid] = useState(device?.hostid ?? '');
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    void dhcp.propose(at, {
      kind: 'reserve', router: net.router, interface: net.interface, mac: device?.mac ?? mac.trim(), ip: ip.trim(),
      ...(name.trim() !== (device?.host_name ?? '') ? { name: name.trim() } : {}),
      ...(hostid.trim() !== (device?.hostid ?? '') ? { hostid: hostid.trim() } : {}),
    });
  };
  const text = (value: string, onChange: (v: string) => void, placeholder?: string) => (
    <input type="text" value={value} placeholder={placeholder} onChange={e => onChange(e.target.value)} autoComplete="off" autoCapitalize="none" spellCheck={false} />
  );
  return (
    <form className="dhcp-form" onSubmit={submit}>
      {!device && <Field label="MAC-Adresse" hint="Steht meist auf dem Gerät">{text(mac, setMac, '00:11:22:33:44:55')}</Field>}
      <Field label="Feste Adresse">{text(ip, setIp)}</Field>
      <Field label="Name im Netz" hint="Unter diesem Namen ist das Gerät erreichbar">{text(name, setName)}</Field>
      <Field label="IPv6-Endung" hint="Leer lassen, wenn du sie nicht brauchst">{text(hostid, setHostid)}</Field>
      <div className="dhcp-actions">
        <button type="submit" className="simple-link btn-go" disabled={dhcp.busy || ip.trim() === '' || (!device && mac.trim() === '')}>Änderung ansehen</button>
        <button type="button" className="simple-link" onClick={() => { dhcp.cancel(); onClose(); }}>Abbrechen</button>
      </div>
    </form>
  );
}

function ExpertDevice({ device, network, net, dhcp }: { device: DhcpDevice; network: DhcpNetwork; net: DhcpNet | undefined; dhcp: Dhcp }) {
  const [open, setOpen] = useState(false);
  const at = `tab-${network.id}-${device.mac}`;
  const facts = [
    device.mac, device.manufacturer, device.host_name && `Name im Netz: ${device.host_name}`, device.hostid && `IPv6-Endung: ${device.hostid}`,
    device.kind === 'lease' && device.expires ? `gültig bis ${timeText(device.expires)}` : null,
  ].filter(Boolean).join(' · ');
  return (
    <DeviceLine device={device} served={network.served} dhcp={dhcp} at={at}>
      <p className="simple-note dhcp-mac">{facts}</p>
      {device.kind !== 'router' && device.changeable && net && network.served && !open && (
        <button type="button" className="simple-link dhcp-edit" aria-label={`Feste Adresse von ${deviceName(device)} bearbeiten`} onClick={() => setOpen(true)}>Adresse und Namen festlegen</button>
      )}
      {open && net && <HostForm key={`${device.reserved}-${device.host_name}-${device.hostid}`} device={device} net={net} dhcp={dhcp} at={at} onClose={() => setOpen(false)} />}
    </DeviceLine>
  );
}

export function NetworkSection({ network, state, dhcp }: { network: DhcpNetwork; state: DhcpState; dhcp: Dhcp }) {
  const [adding, setAdding] = useState(false);
  const [onlyFixed, setOnlyFixed] = useState(false);
  const main = network.routers.find(r => r.router === network.router && r.active);
  const devices = network.devices.filter(d => !onlyFixed || d.reserved || d.mac === state.run?.key);
  const at = `tab-${network.id}`;
  return (
    <section className="settings-card dhcp dhcp--expert">
      <h3 className="dhcp-title">{networkName(network)} <span>{network.subnet}</span></h3>
      <Findings findings={network.findings} state={state} dhcp={dhcp} at={at} />
      <h4>Router in diesem Netz</h4>
      <ul className="dhcp-devices">{network.routers.map(r => <RouterRow key={`${r.router}-${r.interface}`} net={r} dhcp={dhcp} at={`${at}-${r.router}`} />)}</ul>
      <h4>Geräte und feste Adressen</h4>
      <label className="dhcp-check"><input type="checkbox" checked={onlyFixed} onChange={e => setOnlyFixed(e.target.checked)} /><span>Nur feste Adressen zeigen</span></label>
      <ul className="dhcp-devices dhcp-devices--expert">
        {devices.map(d => <ExpertDevice key={d.mac} device={d} network={network} net={main} dhcp={dhcp} />)}
      </ul>
      {devices.length === 0 && <p className="simple-note">Hier steht noch nichts.</p>}
      {main?.changeable && !adding && <button type="button" className="simple-link btn-go" onClick={() => setAdding(true)}>Feste Adresse für ein anderes Gerät</button>}
      {main && adding && <><HostForm net={main} dhcp={dhcp} at={`${at}-add`} onClose={() => setAdding(false)} /><Ask at={`${at}-add`} dhcp={dhcp} /></>}
    </section>
  );
}

export function DhcpTab({ api, initial = null }: { api: DhcpApi; initial?: DhcpState | null }) {
  const dhcp = useDhcp(api, initial);
  const { state } = dhcp;
  if (!api.isAdmin()) return <div className="settings-info">Die Adressen im Netz sehen nur Administratoren.</div>;
  if (!state) return <div className="settings-info" role="status">{dhcp.offline ? 'Das hat nicht geklappt. Versuche es in einer Minute noch einmal.' : 'Die Router werden gefragt …'}</div>;
  const head = headline(state);
  const note = routerNote(state);
  return (
    <div className="dhcp-tab">
      <section className="settings-card dhcp dhcp--expert">
        <Head tone={head.tone} text={head.text} />
        <Permission dhcp={dhcp} />
        {!runShownBelow(state) && !state.networks.some(n => n.routers.some(r => runOn(r, dhcp))) && <RunPanel dhcp={dhcp} />}
        <div className="dhcp-actions">
          <button type="button" className="simple-link" disabled={dhcp.busy || state.run?.state === 'running'} onClick={() => void dhcp.refresh()}>Router neu einlesen</button>
          {state.read_at !== null && <span className="simple-note">Stand {timeText(state.read_at)}</span>}
        </div>
        <Ask at="page" dhcp={dhcp} />
        {note && <p className="simple-note">{note}</p>}
        <SearchButton dhcp={dhcp} />
      </section>
      {state.networks.map(n => <NetworkSection key={n.id} network={n} state={state} dhcp={dhcp} />)}
      {state.outside.length > 0 && (
        <section className="settings-card dhcp dhcp--expert">
          <h3 className="dhcp-title">Feste Adressen ohne passendes Netz</h3>
          <p className="simple-note">Diese Einträge wirken nicht, weil ihre Adresse in keinem Netz des Routers liegt. Meist sind sie von früher.</p>
          <ul className="dhcp-devices">
            {state.outside.map(h => (
              <li key={`${h.router}-${h.section}`} className="dhcp-device">
                <div className="dhcp-row">
                  <div className="dhcp-row__text">
                    <span className="dhcp-row__name">{h.name ?? 'Eintrag ohne Namen'}</span>
                    <span className="dhcp-row__ip">{h.ip}</span>
                    <span className="dhcp-row__sub">{h.title} · {h.macs.join(', ')}</span>
                  </div>
                  <button type="button" className="simple-link" disabled={dhcp.busy} onClick={() => void dhcp.propose(`outside-${h.router}-${h.section}`, { kind: 'release', router: h.router, section: h.section })}>Löschen</button>
                </div>
                <Ask at={`outside-${h.router}-${h.section}`} dhcp={dhcp} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
