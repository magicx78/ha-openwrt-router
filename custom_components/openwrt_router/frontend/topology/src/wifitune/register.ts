/**
 * register.ts — the fleet Wi-Fi tuning as the Enterprise tab
 * "WLAN-Abstimmung" (order 45, right after WiFi Intelligence). Tabs get no
 * props, so the panel hands its client over once with installTune.
 */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { TuneApi } from './tuneModel';
import { TuneView } from './TuneView';
import { ChoiceSection } from '../choice/ChoiceCard';
import type { ChoiceApi } from '../choice/choiceModel';

let api: TuneApi | null = null;
let choice: ChoiceApi | null = null;

export function installTune(client: TuneApi, choiceClient: ChoiceApi | null = null): void {
  api = client;
  if (choiceClient) choice = choiceClient;
}

registerEnterpriseTab({
  id: 'wifitune',
  title: 'WLAN-Abstimmung',
  order: 45,
  component: () => (api ? React.createElement(TuneView, { api, below: choice && React.createElement(ChoiceSection, { api: choice }) }) : null),
  isAvailable: () => api !== null,
});
