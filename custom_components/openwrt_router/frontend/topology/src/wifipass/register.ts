/** register.ts — the Wi-Fi password as the Enterprise tab "WLAN-Passwort". */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { WifiPassApi } from './wifiPassApi';
import { WifiPasswordTab } from './WifiPassword';

let api: WifiPassApi | null = null;

export function installWifiPass(client: WifiPassApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'wifipass',
  title: 'WLAN-Passwort',
  order: 16,
  component: () => (api ? React.createElement(WifiPasswordTab, { api }) : null),
  isAvailable: () => api !== null && api.isAdmin(),
});
