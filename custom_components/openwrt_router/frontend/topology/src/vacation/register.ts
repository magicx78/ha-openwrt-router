/**
 * register.ts — the holiday mode as the Enterprise tab "Urlaubsmodus"
 * (order 47, after the Wi-Fi night rest), the same card as in "Einfach".
 */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { VacationApi } from './vacationApi';
import { VacationCard } from './VacationCard';

let api: VacationApi | null = null;

export function installVacation(client: VacationApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'vacation',
  title: 'Urlaubsmodus',
  order: 47,
  component: () => (api ? React.createElement('div', { className: 'vacation-tab' }, React.createElement(VacationCard, { api })) : null),
  isAvailable: () => api !== null,
});
