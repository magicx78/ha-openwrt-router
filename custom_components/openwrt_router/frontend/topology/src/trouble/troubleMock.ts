/** troubleMock.ts — DEV ONLY: invented devices (dropped from the build). */

import type { TroubleApi, TroubleData, TroubleDevice } from './troubleModel';

const device = (n: number, over: Partial<TroubleDevice>): TroubleDevice => ({
  mac: `02:00:5E:10:00:0${n}`, name: 'Gerät', router_name: 'Flur', band: '2.4g', online: true, drops: 24, days: 5,
  fails: { no_address: 0, refused: 0, login: 0 }, outages: 0, rssi_mean: -62, weak_share: 0.02,
  reason: 'unknown', certainty: 'unknown', about: null, hour: null, ...over,
});

const DEVICES: TroubleDevice[] = [
  device(1, { name: 'Fernseher Schlafzimmer', drops: 41, days: 7, rssi_mean: -79, weak_share: 0.74, reason: 'weak', certainty: 'guess' }),
  device(2, { name: 'Türklingel', drops: 28, days: 6, router_name: 'Hauptrouter', rssi_mean: -74, weak_share: 0.35, reason: 'better_router', certainty: 'guess', about: 'Flur' }),
  device(3, { name: 'Saugroboter', drops: 4, days: 3, fails: { no_address: 0, refused: 0, login: 19 }, reason: 'login', certainty: 'measured' }),
  device(4, { name: 'Drucker', drops: 14, days: 5, reason: 'time', certainty: 'guess', hour: 3, outages: 2 }),
  device(5, { name: null, band: '5g' }),
  device(6, { name: 'Waschmaschine', drops: 0, days: 0, fails: { no_address: 9, refused: 0, login: 0 }, reason: 'no_address', certainty: 'measured' }),
];

export function mockTrouble(scenario: string): TroubleData {
  const hints = scenario === 'hints';
  const empty = scenario === 'empty';
  return {
    state: scenario as TroubleData['state'], counted_days: scenario === 'learning' ? 1 : 7, watched: empty ? 0 : 31, asleep: empty ? 0 : 3,
    total: hints ? DEVICES.length : 0, devices: hints ? DEVICES : [],
    weak_total: hints ? 2 : 0,
    weak: hints ? [
      { mac: '02:00:5E:10:00:11', name: 'Gartenkamera', router_name: 'Flur', rssi_mean: -80 },
      { mac: '02:00:5E:10:00:12', name: 'Waage', router_name: 'Hauptrouter', rssi_mean: -78 },
    ] : [],
  };
}

export const createMockTroubleApi = (scenario: string): TroubleApi => ({ trouble: () => Promise.resolve(mockTrouble(scenario)) });
