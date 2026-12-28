/** One of several: every VPN access and every DynDNS entry with a button of its own (both views). */

import React from 'react';
import { SwitchControl } from '../remote/SwitchControl';
import type { Ddns, VpnApi, VpnTunnel } from './vpnApi';
import { ACCESS_OFF, ACCESS_ON, ACCESS_USED, ddnsStateText, ENTRY_OFF, ENTRY_ON, singleEntries } from './vpnModel';

export function AccessSwitches({ tunnel, api, onDone }: { tunnel: VpnTunnel; api: VpnApi; onDone: () => void }) {
  if (tunnel.access === undefined || tunnel.access?.length === 0) return null;
  if (tunnel.access === null) {
    return <div className="simple-note">Die Zugänge lassen sich hier auch einzeln schalten, sobald Home Assistant per SSH auf den Router kommt.</div>;
  }
  return (
    <>
      <h3 className="remote-single">Zugänge einzeln schalten</h3>
      <ul className="remote-ports" aria-label={`Zugänge von ${tunnel.name} einzeln schalten`}>
        {tunnel.access.map(a => (
          <li key={a.id}>
            <div className="remote-ports__name">{a.name}</div>
            <div className="simple-note">{a.enabled ? 'Eingeschaltet' : 'Ausgeschaltet'}</div>
            {a.no_address && <div className="simple-note">Auf dem Router ist für diesen Zugang keine Adresse eingetragen. So kommt nichts durch.</div>}
            {a.same_address_as && <div className="simple-note">{`Hat dieselbe Adresse wie ${a.same_address_as}. Im VPN kann immer nur einer von beiden arbeiten.`}</div>}
            {a.switch && (
              <SwitchControl entity={a.switch} name={`VPN-Zugang ${a.name}`} on={a.enabled} offText={ACCESS_OFF} onText={ACCESS_ON} usedText={ACCESS_USED} setSwitch={api.setSwitch} timed openUntil={a.open_until} onDone={onDone} />
            )}
          </li>
        ))}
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
        {ddns.entries.map((e, i) => (
          <li key={`${e.name ?? ''}-${i}`}>
            <div className="remote-ports__name">{e.name ?? '—'}</div>
            <div className="simple-note">{e.domain ? `${e.domain}, ` : ''}{ddnsStateText(e)}</div>
            {e.switch && e.state !== null && (
              <SwitchControl entity={e.switch} name={`${ddns.name} ${e.name}`} on={e.state !== 'off'} offText={ENTRY_OFF} onText={ENTRY_ON} setSwitch={api.setSwitch} onDone={onDone} />
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
