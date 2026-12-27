/** DEV ONLY — invented devices and records, kept in memory. */

import type { TopologyData } from '../types';
import type { DeviceRecord, KnownDevice, RecordApi } from './recordApi';

const base: KnownDevice = {
  mac: '', ha_name: null, hostname: null, ip: null, manufacturer: null, vendor: null, random_mac: false, link: null, router: null, record: null,
};

export function createMockRecordApi(admin: boolean, data: TopologyData, onSaved: () => void): RecordApi & { records: Map<string, DeviceRecord> } {
  const records = new Map<string, DeviceRecord>([
    ['00:00:5e:00:53:21', { name: 'PC Büro', kind: 'computer', owner: 'Test', note: 'Steht unter dem Tisch.\nKabel an LAN 2.' }],
  ]);
  const known = new Set<string>(['00:00:5e:00:53:21']);
  const devices: KnownDevice[] = [
    ...data.clients.map((c): KnownDevice => ({
      ...base, mac: c.mac.toLowerCase(), ha_name: c.haName ?? null, hostname: c.hostname, ip: c.ip, vendor: c.manufacturer ?? null, link: 'wifi',
      router: data.accessPoints.find(a => a.id === c.apId)?.name ?? data.gateway.name,
    })),
    { ...base, mac: '00:00:5e:00:53:21', hostname: 'desktop-7f3a', ip: '10.10.10.21', vendor: 'Beispiel GmbH', link: 'cable', router: data.gateway.name },
    { ...base, mac: '00:00:5e:00:53:22', hostname: 'drucker', ip: '10.10.10.22', link: 'cable' },
    { ...base, mac: '02:00:00:00:00:23', ip: '10.10.10.23', random_mac: true },
  ];
  const shown = (mac: string): DeviceRecord | null => {
    const r = records.get(mac.toLowerCase());
    return r ? (admin ? r : { name: r.name, kind: r.kind }) : null;
  };
  return {
    records,
    isAdmin: () => admin,
    list: async () => ({
      can_edit: admin, total: devices.length,
      devices: devices.map(d => ({ ...d, record: shown(d.mac), ...(admin ? { trust: known.has(d.mac) ? 'known' : 'new' } : {}), ha_name: shown(d.mac)?.name ?? d.ha_name })),
    }),
    save: async (mac, input) => {
      records.set(mac.toLowerCase(), {
        name: input.name.trim() || null, kind: input.kind || null, owner: input.owner.trim() || null, note: input.note.trim() || null,
      });
      onSaved();
    },
    confirm: async mac => { known.add(mac.toLowerCase()); },
    wake: async mac => ({ near: mac !== '00:00:5e:00:53:22' }),
  };
}
