/** register.ts — the router updates as the Enterprise tab "Updates" (order 15, after "Konfiguration"). */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { FirmwareApi } from './firmwareApi';
import { FirmwareTab } from './FirmwareUpdates';

let api: FirmwareApi | null = null;

export function installFirmware(client: FirmwareApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'firmware',
  title: 'Updates',
  order: 15,
  component: () => (api ? React.createElement(FirmwareTab, { api }) : null),
  isAvailable: () => api !== null && api.isAdmin(),
});
