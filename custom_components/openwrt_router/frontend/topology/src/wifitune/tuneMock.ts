/** DEV/TEST ONLY — an invented fleet (?tune=auto|admin|tuned|unknown|scan); dropped from the production build. */

import type { TuneApi, TuneData, TuneStep } from './tuneModel';

const step = (extra: Partial<TuneStep>): TuneStep => ({
  router: 'AP Test', radio: 'phy0', band: '2.4g', channel_now: 1, channel: 6, width_mhz: 20, class: 'auto', reasons: [],
  source: 'fleet', order: null, conflicts_before: null, conflicts_after: null, neighbours_now: null,
  neighbours_target: null, rollback_channel: 1, ...extra,
});

const NO_SCAN = { running: false, started_at: null, radios: [] };
const OFF: TuneData['automation'] = { released: true, writer: true, state: 'off', enabled: false, paused: null, night: '03:30', runs: [], can_switch: true };

const NOT_MEASURED = { strong: 0, medium: 0, weak: 0, not_heard: 0, unknown: 0 };

export const MOCK_TUNE_AUTO: TuneData = {
  measured: {
    harmless: 4, measured: 6,
    counts: { strong: 1, medium: 1, weak: 2, not_heard: 2, unknown: 3 },
    pairs: [
      { band: '2.4g', type: 'same_channel', radios: ['AP Flur phy0', 'AP Keller phy0'], heard: 'strong', signal_dbm: -58 },
      { band: '2.4g', type: 'same_channel', radios: ['AP Büro phy0', 'AP Dach phy0'], heard: 'medium', signal_dbm: -71 },
      { band: '2.4g', type: 'same_channel', radios: ['AP Dach phy0', 'AP Keller phy0'], heard: 'weak', signal_dbm: -84 },
      { band: '5g', type: 'overlap', radios: ['AP Büro phy1', 'AP Flur phy1'], heard: 'weak', signal_dbm: -80 },
      { band: '2.4g', type: 'same_channel', radios: ['AP Keller phy0', 'Router Test phy0'], heard: 'not_heard', signal_dbm: null },
      { band: '5g', type: 'same_channel', radios: ['AP Dach phy1', 'AP Keller phy1'], heard: 'not_heard', signal_dbm: null },
      { band: '5g', type: 'overlap', radios: ['AP Büro phy1', 'Router Test phy1'], heard: 'unknown', signal_dbm: null },
      { band: '5g', type: 'overlap', radios: ['AP Flur phy1', 'Router Test phy1'], heard: 'unknown', signal_dbm: null },
      { band: '2.4g', type: 'same_channel', radios: ['AP Laden phy0', 'AP Dach phy0'], heard: 'unknown', signal_dbm: null },
    ],
  },
  advice: [
    { area: 'width', kind: 'narrow_24', band: '2.4g', radios: ['AP Dach phy0'] },
    { area: 'width', kind: 'narrow_band', band: '5g', width_mhz: 80, left: 1, instead_of: 3, today: 4, radios: ['Router Test phy1'], moves: [{ router: 'Router Test', radio: 'phy1', channel_now: 36, width_now: 160, channel: 52, width_mhz: 80, dfs: true }] },
    { area: 'power', kind: 'power_spread', band: '2.4g', min_dbm: 14, max_dbm: 23, radios: ['Router Test phy0: 23 dBm', 'AP Keller phy0: 20 dBm', 'AP Dach phy0: 14 dBm'] },
    { area: 'power', kind: 'power_cochannel', band: '2.4g', signal_dbm: -58, radios: ['AP Flur phy0: 20 dBm', 'AP Keller phy0: 20 dBm'] },
    { area: 'roaming', kind: 'usteer_partial', with: ['AP Keller'], without: ['AP Büro', 'AP Dach', 'AP Flur', 'AP Laden', 'Router Test'] },
    { area: 'roaming', kind: 'roaming_mixed', setting: 'r', networks: 1, with: ['AP Flur', 'AP Keller'], without: ['AP Büro', 'AP Dach'] },
  ],
  roaming: {
    counts: { fault: 1, hint: 1, unknown: 0, ok: 1, off: 1 },
    networks: [
      {
        name: 'Zuhause', number: 1, routers: ['AP Büro', 'AP Dach', 'AP Flur', 'AP Keller'], senders: 7, unread: [], fast: true, neighbours: true, hints: true, state: 'fault',
        checks: [
          { id: 'fast_everywhere', state: 'fault', routers: ['AP Büro', 'AP Dach'] },
          { id: 'domain', state: 'ok', routers: [] },
          { id: 'encryption', state: 'ok', routers: [] },
          { id: 'ft_keys', state: 'ok', routers: [] },
          { id: 'steering', state: 'hint', routers: ['AP Büro'], nowhere: false },
          { id: 'key_retries', state: 'hint', routers: ['AP Büro', 'AP Dach', 'AP Flur', 'AP Keller'] },
        ],
      },
      {
        name: 'Büro', number: 2, routers: ['AP Büro', 'Router Test'], senders: 2, unread: [], fast: true, neighbours: false, hints: false, state: 'hint',
        checks: [
          { id: 'fast_everywhere', state: 'ok', routers: [] },
          { id: 'domain', state: 'hint', routers: ['AP Büro', 'Router Test'], mixed_default: true },
          { id: 'old_wpa', state: 'hint', routers: ['Router Test'] },
        ],
      },
      {
        name: 'Werkstatt', number: 3, routers: ['AP Keller', 'AP Laden'], senders: 3, unread: [], fast: true, neighbours: true, hints: true, state: 'ok',
        checks: [{ id: 'fast_everywhere', state: 'ok', routers: [] }, { id: 'domain', state: 'ok', routers: [] }, { id: 'steering', state: 'ok', routers: [] }],
      },
      { name: 'Geräte', number: 4, routers: ['AP Dach', 'AP Flur', 'Router Test'], senders: 3, unread: [], fast: false, neighbours: false, hints: false, state: 'off', checks: [] },
    ],
  },
  state: 'improvable_auto', routers: 7, radios: 13, conflicts: 9, after_auto: 6, after_all: 4,
  counts: { auto: 3, admin: 2, never: 1 },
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
  automation: OFF,
  can_scan: true,
};

