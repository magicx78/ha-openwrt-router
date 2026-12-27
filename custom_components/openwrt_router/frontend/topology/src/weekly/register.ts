/**
 * register.ts — the weekly report as the Enterprise tab "Wochenbericht"
 * (order 65, after "Zeitreise"). Tabs get no props, so the panel hands its
 * client over once with installWeekly.
 */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { WeeklyApi } from './weeklyApi';
import { WeeklyReportView } from './WeeklyReportView';

let api: WeeklyApi | null = null;

export function installWeekly(client: WeeklyApi): void {
  api = client;
}

registerEnterpriseTab({
  id: 'weekly',
  title: 'Wochenbericht',
  order: 65,
  component: () => (api ? React.createElement(WeeklyReportView, { api }) : null),
  isAvailable: () => api !== null,
});
