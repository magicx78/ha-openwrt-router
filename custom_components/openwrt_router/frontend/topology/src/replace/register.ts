/** register.ts — replacing a router as the Enterprise tab "Router ersetzen". */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { ReplaceApi } from './replaceApi';
import { ReplaceRouterTab } from './ReplaceRouter';

let api: ReplaceApi | null = null;

export function installReplace(client: ReplaceApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'replace',
  title: 'Router ersetzen',
  order: 17,
  component: () => (api ? React.createElement(ReplaceRouterTab, { api }) : null),
  isAvailable: () => api !== null && api.isAdmin(),
});
