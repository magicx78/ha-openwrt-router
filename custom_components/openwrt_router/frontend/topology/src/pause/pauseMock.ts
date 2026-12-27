/** pauseMock.ts — DEV ONLY: an invented gateway for `npm run dev`. */

import type { PauseApi, PauseGateway, PauseOverview } from './pauseApi';

export function createMockPauseApi(isAdmin: boolean): PauseApi {
  let enabled = !new URLSearchParams(window.location.search).has('pausesetup');
  let allUsers = true;
  let keyKnown = false;
  let removing = false;
  let devices: PauseGateway['devices'] = [
    { id: 'a', name: 'Kinder-Tablet', state: 'online', mac: '00:00:5e:00:53:01' },
    { id: 'b', name: 'Spielekonsole', state: 'paused', mac: '00:00:5e:00:53:02' },
    { id: 'c', name: 'Handy', state: 'unknown', mac: '02:00:00:00:00:0b' },
  ];
  const overview = (): PauseOverview => ({
    can_manage: isAdmin,
    gateways: !enabled && !isAdmin ? [] : [{
      id: 'gw', name: 'Beispiel-Gateway', enabled, can_switch: isAdmin || allUsers, error: null,
      devices: devices.map(d => (isAdmin ? d : { ...d, mac: undefined })),
      ...(isAdmin ? {
        all_users: allUsers,
        candidates: [
          { mac: '02:00:00:00:00:0b', name: 'Handy', private_mac: true },
          { mac: '00:00:5e:00:53:03', name: 'Fernseher', private_mac: false },
          { mac: '00:00:5e:00:53:04', name: '', private_mac: false },
        ],
      } : {}),
    }],
  });
  return {
    overview: async () => overview(),
    set: async (_g, id, paused) => { devices = devices.map(d => (d.id === id ? { ...d, state: paused ? 'paused' : 'online' } : d)); return overview(); },
    choose: async (_g, wanted, all) => {
      allUsers = all;
      devices = wanted.map(w => devices.find(d => d.mac === w.mac) ?? { id: w.mac, state: 'online' as const, ...w }).map((d, i) => ({ ...d, name: wanted[i].name || wanted[i].mac }));
      return overview();
    },
    ask: async (_g, remove) => {
      removing = remove;
      return keyKnown ? { approval: 'x', files: [{ path: '/usr/libexec/rpcd/ha_openwrt_pause', text: '#!/bin/sh\n# Beispiel' }, { path: '/usr/share/rpcd/acl.d/ha-openwrt-pause.json', text: '{ }' }] } : { host_key: 'SHA256:nur-ein-beispiel' };
    },
    confirmKey: async () => { keyKnown = true; },
    run: async () => { enabled = !removing; return overview(); },
  };
}
