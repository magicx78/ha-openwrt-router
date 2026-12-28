/**
 * FixedAddress — "Immer dieselbe Adresse" for one device, wherever the panel
 * shows it. The panel hands its client over once (context); render it only
 * where the details are open, it asks for the state.
 */

import React, { createContext, useContext } from 'react';
import { BigSwitch } from '../brand/Controls';
import type { DhcpApi } from './dhcpApi';
import { addressLine, homeOf } from './dhcpModel';
import { Ask, RunPanel } from './DhcpParts';
import { useDhcp } from './useDhcp';

const DhcpContext = createContext<DhcpApi | undefined>(undefined);
export const DhcpProvider = DhcpContext.Provider;

function Switch({ api, mac }: { api: DhcpApi; mac: string }) {
  const dhcp = useDhcp(api);
  const { state } = dhcp;
  const home = state && homeOf(state, mac);
  // no answer, not in any network, or somebody else hands out the addresses
  if (!home || !home.network.served || home.device.kind === 'router' || !home.device.changeable) return null;
  const { device } = home;
  const at = `device-${device.mac}`;
  const mine = state.run?.key === device.mac;
  return (
    <div className="dhcp dhcp-inline">
      <div className="dhcp-row">
        <div className="dhcp-row__text">
          <span className="dhcp-row__name">Immer dieselbe Adresse</span>
          <span className="dhcp-row__sub">{addressLine(device)}</span>
        </div>
        <BigSwitch
          on={device.reserved !== null} label="Immer dieselbe Adresse" disabled={dhcp.busy || state.run?.state === 'running'}
          onChange={on => void dhcp.propose(at, on ? { kind: 'reserve', mac: device.mac } : { kind: 'release', mac: device.mac }, true)}
        />
      </div>
      <Ask at={at} dhcp={dhcp} />
      {mine && <RunPanel dhcp={dhcp} />}
    </div>
  );
}

export function FixedAddress({ mac }: { mac: string }) {
  const api = useContext(DhcpContext);
  return api?.isAdmin() && mac ? <Switch api={api} mac={mac} /> : null;
}
