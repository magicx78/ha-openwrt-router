/** register.ts — the open ports as the Enterprise tab "Portfreigaben" (order 25, after the Security Center). */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { OpeningsApi } from './openingsApi';
import { OpeningsView } from './OpeningsView';

let api: OpeningsApi | null = null;

/** Tabs get no props, so the panel hands its client over once. */
export function installOpenings(client: OpeningsApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'openings',
  title: 'Portfreigaben',
  order: 25,
  component: () => (api ? React.createElement(OpeningsView, { api }) : null),
  isAvailable: () => api?.isAdmin() === true,
});
