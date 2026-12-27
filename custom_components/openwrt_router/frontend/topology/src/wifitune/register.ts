/**
 * register.ts — the fleet Wi-Fi tuning as the Enterprise tab
 * "WLAN-Abstimmung" (order 45, right after WiFi Intelligence). Tabs get no
 * props, so the panel hands its client over once with installTune.
 */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { TuneApi } from './tuneModel';
import { TuneView } from './TuneView';

let api: TuneApi | null = null;

export function installTune(client: TuneApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'wifitune',
  title: 'WLAN-Abstimmung',
  order: 45,
  component: () => (api ? React.createElement(TuneView, { api }) : null),
  isAvailable: () => api !== null,
});
