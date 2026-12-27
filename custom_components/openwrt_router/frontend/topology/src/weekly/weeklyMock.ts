/** DEV/TEST ONLY — invented weeks (?weeklymock); dropped from the production build. */

import type { WeeklyApi, WeeklyData, WeeklyDay, WeeklyReport } from './weeklyApi';

const MON = Date.UTC(2026, 11, 14);
const iso = (day: number): string => new Date(MON + day * 86_400_000).toISOString().slice(0, 10);
const ts = (day: number, hour: number): number => MON / 1000 + day * 86_400 + (hour - 1) * 3600;
const day = (n: number, extra: Partial<WeeklyDay> = {}): WeeklyDay =>
  ({ date: iso(n), ratio: 0.999, rx: 21e9 + n * 1e9, tx: 3e9, peak: 24 + (n % 3), down_s: 0, ...extra });
const router = (id: string, name: string, extra = {}) =>
  ({ id, name, ratio: 0.999, up_s: 604_000, down_s: 0, wan_s: 0, rx: null, tx: null, ...extra });

export const QUIET_WEEK: WeeklyReport = {
  start: iso(-7), end: iso(-1), final: true, recorded_from: null,
  coverage: { ratio: 0.999, incidents: 0.999 },
  days: [-7, -6, -5, -4, -3, -2, -1].map(n => day(n)),
  routers: [router('gw', 'Router Test', { wan_s: 603_000, rx: 130e9, tx: 20e9 }), router('ap', 'AP Test')],
  devices_peak: 26, new_devices: { count: 0, items: [] },
  incidents: { info: 0, warning: 0, critical: 0, groups: [], items: [], items_total: 0 },
};

export const BUSY_WEEK: WeeklyReport = {
  start: iso(0), end: iso(6), final: true, recorded_from: null,
  coverage: { ratio: 0.78, incidents: 0.78 },
  internet: { ratio: 0.77, offline_s: 3600, availability_pct: 99.23, recorded_from: null },
  days: [day(0), day(1), day(2, { ratio: 0, rx: null, tx: null, peak: null }), day(3, { ratio: 0.46 }), day(4), day(5, { down_s: 4500 }), day(6)],
  routers: [
    router('gw', 'Router Test', { ratio: 0.78, up_s: 471_000, wan_s: 470_000, rx: 162.4e9, tx: 21.7e9 }),
    router('ap', 'AP Test', { ratio: 0.78, up_s: 467_000, down_s: 4500 }),
  ],
  devices_peak: 27,
  new_devices: {
    count: 3,
    items: [
      { ts: ts(5, 18), mac: '02:00:00:00:0A:01', name: 'tablet-test', router: 'AP Test', private: true },
      { ts: ts(4, 9), mac: '00:00:5E:00:53:02', name: 'steckdose-test', router: 'Router Test', private: false },
      { ts: ts(1, 12), mac: '00:00:5E:00:53:03', name: null, router: 'AP Test', private: false },
    ],
  },
  incidents: {
    info: 1, warning: 1, critical: 2,
    groups: [
      { type: 'internet_outage', severity: 'critical', count: 2, duration_s: 3600, open: 0, routers: ['Router Test'] },
      { type: 'router_unreachable', severity: 'warning', count: 1, duration_s: 4500, open: 0, routers: ['AP Test'] },
      { type: 'wan_ip_changed', severity: 'info', count: 1, duration_s: 600, open: 0, routers: ['Router Test'] },
    ],
    items: [
      { type: 'router_unreachable', severity: 'warning', routers: ['AP Test'], start: ts(5, 14), end: ts(5, 14) + 4500, duration_s: 4500 },
      { type: 'internet_outage', severity: 'critical', routers: ['Router Test'], start: ts(4, 20), end: ts(4, 20) + 2700, duration_s: 2700 },
      { type: 'wan_ip_changed', severity: 'info', routers: ['Router Test'], start: ts(4, 19), end: ts(4, 19) + 600, duration_s: 600 },
      { type: 'internet_outage', severity: 'critical', routers: ['Router Test'], start: ts(0, 7), end: ts(0, 7) + 900, duration_s: 900 },
    ],
    items_total: 4,
  },
};

export const RUNNING_WEEK: WeeklyReport = {
  ...QUIET_WEEK, start: iso(7), end: iso(13), final: false, days: [day(7), day(8)],
};

export const MOCK_WEEKLY: WeeklyData = {
  generated_at: ts(8, 23), time_zone: 'Europe/Berlin', settings: { notify: false },
  current: RUNNING_WEEK, reports: [BUSY_WEEK, QUIET_WEEK],
};

export function createMockWeeklyApi(isAdmin: boolean): WeeklyApi {
  return {
    isAdmin: () => isAdmin,
    load: async () => MOCK_WEEKLY,
    setNotify: async notify => ({ notify }),
  };
}
