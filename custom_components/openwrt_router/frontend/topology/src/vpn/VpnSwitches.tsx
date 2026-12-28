/** The buttons for a tunnel and for the DDNS service; absent for users who may not switch. */

import React from 'react';
import { SwitchControl } from '../remote/SwitchControl';
import { AccessSwitches, EntrySwitches } from './SingleSwitches';
import type { Ddns, VpnApi, VpnTunnel } from './vpnApi';
import { DDNS_ALL_OFF, DDNS_ALL_ON, DDNS_OFF, DDNS_ON, VPN_OFF, VPN_ON } from './vpnModel';

/** `singles`: also a list of the single accesses; "Experte" has them in its table. */
export function TunnelSwitch({ tunnel, api, onDone, singles = true }: { tunnel: VpnTunnel; api: VpnApi; onDone: () => void; singles?: boolean }) {
  if (!tunnel.switch || tunnel.up === null) return null;
  const several = (tunnel.access?.length ?? 0) > 0;
  return (
    <>
      <SwitchControl entity={tunnel.switch} name={`VPN ${tunnel.name}`} on={tunnel.up || tunnel.problem} offLabel={several ? 'Ganzes VPN ausschalten' : undefined} onLabel={several ? 'Ganzes VPN einschalten' : undefined} offText={VPN_OFF} onText={VPN_ON} setSwitch={api.setSwitch} timed openUntil={tunnel.open_until} onDone={onDone} />
      {singles && <AccessSwitches tunnel={tunnel} api={api} onDone={onDone} />}
    </>
  );
}

export function DdnsSwitch({ ddns, api, onDone, singles = true }: { ddns: Ddns; api: VpnApi; onDone: () => void; singles?: boolean }) {
  if (!ddns.switch || ddns.state === null) return null;
  const several = ddns.entries.length > 1;
  // With every entry off on its own there is nothing to start for all.
  const any = ddns.entries.some(e => e.enabled);
  return (
    <>
      {any && <SwitchControl entity={ddns.switch} name={ddns.name} on={ddns.state !== 'off'} offLabel={several ? 'Alle ausschalten' : undefined} onLabel={several ? 'Alle einschalten' : undefined} offText={several ? DDNS_ALL_OFF : DDNS_OFF} onText={several ? DDNS_ALL_ON : DDNS_ON} setSwitch={api.setSwitch} onDone={onDone} />}
      {singles && <EntrySwitches ddns={ddns} api={api} onDone={onDone} />}
    </>
  );
}
