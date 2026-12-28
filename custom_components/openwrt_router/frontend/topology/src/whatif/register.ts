/**
 * register.ts — "Was wäre, wenn" as an Enterprise tab (order 66, after the
 * weekly report) and as a section in the detail panel of a router.
 */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { WhatIfApi } from './whatifModel';
import { OutageSection, WhatIfTab } from './WhatIf';

let api: WhatIfApi | null = null;

export function installWhatIf(client: WhatIfApi): void {
  api = client;
}

/** Nothing without a backend (tests, standalone dev mode). */
export function OutageDetail({ routerId }: { routerId: string }) {
  return api ? React.createElement(OutageSection, { api, routerId, key: routerId }) : null;
}

registerEnterpriseTab({
  id: 'whatif',
  title: 'Was wäre, wenn',
  order: 66,
  component: () => (api ? React.createElement(WhatIfTab, { api }) : null),
  isAvailable: () => api !== null,
});
