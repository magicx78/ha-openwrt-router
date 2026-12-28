/** register.ts — the firewall as the Enterprise tab "Firewall" (order 24, before the open ports). */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { FirewallApi } from './firewallApi';
import { FirewallView } from './FirewallView';

let api: FirewallApi | null = null;

/** Tabs get no props, so the panel hands its client over once. */
export function installFirewall(client: FirewallApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'firewall',
  title: 'Firewall',
  order: 24,
  component: () => (api ? React.createElement(FirewallView, { api }) : null),
  isAvailable: () => api?.isAdmin() === true,
});
