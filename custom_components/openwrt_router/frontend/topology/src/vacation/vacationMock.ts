/** vacationMock.ts — DEV ONLY: an invented holiday (?vacationmock=new|ready|on|back|late). */

import { TopologyFetchError } from '../api';
import type { VacationAdminData, VacationApi, VacationData, VacationNetwork, VacationNews } from './vacationApi';
import { problemOf } from './vacationModel';

const net = (ssid: string, more: Partial<VacationNetwork> = {}): VacationNetwork => ({
  ssid, guest: false, on: true, blocked: null, devices: 0, needed: [], not_switchable: [], ...more,
});

const T = 1798700000;
const NEWS: VacationNews[] = [
  { at: T + 90000, kind: 'new_device', data: { device: 'Tablet', ssid: 'Beispiel-Heim', router: 'AP Keller' }, sent: false },
  { at: T + 50000, kind: 'router_back', data: { router: 'AP Keller', minutes: 42 }, sent: true },
  { at: T + 48000, kind: 'router_down', data: { router: 'AP Keller', since: T + 47000 }, sent: true },
  { at: T + 9000, kind: 'internet', data: { since: T + 8000, minutes: 12 }, sent: true },
];

export function mockVacation(scenario = 'new', admin = true): VacationData {
  const on = scenario === 'on';
  const state = {
    active: on, since: on ? '2026-12-31T08:00:00+01:00' : null, until: on ? '2027-01-10T18:00:00+01:00' : null, waking: scenario === 'late',
  };
  if (!admin) return { ...state, can_manage: false };
  const back = scenario === 'back' || scenario === 'late';
  return {
    ...state, can_manage: true, set_up: scenario !== 'new',
    networks: [
      net('Beispiel-Gast', { guest: true, devices: 1, on: !on }),
      net('Beispiel-Büro', { devices: 2, not_switchable: ['AP Keller'] }),
      net('Beispiel-Heim', { devices: 14, blocked: 'own_device' }),
      net('Beispiel-IoT', { devices: 6, blocked: 'devices', needed: ['Kamera Hof', 'Rauchmelder Flur'] }),
    ],
    ports: [
      { entry_id: 'gw', key: 'a', name: 'Spieleserver', router: 'Gateway', closed: on, blocked: null },
      { entry_id: 'gw', key: 'b', name: 'Webzugang', router: 'Gateway', closed: false, blocked: 'home_assistant' },
      { entry_id: 'gw', key: 'c', name: 'WireGuard', router: 'Gateway', closed: false, blocked: 'router' },
    ],
    ports_option: true,
    targets: [{ id: 'service:mobile_app_handy', name: 'Handy' }, { id: 'service:mobile_app_ipad', name: 'iPad' }],
    chosen: scenario === 'new' ? { networks: [], ports: [], notify: [] } : { networks: ['Beispiel-Gast'], ports: [{ entry_id: 'gw', key: 'a' }], notify: ['service:mobile_app_handy'] },
    vpn: 'running', cloud: false, external_url: false, security: true, auto_channel: true, night_rest: false,
    off: on ? { networks: ['Beispiel-Gast'], ports: ['Spieleserver'] } : { networks: [], ports: [] },
    late: scenario === 'late' ? ['Beispiel-Gast (AP Keller)'] : [],
    news: on || back ? NEWS : [],
    last: back ? { from: T, to: T + 600000, internet: 1, routers: 1, devices: 1, security: 0 } : null,
  };
}

export function createMockVacationApi(scenario: string, admin: boolean): VacationApi {
  let data = mockVacation(scenario, admin);
  const set = (part: Partial<VacationAdminData>) => {
    data = { ...data, ...part } as VacationData;
    return data;
  };
  return {
    load: async () => data,
    start: async s => {
      if (data.can_manage && problemOf(data, s)) throw new TopologyFetchError('HTTP 409', 409, 'last_network');
      return set({
        active: true, since: '2026-12-31T08:00:00+01:00', until: s.until, set_up: true, chosen: s, last: null, news: [],
        off: { networks: s.networks, ports: s.ports.length > 0 ? ['Spieleserver'] : [] },
      });
    },
    stop: async () => set({ active: false, until: null, off: { networks: [], ports: [] }, news: NEWS, last: { from: T, to: T + 600000, internet: 1, routers: 1, devices: 1, security: 0 } }),
    dismiss: async () => set({ last: null, news: [] }),
    test: async () => ({ ok: true }),
  };
}
