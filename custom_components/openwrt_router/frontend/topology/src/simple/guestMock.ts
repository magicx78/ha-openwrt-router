/** guestMock.ts — DEV ONLY: invented guest networks for `npm run dev`. */

import { TopologyFetchError } from '../api';
import type { GuestApi, GuestList } from './guestApi';

export function createMockGuestApi(isAdmin: boolean): GuestApi {
  const active: Record<string, boolean | null> = { 'Beispiel-Gast': true, 'Gast-Werkstatt': false };
  const released = new Map<string, boolean>([['Beispiel-Gast', true]]);
  const others = ['Beispiel-Heim', 'Beispiel-Besuch'];
  const list = (): GuestList => {
    const names = [...new Set([...Object.keys(active), ...released.keys()])];
    return {
      can_manage: isAdmin,
      networks: names.map(ssid => ({
        ssid, active: active[ssid] ?? true, can_show: released.has(ssid) && (isAdmin || released.get(ssid) === true),
        ...(isAdmin ? { released: released.has(ssid), all_users: released.get(ssid) ?? false } : {}),
      })),
      ...(isAdmin ? { others: others.filter(o => !released.has(o)) } : {}),
    };
  };
  return {
    list: async () => list(),
    show: async ssid => ({ ssid, password: 'nur-ein-beispiel', qr: `WIFI:T:WPA;S:${ssid};P:nur-ein-beispiel;;` }),
    release: async (ssid, { all_users }) => {
      if (ssid === 'Beispiel-Heim') throw new TopologyFetchError('HTTP 409', 409, 'home_network');
      released.set(ssid, all_users);
      return list();
    },
    withdraw: async ssid => { released.delete(ssid); return list(); },
  };
}