/** The real fleet of 2026-12-21 as the backend answers it (role names only). */
export const MOCK_TUNE_ADMIN: TuneData = {
  measured: {
    harmless: 0, measured: 0, counts: { ...NOT_MEASURED, unknown: 2 },
    pairs: [
      { band: '5g', type: 'overlap', radios: ['ap3 phy1', 'gateway phy1'], heard: 'unknown', signal_dbm: null },
      { band: '5g', type: 'same_channel', radios: ['aP7 wl0', 'ap5 phy2'], heard: 'unknown', signal_dbm: null },
    ],
  },
  advice: [{ area: 'width', kind: 'narrow_band', band: '5g', width_mhz: 80, left: 2, instead_of: 5, today: 7, radios: [], moves: [] }],
  state: 'improvable_admin', routers: 7, radios: 14, conflicts: 11, after_auto: 11, after_all: 9,
  counts: { auto: 0, admin: 2, never: 0 },
  steps: [
    step({ router: 'ap5', radio: 'phy2', band: '5g', channel_now: 36, channel: 52, width_mhz: 80, rollback_channel: 36, class: 'admin', reasons: ['dfs_target'] }),
    step({ router: 'gateway', radio: 'phy1', band: '5g', channel_now: 36, channel: 100, width_mhz: 160, rollback_channel: 36, class: 'admin', reasons: ['dfs_target'] }),
  ],
  neighbours: { known: false, radios: [], bands: [], scan: NO_SCAN },
  automation: OFF, can_scan: true, status: 'off',
};

