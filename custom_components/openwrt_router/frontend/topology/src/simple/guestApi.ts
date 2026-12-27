/**
 * guestApi.ts — client of /api/openwrt_topology/guest_wifi (guest_wifi.py).
 * The backend decides who may see or release what; this only asks.
 */

import { panelRequest, TopologyFetchError, type HassLike } from '../api';

export interface GuestNetwork {
  ssid: string;
  /** null = no router reports this network right now. */
  active: boolean | null;
  can_show: boolean;
  /** Administrators only. */
  released?: boolean;
  all_users?: boolean;
}

export interface GuestList {
  networks: GuestNetwork[];
  can_manage: boolean;
  /** Networks without a guest name (administrators only). */
  others?: string[];
}

export interface GuestAccess {
  ssid: string;
  /** null = open network. */
  password: string | null;
  qr: string;
}

export interface GuestApi {
  list(): Promise<GuestList>;
  show(ssid: string): Promise<GuestAccess>;
  release(ssid: string, options: { all_users: boolean; confirmed?: boolean }): Promise<GuestList>;
  withdraw(ssid: string): Promise<GuestList>;
}

export function createGuestApi(getHass: () => HassLike | null): GuestApi {
  return {
    list: () => panelRequest(getHass, 'GET', 'guest_wifi'),
    show: ssid => panelRequest(getHass, 'POST', 'guest_wifi/show', { ssid }),
    release: (ssid, options) => panelRequest(getHass, 'POST', 'guest_wifi/release', { ssid, released: true, ...options }),
    withdraw: ssid => panelRequest(getHass, 'POST', 'guest_wifi/release', { ssid, released: false }),
  };
}

const ERROR_TEXT: Record<string, string> = {
  not_released: 'Dieses WLAN ist nicht mehr freigegeben.',
  not_allowed: 'Dieses WLAN dürfen nur Administratoren zeigen.',
  not_found: 'Kein Router kennt dieses WLAN gerade.',
  home_network: 'Dieses WLAN führt ins Heimnetz, oder das lässt sich nicht ausschließen. Zum Schutz gibt es dafür keinen QR-Code.',
  shared_password: 'Ein anderes WLAN hat dasselbe Passwort. Gib dem Gäste-WLAN zuerst ein eigenes, sonst kennen Gäste auch das andere.',
  no_password: 'Auf dem Router ist für dieses WLAN kein Passwort hinterlegt, das sich zeigen lässt.',
  unsupported_security: 'Für diese Art der Verschlüsselung gibt es keinen QR-Code.',
  unreachable: 'Kein Router hat geantwortet. Versuche es in einer Minute noch einmal.',
};

export function guestErrorText(err: unknown): string {
  const known = err instanceof TopologyFetchError && err.code ? ERROR_TEXT[err.code] : undefined;
  return known ?? 'Das hat nicht geklappt. Versuche es in einer Minute noch einmal.';
}
