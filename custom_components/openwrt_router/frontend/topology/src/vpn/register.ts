/**
 * register.ts — VPN and DDNS as the Enterprise tab "VPN & DynDNS" (order 55, after
 * Traffic Analytics). Tabs get no props, so the panel hands its client over
 * once with installVpn.
 */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { VpnApi } from './vpnApi';
import { VpnView } from './VpnView';

let api: VpnApi | null = null;

export function installVpn(client: VpnApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'vpn',
  title: 'VPN & DynDNS',
  order: 55,
  component: () => (api ? React.createElement(VpnView, { api }) : null),
  isAvailable: () => api !== null,
});