const narrower = (router: string, channel: number, order: number, before: number, after: number): TuneStep => step({
  router, radio: 'phy1', band: '5g', kind: 'width', source: 'width', channel_now: channel, channel, width_now: 160, width_mhz: 80,
  rollback_channel: channel, rollback_width: 160, order, conflicts_before: before, conflicts_after: after,
});

/** The same installation with what the automatic may do since 1.69.0: four radios from 160 to 80 MHz. */
export const MOCK_TUNE_WIDE: TuneData = {
  ...MOCK_TUNE_ADMIN, state: 'improvable_auto', after_auto: 7, after_all: 7, counts: { auto: 4, admin: 2, never: 0 },
  steps: [narrower('ap3', 60, 1, 7, 5), narrower('gateway', 36, 2, 5, 4), narrower('ap2', 100, 3, 4, 4), narrower('ap4', 116, 4, 4, 3), ...MOCK_TUNE_ADMIN.steps],
};

export const MOCK_TUNE_TUNED: TuneData = {
  ...MOCK_TUNE_ADMIN, state: 'tuned', conflicts: 4, after_auto: 4, after_all: 4, counts: { auto: 0, admin: 0, never: 0 }, steps: [],
  measured: { harmless: 0, measured: 0, counts: NOT_MEASURED, pairs: [] }, advice: [],
};

export const MOCK_TUNE_UNKNOWN: TuneData = {
  ...MOCK_TUNE_TUNED, state: 'unknown', routers: 0, radios: 0, conflicts: 0, after_auto: 0, after_all: 0,
};

const SCENARIOS: Record<string, TuneData> = {
  auto: MOCK_TUNE_AUTO, admin: MOCK_TUNE_ADMIN, wide: MOCK_TUNE_WIDE, tuned: MOCK_TUNE_TUNED, unknown: MOCK_TUNE_UNKNOWN,
};

export function createMockTuneApi(admin: boolean, scenario = 'auto'): TuneApi {
  const base = SCENARIOS[scenario] ?? MOCK_TUNE_AUTO;
  let data: TuneData = { ...base, can_scan: admin, automation: { ...base.automation, can_switch: admin } };
  if (scenario === 'scan') data = { ...data, neighbours: { ...data.neighbours, scan: { ...data.neighbours.scan, running: true } } };
  const auto = (patch: Partial<TuneData['automation']>) => {
    data = { ...data, automation: { ...data.automation, ...patch } };
    return data.automation;
  };
  return {
    load: async () => data,
    scan: async () => {
      data = { ...data, neighbours: { ...data.neighbours, scan: { ...data.neighbours.scan, running: true } } };
      return { started: true, reason: null };
    },
    setAuto: async on => auto({ enabled: on, state: on ? 'on' : 'off', paused: null }),
    setNarrow: async on => {
      const width = (s: TuneData['steps'][number]) => s.kind === 'width';
      const was = base.steps.filter(width);
      const steps = data.steps.map(s => (!width(s) ? s
        : on ? was.find(w => w.router === s.router) ?? s
          : { ...s, class: 'admin' as const, order: null, reasons: ['width_switched_off'] }));
      const count = (c: string) => steps.filter(s => s.class === c).length;
      data = { ...data, steps, counts: { ...data.counts, auto: count('auto'), admin: count('admin') } };
      return auto({ narrow: on });
    },
    runAuto: async () => {
      const s = data.steps.find(x => x.class === 'auto');
      const run = {
        at: 1_798_400_000, trigger: 'admin', result: s ? 'done' : 'nothing_to_do', applied: s ? 1 : 0,
        journal: s ? [s.kind === 'width'
          ? { router: s.router, radio: s.radio, kind: 'width', channel: s.channel, from: s.width_now ?? 160, to: s.width_mhz, outcome: 'applied' }
          : { router: s.router, radio: s.radio, from: s.channel_now, to: s.channel, outcome: 'applied' }] : [],
      };
      return { ...auto({ runs: [run, ...(data.automation.runs ?? [])] }), started: true };
    },
  };
}
