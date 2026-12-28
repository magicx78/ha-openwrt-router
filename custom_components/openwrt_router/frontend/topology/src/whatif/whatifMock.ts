/** whatifMock.ts — DEV ONLY: invented answers for the routers of mockData.ts (dropped from the build). */

import type { Fate, Outage, OutageDevice, OutageRouter, WhatIfApi, WhatIfData } from './whatifModel';

const device = (name: string | null, id: string, fate: Fate, over: Partial<OutageDevice> = {}): OutageDevice => ({
  name, id, router: 'aP-Flur', here: true, wifi: true, to: null, dbm: null, why: null, fate, sure: fate !== 'maybe' && fate !== 'moves', ...over,
});
const router = (id: string, name: string, over: Partial<OutageRouter> = {}): OutageRouter => ({
  id, name, fate: 'cut', sure: true, via: null, wifi: false, devices: 2, ...over,
});
const outage = (id: string, name: string, over: Partial<Outage> = {}): Outage => {
  const devices = over.devices ?? [];
  const count = (f: Fate) => devices.filter(d => d.fate === f).length;
  return {
    id, name, main: false, online: true, internet: 'stays', dhcp: false, cable_known: true, only_here: [], routers: [], unsure: [],
    affected: devices.length, ha: 'stays', ha_sure: false, ...over, devices,
    counts: { lost: count('lost'), cut: count('cut'), maybe: count('maybe'), moves: count('moves') },
  };
};

const FLUR = [
  device('Fernseher', '00:11', 'lost', { wifi: false }),
  device('Drucker', '00:12', 'lost'),
  device('Tablet Büro', '00:13', 'cut', { router: 'aP-Büro', here: false, sure: false }),
  device(null, '00:14', 'maybe'),
  device("Sarah's iPhone", '00:15', 'moves', { to: 'aP-Küche', dbm: -64, why: 'heard' }),
  device("Tom's MacBook", '00:16', 'moves', { to: 'Gateway', why: 'before' }),
];

export function mockWhatIf(scenario: string): WhatIfData {
  const main = outage('gw', 'Gateway', {
    main: true, internet: 'gone', dhcp: true, ha: 'lost', ha_sure: true, only_here: ['Gast-WLAN'],
    routers: [router('ap1', 'aP-Flur'), router('ap2', 'aP-Küche'), router('ap4', 'aP-Keller', { sure: false, wifi: true, via: 'aP-Küche', devices: 1 })],
    devices: [
      device('NAS', '00:01', 'lost', { router: 'Gateway', wifi: false }),
      ...Array.from({ length: 9 }, (_, i) => device(`Sensor ${i + 1}`, `01:0${i}`, 'cut', { here: false, router: 'aP-Küche' })),
      device('Handy', '00:02', 'moves', { router: 'Gateway', to: 'aP-Flur', dbm: -61, why: 'heard' }),
    ],
  });
  if (scenario === 'single') return { devices: 11, routers: [{ ...main, routers: [] }], order: ['gw'], order_known: true, missing: [] };
  const lost = scenario === 'gaps';
  return {
    devices: 42,
    routers: [
      main,
      outage('ap1', 'aP-Flur', {
        devices: FLUR, routers: [router('ap6', 'aP-Büro', { sure: false, wifi: true, devices: 1 })],
        only_here: ['Werkstatt'], online: !lost, cable_known: !lost, unsure: lost ? ['aP-Garage'] : [], ha: lost ? 'unknown' : 'stays',
      }),
      outage('ap2', 'aP-Küche', { devices: [device('Wandtablet', '00:21', 'moves', { router: 'aP-Küche', to: 'aP-Flur', dbm: -58, why: 'heard' })] }),
      outage('ap4', 'aP-Keller'),
    ],
    order: ['ap4', 'ap2', 'ap1', 'gw'], order_known: !lost, missing: lost ? ['aP-Laden'] : [],
  };
}

export function createMockWhatIfApi(scenario: string): WhatIfApi {
  return { load: async () => mockWhatIf(scenario) };
}
