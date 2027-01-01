/**
 * newApi.ts — client of /api/openwrt_router/new_devices (docs/new-devices.md),
 * administrators only. The backend decides what is new and what may be done.
 */

import { UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';
import { apiRequest, TopologyFetchError, type HassLike } from '../api';

export type NewState = 'open' | 'allowed' | 'guest' | 'blocked';

export interface NewDevice {
  id: string;
  state: NewState;
  /** The name an administrator gave it, else what the device calls itself. */
  name: string | null;
  named: boolean;
  vendor: string | null;
  mac: string;
  ip: string | null;
  /** A private address: it hides the maker and may change. */
  private: boolean;
  link: 'wifi' | 'cable' | null;
  router: string | null;
  ssid: string | null;
  first: number;
  last: number;
  decided: number | null;
  here: boolean;
  /** The device this page is open on. */
  own: boolean;
  /** Says the same name as a refused device. */
  like_blocked: boolean;
  /** Name of the known device it probably is. */
  guess: string | null;
  /** Confirmed by the router; null: no answer. */
  internet_off: boolean | null;
}

export interface Phone { id: string; name: string; chosen: boolean }

export interface NewDevices {
  enabled: boolean;
  strict: boolean;
  phones: Phone[];
  /** The internet pause is set up: "block" cuts the internet. */
  can_block: boolean;
  devices: NewDevice[];
}

export interface NewSettings { enabled: boolean; strict: boolean; phones: string[] }

export type Decision = 'allow' | 'guest' | 'block' | 'open';

export interface DecideMore { name?: string; same?: boolean; not_mine?: boolean }

export interface NewApi {
  load(): Promise<NewDevices>;
  save(settings: NewSettings): Promise<NewDevices>;
  decide(id: string, decision: Decision, more?: DecideMore): Promise<NewDevices>;
  /** Number of phones the message went to. */
  test(): Promise<{ sent: number }>;
}

export function createNewApi(getHass: () => HassLike | null): NewApi {
  const url = 'openwrt_router/new_devices';
  return {
    load: () => apiRequest(getHass, 'GET', url),
    save: settings => apiRequest(getHass, 'POST', `${url}/settings`, { ...settings }),
    decide: (id, decision, more = {}) => apiRequest(getHass, 'POST', `${url}/decide`, { id, decision, ...more }),
    test: () => apiRequest(getHass, 'POST', `${url}/test`, {}),
  };
}

export const errorCode = (err: unknown): string | undefined => (err instanceof TopologyFetchError ? err.code : undefined);

export function newErrorText(err: unknown): string {
  // no answer came back (502, 504, connection lost): it may have arrived, so no advice to send it again
  if (isUnconfirmed(err)) return UNCONFIRMED_TEXT;
  switch (errorCode(err)) {
    case 'own_device': return 'Das ist das Gerät, mit dem du gerade hier bist. Es lässt sich nicht sperren.';
    case 'confirm_required': return 'Bestätige bitte, dass es nicht das Gerät ist, mit dem du gerade hier bist.';
    case 'protected': return 'Das ist Home Assistant oder einer deiner Router. Es lässt sich nicht sperren.';
    case 'not_found': return 'Dieses Gerät steht nicht mehr in der Liste.';
    case 'invalid_name': return 'Dieser Name geht nicht. Kürze ihn oder entferne Sonderzeichen.';
    case 'busy': return 'Der Router arbeitet noch an diesem Gerät. Versuche es gleich noch einmal.';
    case 'too_many': return 'Es sind schon 32 Geräte in der Internet-Pause. Nimm dort zuerst eines heraus.';
    case 'repair_running': return 'Am Router läuft gerade eine Reparatur. Versuche es in ein paar Minuten noch einmal.';
    case 'authorization_denied': return 'Das dürfen nur Administratoren.';
    case 'no_answer':
    case 'not_ready':
    case 'not_confirmed': return 'Der Router hat es nicht bestätigt. Es wurde nichts geändert. Versuche es in einer Minute noch einmal.';
    default: return 'Das hat nicht geklappt. Bitte versuche es noch einmal.';
  }
}
