/** nightMock.ts — DEV ONLY: an invented night rest (?nightmock=off|waiting|resting|skipped|late). */

import { TopologyFetchError } from '../api';
import type { NightApi, NightData, NightNetwork } from './nightApi';
import { nightWarnings } from './nightModel';

const net = (ssid: string, more: Partial<NightNetwork> = {}): NightNetwork => ({
  ssid, selected: false, guest: false, on: true, routers: 3, blocked: null, not_switchable: [], devices: 0, night_devices: [], own_device: false, ...more,
});

export function mockNight(scenario = 'off', admin = true): NightData {
  const on = scenario !== 'off';
  const night = scenario === 'resting' || scenario === 'skipped';
  const networks = [
    net('Beispiel-Gast', { guest: true, selected: on, on: scenario !== 'resting', devices: 1 }),
    net('Beispiel-Heim', { devices: 14, own_device: true, night_devices: [{ name: 'Drucker Büro', why: 'record' }] }),
    net('Beispiel-IoT', { devices: 6, night_devices: [{ name: 'Kamera Hof', why: 'record' }, { name: 'Rauchmelder Flur', why: 'home_assistant' }] }),
    net('Beispiel-Brücke', { blocked: 'uplink' }),
  ];
  return {
    state: !on ? 'off' : scenario === 'resting' ? 'resting' : 'waiting',
    enabled: on, start: '23:00', end: '06:00', days: [0, 1, 2, 3, 4, 5, 6],
    networks: admin ? networks : networks.filter(n => n.selected),
    until: night ? '2026-12-29T06:00:00+01:00' : null,
    skipped: scenario === 'skipped', next_start: on ? '2026-12-29T23:00:00+01:00' : null,
    waking: scenario === 'late' ? [{ ssid: 'Beispiel-Gast', router: 'AP Keller', late: true }] : [],
    can_manage: admin,
  };
}

export function createMockNightApi(scenario: string, admin: boolean): NightApi {
  let data = mockNight(scenario, admin);
  return {
    load: async () => data,
    save: async (s, confirmed) => {
      const networks = data.networks.map(n => ({ ...n, selected: s.networks.includes(n.ssid) }));
      if (s.enabled && !confirmed && networks.some(n => n.selected && nightWarnings(n).length > 0)) throw new TopologyFetchError('HTTP 409', 409, 'confirm_required');
      data = { ...data, ...s, networks, state: s.enabled ? 'waiting' : 'off', until: null, skipped: false, waking: [] };
      return data;
    },
    skip: async skip => {
      data = { ...data, skipped: skip, state: skip ? 'waiting' : 'resting' };
      return data;
    },
  };
}
