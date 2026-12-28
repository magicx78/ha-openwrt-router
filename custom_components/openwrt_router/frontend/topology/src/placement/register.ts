/** register.ts — the walk as the Enterprise tab "Aufstellen", right after "WLAN-Abstimmung". */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { PlacementApi } from './placementApi';
import { PlacementCard } from './PlacementCard';

let api: PlacementApi | null = null;

/** null for users who are not administrators: no tab. */
export function installPlacement(client: PlacementApi | null): void {
  api = client;
}

registerEnterpriseTab({
  id: 'placement',
  title: 'Aufstellen',
  order: 46,
  component: () => (api ? React.createElement(PlacementCard, { api, expert: true }) : null),
  isAvailable: () => api !== null,
});
