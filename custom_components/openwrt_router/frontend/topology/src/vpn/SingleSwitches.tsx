/** One of several: every VPN access and every DynDNS entry with a button of its own (both views). */

import React from 'react';
import { StatePill } from '../brand/Controls';
import { SwitchControl, type SwitchProps } from '../remote/SwitchControl';
import type { Ddns, DdnsEntry, VpnAccess, VpnApi, VpnTunnel } from './vpnApi';
import { ACCESS_OFF, ACCESS_ON, ACCESS_USED, ddnsStateText, ENTRY_OFF, ENTRY_ON, singleEntries } from './vpnModel';

export const accessControl = (a: VpnAccess, api: VpnApi, onDone: () => void): SwitchProps | null => (a.switch ? {
  entity: a.switch, name: `VPN-Zugang ${a.name}`, on: a.enabled, offText: ACCESS_OFF, onText: ACCESS_ON, usedText: ACCESS_USED,
  setSwitch: api.setSwitch, timed: true, openUntil: a.open_until, onDone,
} : null);

export const entryControl = (e: DdnsEntry, service: string, api: VpnApi, onDone: () => void): SwitchProps | null => (e.switch && e.state !== null ? {
  entity: e.switch, name: `${service} ${e.name}`, on: e.state !== 'off', offText: ENTRY_OFF, onText: ENTRY_ON, setSwitch: api.setSwitch, onDone,
} : null);

/** What keeps an access from working although it is on. */
export function AccessNotes({ access: a, className }: { access: VpnAccess; className: string }) {
  return (
    <>
      {a.no_address && <span className={className}>Auf dem Router ist für diesen Zugang keine Adresse eingetragen. So kommt nichts durch.</span>}
      {a.same_address_as && <span className={className}>{`Hat dieselbe Adresse wie ${a.same_address_as}. Im VPN kann immer nur einer von beiden arbeiten.`}</span>}
    </>
  );
}

export const ACCESS_HINT = 'Die Zugänge lassen sich hier auch einzeln schalten, sobald Home Assistant per SSH auf den Router kommt.';

export function AccessSwitches({ tunnel, api, onDone }: { tunnel: VpnTunnel; api: VpnApi; onDone: () => void }) {
  if (tunnel.access === undefined || tunnel.access?.length === 0) return null;
  if (tunnel.access === null) {
    return <div className="simple-note">{ACCESS_HINT}</div>;
  }
  return (
    <>
      <h3 className="remote-single">Zugänge einzeln schalten</h3>
      <ul className="remote-ports" aria-label={`Zugänge von ${tunnel.name} einzeln schalten`}>
        {tunnel.access.map(a => {
          const control = accessControl(a, api, onDone);
          return (
          <li key={a.id}>
            <div className="remote-ports__name">{a.name}</div>
            <div><StatePill tone={a.enabled ? 'on' : 'off'}>{a.enabled ? 'Eingeschaltet' : 'Ausgeschaltet'}</StatePill></div>
            {(a.no_address || a.same_address_as) && <div className="simple-note"><AccessNotes access={a} className="remote-line" /></div>}
            {control && <SwitchControl {...control} />}
          </li>
          );
        })}
      </ul>
    </>
  );
}

export function EntrySwitches({ ddns, api, onDone }: { ddns: Ddns; api: VpnApi; onDone: () => void }) {
  if (!singleEntries(ddns)) return null;
  return (
    <>
      <h3 className="remote-single">Einträge einzeln schalten</h3>
      <ul className="remote-ports" aria-label={`Einträge von ${ddns.name} einzeln schalten`}>
        {ddns.entries.map((e, i) => {
          const control = entryControl(e, ddns.name, api, onDone);
          return (
          <li key={`${e.name ?? ''}-${i}`}>
            <div className="remote-ports__name">{e.name ?? '—'}</div>
            <div className="simple-note">{e.domain ? `${e.domain}, ` : ''}{ddnsStateText(e)}</div>
            {control && <SwitchControl {...control} />}
          </li>
          );
        })}
      </ul>
    </>
  );
}
