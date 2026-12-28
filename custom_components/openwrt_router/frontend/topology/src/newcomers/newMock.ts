/** newMock.ts — DEV ONLY: invented new devices (?newmock=off|default|block|quiet|outside). */

import { TopologyFetchError } from '../api';
import type { NewApi, NewDevice, NewDevices } from './newApi';

const at = (minutes: number) => Math.round(Date.now() / 1000) - minutes * 60;

const device = (id: string, more: Partial<NewDevice>): NewDevice => ({
  id, state: 'open', name: null, named: false, vendor: null, mac: '02:00:00:00:00:01', ip: '192.0.2.40', private: false,
  link: 'wifi', router: 'AP Wohnzimmer', ssid: 'Beispiel-Heim', first: at(3), last: at(0), decided: null, here: true, own: false,
  like_blocked: false, guess: null, internet_off: false, ...more,
});

export function mockNew(scenario = 'default'): NewDevices {
  const known = device('d2', { name: 'Annas-Handy', guess: 'Annas Handy', private: true, mac: '02:00:00:00:00:02', first: at(90) });
  const devices = [
    device('d1', { name: 'Galaxy-Tab', private: true }),
    known,
    device('d3', { vendor: 'Beispiel GmbH', mac: '00:00:5e:00:53:03', link: 'cable', router: 'Hauptrouter', ssid: null, first: at(3000), here: false }),
    device('d4', { name: 'Mein Laptop', own: true, mac: '00:00:5e:00:53:04', first: at(20) }),
    device('d5', { name: 'Fernseher Bad', named: true, state: 'allowed', decided: at(2000), mac: '00:00:5e:00:53:05' }),
    device('d6', { name: 'Toms-Handy', private: true, state: 'blocked', decided: at(4000), internet_off: scenario === 'block' ? true : false, mac: '02:00:00:00:00:06' }),
    device('d7', { name: 'Besuch', private: true, state: 'guest', decided: at(500), here: false, mac: '02:00:00:00:00:07' }),
  ];
  return {
    enabled: scenario !== 'off',
    strict: false,
    phones: [{ id: 'p1', name: 'Mein Handy', chosen: scenario !== 'off' }, { id: 'p2', name: 'Tablet Küche', chosen: false }],
    can_block: scenario === 'block' || scenario === 'outside',
    devices: scenario === 'off' ? [] : scenario === 'quiet' ? [known] : devices,
  };
}

export function createMockNewApi(scenario: string): NewApi {
  let data = mockNew(scenario);
  return {
    load: async () => data,
    save: async s => {
      data = { ...data, enabled: s.enabled, strict: s.strict, phones: data.phones.map(p => ({ ...p, chosen: s.phones.includes(p.id) })) };
      return data;
    },
    decide: async (id, decision, more = {}) => {
      if (decision === 'block' && scenario === 'outside' && !more.not_mine) throw new TopologyFetchError('HTTP 409', 409, 'confirm_required');
      const state = decision === 'allow' ? 'allowed' : decision === 'block' ? 'blocked' : decision;
      data = {
        ...data,
        devices: data.devices.map(d => (d.id !== id ? d : {
          ...d, state, name: more.name ?? (more.same ? d.guess : d.name), decided: at(0), guess: null, internet_off: state === 'blocked' && data.can_block,
        })),
      };
      return data;
    },
    test: async () => ({ sent: data.phones.filter(p => p.chosen).length }),
  };
}
