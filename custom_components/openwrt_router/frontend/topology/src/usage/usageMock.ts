/** DEV/TEST ONLY — invented usage (?usagemock[=scenario]); dropped from the production build. */

import type { UsageApi, UsageData, UsageDay, UsageDevice } from './usageApi';

const GB = 1e9;
const NOW = Date.UTC(2026, 11, 27, 19) / 1000;
const iso = (back: number): string => new Date((NOW - back * 86_400) * 1000).toISOString().slice(0, 10);
const day = (back: number, down: number | null, extra: Partial<UsageDay> = {}): UsageDay =>
  ({ date: iso(back), down: down === null ? null : down * GB, up: down === null ? null : 2 * GB, measured_s: down === null ? 0 : 86_000, complete: back > 0 && down !== null, ...extra });

const device = (n: number, name: string | null, down: number, up: number, extra: Partial<UsageDevice> = {}): UsageDevice => ({
  mac: `02:00:00:00:0A:0${n}`, ha_name: name, hostname: null, manufacturer: null, vendor: null, random_mac: true, router: 'AP Test',
  last_seen: NOW, down_bps: 200_000, up_bps: 20_000, unusual: [],
  windows: { '1h': { down: down * GB / 10, up: up * GB / 10 }, '24h': { down: down * GB, up: up * GB }, '7d': { down: down * 6 * GB, up: up * 6 * GB } },
  ...extra,
});

export const USUAL: UsageData = {
  generated_at: NOW,
  verdict: { state: 'usual', reason: null, directions: [] },
  now: { down_bps: 26e6, up_bps: 1.2e6, cause: { direction: 'down', who: 'device', device: 0 } },
  day: {
    days_needed: 5,
    days: [
      day(14, null), day(13, null), day(12, null), day(11, 18), day(10, 22), day(9, 19), day(8, 25), day(7, 21), day(6, 34),
      day(5, 17), day(4, 23), day(3, 9, { complete: false, measured_s: 36_000 }), day(2, 20), day(1, 28), day(0, 14, { measured_s: 68_000 }),
    ],
    down: { state: 'usual', days: 10, median: 21.5 * GB, highest: 34 * GB, limit: 34 * GB },
    up: { state: 'usual', days: 10, median: 2 * GB, highest: 2 * GB, limit: 4 * GB },
  },
  devices: {
    state: 'ready', routers_on: 7, routers: 7, all_wifi: true, measured_s: 86_400,
    rows: [
      device(1, 'Fernseher Wohnzimmer', 9.4, 0.2, { down_bps: 24e6 }),
      device(2, 'Tablet Test', 3.1, 0.3),
      device(3, 'Laptop Test', 1.6, 0.5),
      device(4, 'Handy Test', 0.9, 0.2),
      device(5, 'Kamera Test', 0.05, 0.7),
      device(6, null, 0.3, 0.05, { hostname: 'radio-test' }),
      device(7, null, 0.001, 0.001),
    ],
  },
};

const more = (d: UsageData): UsageData => ({
  ...d,
  verdict: { state: 'more', reason: 'day', directions: ['down'] },
  day: d.day && {
    ...d.day, days: [...d.day.days.slice(0, -1), day(0, 91, { measured_s: 68_000 })], down: { ...d.day.down, state: 'more' },
  },
  devices: {
    ...d.devices,
    rows: [device(3, 'Laptop Test', 78, 0.5, { down_bps: 24e6, unusual: ['down'] }), ...d.devices.rows.filter(r => r.ha_name !== 'Laptop Test')],
  },
});

const off: UsageData['devices'] = { state: 'off', routers_on: 0, routers: 7, all_wifi: false, measured_s: 0, rows: [] };

export const SCENARIOS: Record<string, UsageData> = {
  usual: USUAL,
  more: more(USUAL),
  upload: { ...USUAL, verdict: { state: 'more', reason: 'now', directions: ['up'] }, now: { down_bps: 1e6, up_bps: 18e6, cause: { direction: 'up', who: 'not_wifi', device: null } } },
  off: { ...USUAL, now: { ...USUAL.now, cause: { direction: 'down', who: 'unclear', device: null } }, devices: off },
  learning: {
    ...USUAL,
    verdict: { state: 'learning', reason: null, directions: [] },
    now: { down_bps: 30_000, up_bps: 8_000, cause: null },
    day: {
      days_needed: 5, days: [...Array.from({ length: 12 }, (_, i) => day(14 - i, null)), day(2, 20), day(1, 28), day(0, 0.4)],
      down: { state: 'learning', days: 2, median: 24 * GB, highest: 28 * GB, limit: 36 * GB },
      up: { state: 'learning', days: 2, median: 2 * GB, highest: 2 * GB, limit: 4 * GB },
    },
    devices: { ...USUAL.devices, measured_s: 4000, routers_on: 5, all_wifi: false },
  },
  unknown: {
    ...USUAL, verdict: { state: 'unmeasured', reason: null, directions: [] }, now: { down_bps: null, up_bps: null, cause: null }, day: null,
    devices: { ...off, state: 'starting', routers_on: 7 },
  },
};

export function createMockUsageApi(isAdmin: boolean, scenario = 'usual'): UsageApi {
  let data = SCENARIOS[scenario] ?? USUAL;
  return {
    isAdmin: () => isAdmin,
    load: async () => data,
    enable: async () => (data = { ...data, devices: { ...USUAL.devices, state: 'starting', measured_s: 0, rows: [] } }),
  };
}
