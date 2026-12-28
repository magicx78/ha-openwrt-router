/**
 * register.ts — the Wi-Fi night rest as the Enterprise tab "WLAN-Nachtruhe"
 * (order 46, right after the Wi-Fi tuning), the same card as in "Einfach".
 */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { NightApi } from './nightApi';
import { NightRestCard } from './NightRestCard';

let api: NightApi | null = null;

export function installNight(client: NightApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'nightrest',
  title: 'WLAN-Nachtruhe',
  order: 46,
  component: () => (api ? React.createElement('div', { className: 'night-tab' }, React.createElement(NightRestCard, { api, always: true })) : null),
  isAvailable: () => api !== null,
});
