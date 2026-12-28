/** The buttons for a tunnel and for the DDNS service; absent for users who may not switch. */

import React from 'react';
import { SwitchControl } from '../remote/SwitchControl';
import type { Ddns, VpnApi, VpnTunnel } from './vpnApi';
import { DDNS_OFF, DDNS_ON, VPN_OFF, VPN_ON } from './vpnModel';

export function TunnelSwitch({ tunnel, api, onDone }: { tunnel: VpnTunnel; api: VpnApi; onDone: () => void }) {
  if (!tunnel.switch || tunnel.up === null) return null;
  return <SwitchControl entity={tunnel.switch} name={`VPN ${tunnel.name}`} on={tunnel.up || tunnel.problem} offText={VPN_OFF} onText={VPN_ON} setSwitch={api.setSwitch} timed openUntil={tunnel.open_until} onDone={onDone} />;
}

export function DdnsSwitch({ ddns, api, onDone }: { ddns: Ddns; api: VpnApi; onDone: () => void }) {
  if (!ddns.switch || ddns.state === null) return null;
  return <SwitchControl entity={ddns.switch} name={ddns.name} on={ddns.state !== 'off'} offText={DDNS_OFF} onText={DDNS_ON} setSwitch={api.setSwitch} onDone={onDone} />;
}
