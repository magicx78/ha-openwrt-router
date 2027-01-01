/**
 * nightApi.ts — types and client of /api/openwrt_router/night_rest
 * (docs/wifi-night-rest.md). Reading is open to everyone who may see the
 * panel; settings, devices and "skip" are for administrators.
 */

import { UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';
import { apiRequest, TopologyFetchError, type HassLike } from '../api';

export interface NightDevice {
  name: string;
  /** Why it should work at night: device record, known to Home Assistant, maker. */
  why: 'record' | 'home_assistant' | 'vendor';
}

export interface NightNetwork {
  ssid: string;
  selected: boolean;
  guest: boolean;
  /** null = no router reports this network. */
  on: boolean | null;
  /** Administrators only, like everything below. */
  routers?: number;
  blocked?: 'uplink' | 'home_assistant' | 'router' | null;
  /** Routers that show this network but cannot switch it. */
  not_switchable?: string[];
  devices?: number;
  night_devices?: NightDevice[];
  /** The device that shows this page uses this network. */
  own_device?: boolean;
}

export interface NightSettings {
  enabled: boolean;
  networks: string[];
  start: string;
  end: string;
  /** Monday = 0; the day on which the night begins. */
  days: number[];
}

export interface NightData {
  state: 'off' | 'waiting' | 'resting';
  enabled: boolean;
  start: string;
  end: string;
  days: number[];
  networks: NightNetwork[];
  /** End of the running night, also of a skipped one; null = it is day. */
  until: string | null;
  skipped: boolean;
  next_start: string | null;
  /** Should be on again and are not yet; late = longer than usual. */
  waking: Array<{ ssid: string; router: string; late: boolean }>;
  can_manage: boolean;
}

export interface NightApi {
  load(): Promise<NightData>;
  save(settings: NightSettings, confirmed: boolean): Promise<NightData>;
  skip(skip: boolean): Promise<NightData>;
}

export function createNightApi(getHass: () => HassLike | null): NightApi {
  return {
    load: () => apiRequest(getHass, 'GET', 'openwrt_router/night_rest'),
    save: (settings, confirmed) => apiRequest(getHass, 'POST', 'openwrt_router/night_rest/settings', { ...settings, confirmed }),
    skip: skip => apiRequest(getHass, 'POST', 'openwrt_router/night_rest/skip', { skip }),
  };
}

export function nightErrorText(err: unknown): string {
  // no answer came back (502, 504, connection lost): it may have arrived, so no advice to send it again
  if (isUnconfirmed(err)) return UNCONFIRMED_TEXT;
  const code = err instanceof TopologyFetchError ? err.code : undefined;
  switch (code) {
    case 'blocked': return 'Eines der gewählten WLANs muss an bleiben, weil Home Assistant oder ein Router darüber verbunden ist. Es wurde nichts gespeichert.';
    case 'confirm_required': return 'In einem der WLANs ist inzwischen ein Gerät, das nachts gebraucht wird. Sieh bitte noch einmal nach und bestätige es.';
    case 'empty': return 'Wähle mindestens ein WLAN, einen Tag und zwei verschiedene Uhrzeiten.';
    case 'authorization_denied': return 'Das dürfen nur Administratoren.';
    default: return 'Das hat nicht geklappt. Bitte versuche es noch einmal.';
  }
}
