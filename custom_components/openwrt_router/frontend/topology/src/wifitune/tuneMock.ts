/** DEV/TEST ONLY — an invented fleet (?tune=auto|admin|tuned|unknown|scan); dropped from the production build. */

import type { TuneApi, TuneData, TuneStep } from './tuneModel';

const step = (extra: Partial<TuneStep>): TuneStep => ({
  router: 'AP Test', radio: 'phy0', band: '2.4g', channel_now: 1, channel: 6, width_mhz: 20, class: 'auto', reasons: [],
  source: 'fleet', order: null, conflicts_before: null, conflicts_after: null, neighbours_now: null,
  neighbours_target: null, rollback_channel: 1, ...extra,
});

const NO_SCAN = { running: false, started_at: null, radios: [] };
const LOCKED = { released: false, writer: false, state: 'locked' };

export const MOCK_TUNE_AUTO: TuneData = {
  state: 'improvable_auto', routers: 7, radios: 13, conflicts: 9, after_auto: 6, after_all: 4,
  counts: { auto: 3, admin: 2, never: 1 },
  ideas: [{ kind: 'narrower_width', band: '5g', width_mhz: 80, left: 1, instead_of: 3 }],
  steps: [
    step({ router: 'AP Keller', order: 1, conflicts_before: 5, conflicts_after: 3, neighbours_now: 7, neighbours_target: 2 }),
    step({ router: 'AP Flur', channel: 11, order: 2, conflicts_before: 3, conflicts_after: 2 }),
    step({ router: 'AP Büro', radio: 'phy1', band: '5g', channel_now: 36, channel: 44, width_mhz: 20, rollback_channel: 36, order: 3, source: 'neighbours', conflicts_before: 4, conflicts_after: 4, neighbours_now: 8, neighbours_target: 1 }),
    step({ router: 'Router Test', radio: 'phy1', band: '5g', channel_now: 36, channel: 100, width_mhz: 80, rollback_channel: 36, class: 'admin', reasons: ['dfs_target'] }),
    step({ router: 'AP Dach', channel_now: 6, channel: 11, rollback_channel: 6, class: 'admin', reasons: ['uplink_parent_possible', 'neighbours_worse'], neighbours_now: 1, neighbours_target: 6 }),
    step({ router: 'AP Laden', channel_now: 11, channel: 1, rollback_channel: 11, class: 'never', reasons: ['mesh_link'] }),
  ],
  neighbours: {
    known: true,
    radios: [
      { router: 'AP Keller', radio: 'phy0', band: '2.4g', channel: 1, scanned: true, age_s: 1500, networks: 9, on_own_channel: 7, failed: null },
      { router: 'AP Büro', radio: 'phy1', band: '5g', channel: 36, scanned: true, age_s: 1200, networks: 4, on_own_channel: 8, failed: null },
      { router: 'AP Laden', radio: 'phy0', band: '2.4g', channel: 11, scanned: false, age_s: null, networks: null, on_own_channel: null, failed: null },
      { router: 'Router Test', radio: 'phy1', band: '5g', channel: 36, scanned: false, age_s: null, networks: null, on_own_channel: null, failed: 'invalid_argument' },
    ],
    bands: [
      { band: '2.4g', channels: [
        { channel: 1, networks: 4, strongest_dbm: -52, points: 9 },
        { channel: 6, networks: 3, strongest_dbm: -71, points: 5 },
        { channel: 11, networks: 2, strongest_dbm: -80, points: 2 },
      ] },
      { band: '5g', channels: [
        { channel: 36, networks: 3, strongest_dbm: -60, points: 8 },
        { channel: 44, networks: 1, strongest_dbm: -82, points: 1 },
      ] },
    ],
    scan: { running: false, started_at: 1_798_000_000, radios: [
      { router: 'AP Keller', radio: 'phy0', band: '2.4g', outcome: 'scanned' },
      { router: 'AP Laden', radio: 'phy0', band: '2.4g', outcome: 'uplink_radio' },
      { router: 'Router Test', radio: 'phy1', band: '5g', outcome: 'cac_unknown' },
    ] },
  },
  automation: LOCKED,
  can_scan: true,
};

/** The real fleet of 2026-12-21 as the backend answers it (role names only). */
export const MOCK_TUNE_ADMIN: TuneData = {
  state: 'improvable_admin', routers: 7, radios: 14, conflicts: 11, after_auto: 11, after_all: 9,
  counts: { auto: 0, admin: 2, never: 0 }, ideas: [],
  steps: [
    step({ router: 'ap5', radio: 'phy2', band: '5g', channel_now: 36, channel: 52, width_mhz: 80, rollback_channel: 36, class: 'admin', reasons: ['dfs_target'] }),
    step({ router: 'gateway', radio: 'phy1', band: '5g', channel_now: 36, channel: 100, width_mhz: 160, rollback_channel: 36, class: 'admin', reasons: ['dfs_target'] }),
  ],
  neighbours: { known: false, radios: [], bands: [], scan: NO_SCAN },
  automation: LOCKED, can_scan: true, status: 'off',
};

export const MOCK_TUNE_TUNED: TuneData = {
  ...MOCK_TUNE_ADMIN, state: 'tuned', conflicts: 4, after_auto: 4, after_all: 4, counts: { auto: 0, admin: 0, never: 0 }, steps: [],
};

export const MOCK_TUNE_UNKNOWN: TuneData = {
  ...MOCK_TUNE_TUNED, state: 'unknown', routers: 0, radios: 0, conflicts: 0, after_auto: 0, after_all: 0,
};

const SCENARIOS: Record<string, TuneData> = {
  auto: MOCK_TUNE_AUTO, admin: MOCK_TUNE_ADMIN, tuned: MOCK_TUNE_TUNED, unknown: MOCK_TUNE_UNKNOWN,
};

export function createMockTuneApi(admin: boolean, scenario = 'auto'): TuneApi {
  let data: TuneData = { ...(SCENARIOS[scenario] ?? MOCK_TUNE_AUTO), can_scan: admin };
  if (scenario === 'scan') data = { ...data, neighbours: { ...data.neighbours, scan: { ...data.neighbours.scan, running: true } } };
  return {
    load: async () => data,
    scan: async () => {
      data = { ...data, neighbours: { ...data.neighbours, scan: { ...data.neighbours.scan, running: true } } };
      return { started: true, reason: null };
    },
  };
}
