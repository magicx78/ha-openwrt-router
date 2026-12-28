/** register.ts — DHCP of all routers as the Enterprise tab "Adressen (DHCP)". */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { DhcpApi } from './dhcpApi';
import { DhcpTab } from './DhcpView';

let api: DhcpApi | null = null;

export function installDhcp(client: DhcpApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'dhcp',
  title: 'Adressen (DHCP)',
  order: 17,
  component: () => (api ? React.createElement(DhcpTab, { api }) : null),
  isAvailable: () => api !== null && api.isAdmin(),
});
